"""GET /api/stations?q=: station autocomplete."""
from fastapi import APIRouter, Depends, Query

from ..dependencies import get_planner
from ..services.planner_service import PlannerService
from ..views.station_view import station_to_dict

router = APIRouter(prefix="/api", tags=["stations"])


@router.get("/stations")
def stations(q: str = Query(min_length=1, max_length=40), planner: PlannerService = Depends(get_planner)):
    return [station_to_dict(planner.feed, s) for s in planner.find_stations(q)]
