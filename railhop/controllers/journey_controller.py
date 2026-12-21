"""GET /api/journeys: the main search.

A controller's job is small on purpose: check the input, turn it into a JourneyQuery,
ask the service, and hand the result to the view. No search logic lives here.
"""
import time
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from ..dependencies import get_planner
from ..services.planner_service import JourneyQuery, PlannerService
from ..views.journey_view import plan_to_dict

router = APIRouter(prefix="/api", tags=["journeys"])


@router.get("/journeys")
def journeys(
    origin: str, target: str, day: date, after: str = Query("00:00", pattern=r"^\d{2}:\d{2}$"),
    change: int = Query(10, ge=0, le=180), nearby: bool = True,
    late_train: str | None = None, late_started: date | None = None, late_minutes: int = Query(0, ge=0, le=1440),
    planner: PlannerService = Depends(get_planner),
):
    if origin not in planner.by_code or target not in planner.by_code:
        raise HTTPException(404, "Unknown station code")
    if origin == target:
        raise HTTPException(400, "Choose two different stations")
    h, m = map(int, after.split(":"))
    late = (late_train, late_started.isoformat(), late_minutes) if late_train and late_started and late_minutes else None
    query = JourneyQuery(planner.by_code[origin], planner.by_code[target], day, h * 60 + m, change, nearby, late=late)

    began = time.perf_counter()
    result = planner.plan(query)
    body = plan_to_dict(planner.feed, planner.by_code, result)
    body["searched"]["ms"] = round((time.perf_counter() - began) * 1000, 1)
    return body
