"""Repository layer: stores the timetable in PostgreSQL and reads it back as a Feed.

It returns exactly the same Feed object as gtfs_repository.load(), so the planner service,
the search algorithm and the controllers cannot tell which one they were given. Switching
the data source from a zip file to RDS is a configuration change, not a code change.

Writing (save) is used by scripts/import_timetable.py. Reading (load) runs once at startup.
"""
from collections import defaultdict

from sqlalchemy import Engine, delete, func, select
from sqlalchemy.dialects.postgresql import insert

from ..db.tables import FeedInfoRow, ServiceRow, StationRow, StopTimeRow, TrainRow
from ..models.timetable import Feed, Service, Station, Trip

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
BATCH = 10_000  # rows per INSERT; large enough to be fast, small enough to keep memory flat


def _chunks(rows: list[dict]):
    for i in range(0, len(rows), BATCH):
        yield rows[i:i + BATCH]


def save(engine: Engine, feed: Feed, source_sha256: str | None = None) -> dict[str, int]:
    """Replace the timetable in one transaction; either all of it lands or none of it does.

    Stations are upserted by code instead of deleted, so their ids never change between
    imports. That matters because saved_trips and search_log point at station ids: wiping
    and renumbering stations would silently corrupt every user's saved journeys. Trains,
    services and stop times are owned by the timetable alone, so those are simply replaced.
    """
    with engine.begin() as conn:  # begin() = commit on success, roll back on any error
        conn.execute(delete(StopTimeRow))
        conn.execute(delete(TrainRow))
        conn.execute(delete(ServiceRow))
        conn.execute(delete(FeedInfoRow))

        stations = [{"code": s.code, "name": s.name, "lat": s.lat, "lon": s.lon} for s in feed.stations]
        for chunk in _chunks(stations):
            stmt = insert(StationRow).values(chunk)
            conn.execute(stmt.on_conflict_do_update(
                index_elements=[StationRow.code],
                set_={"name": stmt.excluded.name, "lat": stmt.excluded.lat, "lon": stmt.excluded.lon}))
        station_id = dict(conn.execute(select(StationRow.code, StationRow.id)).all())

        # Many trains share one running pattern; in memory they share one Service object,
        # so object identity tells us which ones to store once.
        service_id: dict[int, int] = {}
        service_rows = []
        for trip in feed.trips:
            if id(trip.service) not in service_id:
                service_id[id(trip.service)] = len(service_rows) + 1
                sv = trip.service
                service_rows.append({"id": service_id[id(sv)], **dict(zip(DAYS, sv.weekdays)),
                                     "start_date": sv.start, "end_date": sv.end})
        for chunk in _chunks(service_rows):
            conn.execute(insert(ServiceRow), chunk)

        train_rows, stop_rows = [], []
        for n, trip in enumerate(feed.trips, start=1):
            train_rows.append({"id": n, "number": trip.number, "name": trip.name, "service_id": service_id[id(trip.service)]})
            for seq, (s, arr, dep) in enumerate(trip.stops, start=1):
                stop_rows.append({"train_id": n, "stop_sequence": seq, "station_id": station_id[feed.stations[s].code],
                                  "arrival_min": arr, "departure_min": dep})
        for chunk in _chunks(train_rows):
            conn.execute(insert(TrainRow), chunk)
        for chunk in _chunks(stop_rows):
            conn.execute(insert(StopTimeRow), chunk)

        conn.execute(insert(FeedInfoRow).values(version=feed.version, valid_from=feed.valid_from,
                                                valid_to=feed.valid_to, source_sha256=source_sha256))
    return {"stations": len(stations), "services": len(service_rows), "trains": len(train_rows), "stop_times": len(stop_rows)}


def load(engine: Engine) -> Feed:
    """Read the whole timetable in four queries (not one query per train: that would be
    the classic N+1 problem, 10,000 round trips instead of 4)."""
    with engine.connect() as conn:
        info = conn.execute(select(FeedInfoRow.version, FeedInfoRow.valid_from, FeedInfoRow.valid_to)).first()
        if info is None:
            raise LookupError("No timetable in the database. Run: uv run python scripts/import_timetable.py")

        # Database ids become positions 0, 1, 2... in a Python list, the same integer
        # interning the zip loader does, so the search keeps working on small ints.
        stations, position = [], {}
        for sid, code, name, lat, lon in conn.execute(
                select(StationRow.id, StationRow.code, StationRow.name, StationRow.lat, StationRow.lon).order_by(StationRow.id)):
            position[sid] = len(stations)
            stations.append(Station(code, name, lat, lon))

        services = {r.id: Service(tuple(getattr(r, d) for d in DAYS), r.start_date, r.end_date)
                    for r in conn.execute(select(ServiceRow))}

        stops: dict[int, list[tuple[int, int, int]]] = defaultdict(list)
        for train_id, station, arr, dep in conn.execute(
                select(StopTimeRow.train_id, StopTimeRow.station_id, StopTimeRow.arrival_min, StopTimeRow.departure_min)
                .order_by(StopTimeRow.train_id, StopTimeRow.stop_sequence)):
            stops[train_id].append((position[station], arr, dep))

        trips = []
        for tid, number, name, service in conn.execute(
                select(TrainRow.id, TrainRow.number, TrainRow.name, TrainRow.service_id).order_by(TrainRow.id)):
            trip = Trip(number, name, services[service], stops[tid])
            for s, _a, _d in trip.stops:
                stations[s].trains += 1
            trips.append(trip)

    return Feed(stations, trips, info.version, info.valid_from, info.valid_to)


def counts(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        return {table.__tablename__: conn.execute(select(func.count()).select_from(table)).scalar_one()
                for table in (StationRow, ServiceRow, TrainRow, StopTimeRow)}
