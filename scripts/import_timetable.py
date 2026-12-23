"""Loads data/gtfs.zip into PostgreSQL.

    docker compose up -d                       # local Postgres (or point at RDS)
    export RAILHOP_DATABASE_URL=postgresql+psycopg://railhop:railhop@localhost:5432/railhop
    uv run alembic upgrade head                # create the tables
    uv run python scripts/import_timetable.py  # fill them

Safe to run again: it replaces the timetable in one transaction and keeps station ids,
so users' saved trips stay valid after a timetable update.
"""
import hashlib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from railhop.config import DATA_FILE, DATABASE_URL  # noqa: E402
from railhop.db.engine import get_engine  # noqa: E402
from railhop.repositories import gtfs_repository, postgres_repository  # noqa: E402

if __name__ == "__main__":
    if not DATABASE_URL:
        sys.exit("Set RAILHOP_DATABASE_URL first (see .env.example)")
    if not DATA_FILE.exists():
        sys.exit("No timetable yet. Run: uv run python scripts/fetch_data.py")

    t = time.perf_counter()
    feed = gtfs_repository.load(str(DATA_FILE))  # same parsing and freight filter as the app
    sha = hashlib.sha256(DATA_FILE.read_bytes()).hexdigest()
    print(f"Read {DATA_FILE.name}: {len(feed.trips):,} trains in {time.perf_counter() - t:.1f} s")

    t = time.perf_counter()
    written = postgres_repository.save(get_engine(DATABASE_URL), feed, sha)
    print("Wrote " + ", ".join(f"{v:,} {k}" for k, v in written.items()) + f" in {time.perf_counter() - t:.1f} s")
