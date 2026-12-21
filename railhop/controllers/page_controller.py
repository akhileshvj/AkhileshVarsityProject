"""Serves the single-page front end (web/index.html), the visible part of the View."""
from fastapi import APIRouter
from fastapi.responses import FileResponse

from ..config import WEB_DIR

router = APIRouter(include_in_schema=False)


@router.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")
