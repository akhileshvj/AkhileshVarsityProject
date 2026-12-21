"""Application entry point: creates the FastAPI app and plugs in the controllers.

Run with: uv run uvicorn railhop.main:app

Layers (a request flows top to bottom):
  controllers/   HTTP routes: validate input, call a service, return a view   (Controller)
  views/         model objects -> JSON; web/index.html renders it              (View)
  services/      business logic: run searches, pick and rank options
  algorithms/    connection scan, Dijkstra baseline, trie, geometry            (the DSA)
  models/        Station, Trip, Connections, Journey                          (Model)
  repositories/  load the timetable from the GTFS file

System design notes:
  * The timetable is loaded into memory once, on the first request (lazy loading).
    Searching in memory is far faster than querying a database for every hop.
  * The API keeps no per-user state, so it can scale horizontally: run more copies behind
    a load balancer, each with its own copy of the timetable.
"""
from fastapi import FastAPI

from .controllers import journey_controller, meta_controller, page_controller, station_controller


def create_app() -> FastAPI:
    app = FastAPI(title="RailHop", description="Fastest train journeys in India, including changes.")
    for controller in (meta_controller, station_controller, journey_controller, page_controller):
        app.include_router(controller.router)
    return app


app = create_app()
