"""Database tests. They need the local Postgres from docker-compose and skip without it:

    docker compose up -d && uv run pytest tests/test_database.py

Each test starts from an empty schema built by the real Alembic migration, so the migration
itself is tested too, not just the SQLAlchemy classes.
"""
import os
from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from railhop.db.tables import SavedTripRow, StationRow, UserRow
from railhop.repositories import gtfs_repository, postgres_repository
from railhop.services.planner_service import JourneyQuery, PlannerService
from railhop.views.journey_view import plan_to_dict
from tests.conftest import TRAINS, write_feed

URL = os.environ.get("RAILHOP_TEST_DATABASE_URL", "postgresql+psycopg://railhop:railhop@localhost:5432/railhop_test")
ROOT = os.path.dirname(os.path.dirname(__file__))


def _alembic(url: str) -> Config:
    cfg = Config(os.path.join(ROOT, "alembic.ini"))
    cfg.attributes["url"] = url
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture
def engine():
    eng = create_engine(URL)
    try:
        with eng.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    except OperationalError:
        pytest.skip("Postgres not running (docker compose up -d)")
    command.upgrade(_alembic(URL), "head")
    yield eng
    eng.dispose()


@pytest.fixture
def feed(tmp_path):
    return gtfs_repository.load(str(write_feed(tmp_path / "small.zip")))


def _snapshot(f):
    return ([(s.code, s.name, s.lat, s.lon, s.trains) for s in f.stations],
            [(t.number, t.name, t.service.weekdays, t.service.start, t.service.end, t.stops) for t in f.trips])


def test_round_trip_gives_identical_feed(engine, feed):
    postgres_repository.save(engine, feed)
    assert _snapshot(postgres_repository.load(engine)) == _snapshot(feed)


def test_search_on_database_matches_search_on_zip(engine, feed):
    postgres_repository.save(engine, feed)
    zip_planner, db_planner = PlannerService(feed), PlannerService(postgres_repository.load(engine))

    def journeys(p):
        q = JourneyQuery(p.by_code["C"], p.by_code["E"], date(2026, 6, 3), 8 * 60 + 30)
        return plan_to_dict(p.feed, p.by_code, p.plan(q))["journeys"]

    assert journeys(db_planner) == journeys(zip_planner)
    assert [leg["number"] for leg in journeys(db_planner)[0]["legs"]] == ["102", "103"]  # south first, via Kayamkulam


def test_reimport_keeps_station_ids_and_saved_trips(engine, feed, tmp_path):
    postgres_repository.save(engine, feed)
    with Session(engine) as s:
        ids = dict(s.execute(select(StationRow.code, StationRow.id)).all())
        user = UserRow(email="a@example.com", name="A", password_hash="x")
        user.saved_trips.append(SavedTripRow(origin_id=ids["C"], target_id=ids["E"], depart_after_min=690))
        s.add(user)
        s.commit()

    # a newer timetable with one train fewer
    newer = gtfs_repository.load(str(write_feed(tmp_path / "newer.zip", TRAINS[:-2])))
    postgres_repository.save(engine, newer)

    with Session(engine) as s:
        assert dict(s.execute(select(StationRow.code, StationRow.id)).all()) == ids
        trip = s.scalars(select(SavedTripRow)).one()
        assert (trip.origin.code, trip.target.code) == ("C", "E")
    assert postgres_repository.counts(engine)["trains"] == len(newer.trips)


def test_failed_import_leaves_old_timetable_in_place(engine, feed):
    postgres_repository.save(engine, feed)
    station, _arr, _dep = feed.trips[0].stops[1]
    feed.trips[0].stops[1] = (station, 100, 50)  # departs before it arrives: the check constraint refuses it
    with pytest.raises(IntegrityError):
        postgres_repository.save(engine, feed)
    assert postgres_repository.counts(engine)["trains"] == len(feed.trips)


def test_email_is_unique_ignoring_case(engine):
    with Session(engine) as s:
        s.add(UserRow(email="Akhil@Example.com", name="A", password_hash="x"))
        s.commit()
        s.add(UserRow(email="akhil@example.com", name="B", password_hash="y"))
        with pytest.raises(IntegrityError):
            s.commit()


def test_saved_trip_rules_and_cascade(engine, feed):
    postgres_repository.save(engine, feed)
    with Session(engine) as s:
        c = s.scalars(select(StationRow).where(StationRow.code == "C")).one()
        user = UserRow(email="b@example.com", name="B", password_hash="x")
        user.saved_trips.append(SavedTripRow(origin_id=c.id, target_id=c.id, depart_after_min=600))
        s.add(user)
        with pytest.raises(IntegrityError):  # origin and destination must differ
            s.commit()

    with Session(engine) as s:
        e = s.scalars(select(StationRow).where(StationRow.code == "E")).one()
        c = s.scalars(select(StationRow).where(StationRow.code == "C")).one()
        user = UserRow(email="b@example.com", name="B", password_hash="x")
        user.saved_trips.append(SavedTripRow(origin_id=c.id, target_id=e.id, depart_after_min=600))
        s.add(user)
        s.commit()
        s.execute(delete(UserRow))  # ON DELETE CASCADE removes the user's trips in the database
        s.commit()
        assert s.scalars(select(SavedTripRow)).all() == []


def test_migration_downgrades_cleanly(engine):
    command.downgrade(_alembic(URL), "base")
    with engine.connect() as conn:
        left = conn.execute(text("SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'")).scalar()
    assert left == 0
