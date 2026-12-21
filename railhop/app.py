"""HTTP API. Serves the built web app too, when it exists."""
import os
import time
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse

from . import gtfs
from .planner import Planner, Query as Plan

DATA = Path(os.environ.get("RAILHOP_DATA", Path(__file__).parent.parent / "data" / "gtfs.zip"))
WEB = Path(__file__).parent.parent / "web"

app = FastAPI(title="RailHop")
_planner: Planner | None = None


def planner() -> Planner:
    global _planner
    if _planner is None:
        if not DATA.exists():
            raise HTTPException(503, "Timetable not downloaded. Run: uv run python scripts/fetch_data.py")
        _planner = Planner(gtfs.load(str(DATA)))
    return _planner


@app.get("/api/meta")
def meta():
    p = planner()
    return {"stations": len(p.feed.stations), "trains": len(p.feed.trips), "version": p.feed.version,
            "valid_from": p.feed.valid_from, "valid_to": p.feed.valid_to}


@app.get("/api/stations")
def stations(q: str = Query(min_length=1, max_length=40)):
    return planner().stations(q)


@app.get("/api/journeys")
def journeys(
    origin: str, target: str, day: date, after: str = Query("00:00", pattern=r"^\d{2}:\d{2}$"),
    change: int = Query(10, ge=0, le=180), nearby: bool = True,
    late_train: str | None = None, late_started: date | None = None, late_minutes: int = Query(0, ge=0, le=1440),
):
    p = planner()
    if origin not in p.by_code or target not in p.by_code:
        raise HTTPException(404, "Unknown station code")
    if origin == target:
        raise HTTPException(400, "Choose two different stations")
    h, m = map(int, after.split(":"))
    late = (late_train, late_started.isoformat(), late_minutes) if late_train and late_started and late_minutes else None
    began = time.perf_counter()
    result = p.plan(Plan(p.by_code[origin], p.by_code[target], day, h * 60 + m, change, nearby, late=late))
    result["searched"]["ms"] = round((time.perf_counter() - began) * 1000, 1)
    result["origin"], result["target"] = p.station(p.by_code[origin]), p.station(p.by_code[target])
    return result


@app.get("/", include_in_schema=False)
def web():
    return FileResponse(WEB / "index.html")
