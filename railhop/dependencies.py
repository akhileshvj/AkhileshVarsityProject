"""Dependency injection: how controllers get the PlannerService.

FastAPI's Depends() calls get_planner() for each request. The service itself is created once
and reused (a singleton), because loading the all-India timetable takes about half a second
and uses memory we only want to spend once per process. In tests this can be swapped with
app.dependency_overrides, which is the main reason to inject it instead of importing a global.
"""
from functools import lru_cache

from fastapi import HTTPException

from .config import DATA_FILE
from .repositories import gtfs_repository
from .services.planner_service import PlannerService


@lru_cache(maxsize=1)
def _load() -> PlannerService:
    return PlannerService(gtfs_repository.load(str(DATA_FILE)))


def get_planner() -> PlannerService:
    if not DATA_FILE.exists():
        raise HTTPException(503, "Timetable not downloaded. Run: uv run python scripts/fetch_data.py")
    return _load()
