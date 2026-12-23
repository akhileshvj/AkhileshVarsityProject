"""Dependency injection: how controllers get the PlannerService.

FastAPI's Depends() calls get_planner() for each request. The service itself is created once
and reused (a singleton), because loading the all-India timetable takes about half a second
and uses memory we only want to spend once per process. In tests this can be swapped with
app.dependency_overrides, which is the main reason to inject it instead of importing a global.

Where the timetable comes from is decided here and nowhere else:
  RAILHOP_DATABASE_URL set   -> PostgreSQL (RDS in production)
  not set                    -> the GTFS zip in data/ (handy for a quick local run)
Both repositories return the same Feed, so nothing downstream changes.
"""
from functools import lru_cache

from fastapi import HTTPException

from .config import DATA_FILE, DATABASE_URL
from .db.engine import get_engine
from .repositories import gtfs_repository, postgres_repository
from .services.planner_service import PlannerService


@lru_cache(maxsize=1)
def _load() -> PlannerService:
    if DATABASE_URL:
        return PlannerService(postgres_repository.load(get_engine(DATABASE_URL)))
    return PlannerService(gtfs_repository.load(str(DATA_FILE)))


def get_planner() -> PlannerService:
    if not DATABASE_URL and not DATA_FILE.exists():
        raise HTTPException(503, "Timetable not downloaded. Run: uv run python scripts/fetch_data.py")
    try:
        return _load()
    except LookupError as e:  # database reachable but empty
        raise HTTPException(503, str(e)) from e
