"""GET /api/meta: what timetable is loaded."""
from fastapi import APIRouter, Depends

from ..dependencies import get_planner
from ..services.planner_service import PlannerService

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/meta")
def meta(planner: PlannerService = Depends(get_planner)):
    feed = planner.feed
    return {"stations": len(feed.stations), "trains": len(feed.trips), "version": feed.version,
            "valid_from": feed.valid_from, "valid_to": feed.valid_to}
