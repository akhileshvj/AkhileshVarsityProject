# RailHop

Finds the quickest way between two Indian Railways stations, including journeys that change
trains, or that first go the wrong way to catch a faster train.

Example: from Chengannur to Ernakulam after 11:30, the direct MEMU at 12:17 arrives at 14:50.
RailHop also finds the 11:48 MEMU south to Kayamkulam and the 12:47 express up the Alappuzha
line, which arrives at 14:10, 40 minutes sooner.

## Run it

```sh
uv sync
uv run python scripts/fetch_data.py      # downloads the timetable, about 4 MB
uv run uvicorn railhop.main:app --port 8765
```

Open http://localhost:8765. Tests: `uv run pytest`. Benchmark: `uv run python scripts/benchmark.py`.

## How it works

The code follows an MVC layout, with a service layer and a repository between the
controllers and the data:

```
railhop/
  main.py                  creates the FastAPI app and plugs in the controllers
  config.py                settings from environment variables
  dependencies.py          dependency injection: one shared PlannerService
  controllers/             C: HTTP routes (journeys, stations, meta, page)
  views/                   V: model objects -> JSON  (web/index.html renders it)
  services/                business logic: run searches, choose and rank options
  algorithms/              the DSA: connection scan, Dijkstra baseline, trie, geometry
  models/                  M: Station, Trip, Connections, Journey
  repositories/            loads the timetable from the GTFS file
web/index.html             the page: autocomplete, journey cards, route map
tests/                     algorithm, service and API tests
scripts/                   fetch_data.py, benchmark.py
```

A request flows: controller -> service -> algorithms over models -> view -> JSON -> page.

| Module | What it does |
| --- | --- |
| `repositories/gtfs_repository.py` | Reads the GTFS timetable. Leaves out freight, parcel and test trains. |
| `models/connections.py` | Expands trips into a time-sorted array of *connections* (one train moving between two consecutive stops) for a travel date. It includes trains that started up to several days earlier and are still running, and checks each train's running days. |
| `algorithms/csa.py` | Connection Scan Algorithm. One pass over the connections finds, for every number of trains, the earliest arrival. It respects a minimum time to change trains and returns only journeys that beat every journey with fewer changes. |
| `algorithms/baseline.py` | Two independent, slower searches (Dijkstra with a heap, and connection scan with one pass per round), used for checks and the benchmark. |
| `algorithms/station_trie.py`, `algorithms/geo.py` | Station autocomplete with a prefix trie that keeps the busiest stations at each node; distances and grouping of stations in the same town (Ernakulam Jn and Ernakulam Town). |
| `services/planner_service.py` | Runs the search several times to offer a choice of departures, drops dominated journeys, caches each day's connections, and can plan around a train that is running late. |
| `views/journey_view.py` | Turns journeys into JSON and writes the notes (backtracking, tight changes, arriving at a neighbouring station). |
| `controllers/*.py` | `/api/journeys`, `/api/stations`, `/api/meta` and the page. |

## Benchmark

All-India timetable, 570,025 connections for one day, 316 journeys (300 random pairs plus
Chengannur to Ernakulam every hour), Apple Silicon laptop, Python 3.14:

| Method | Median | p95 | Connections examined |
| --- | ---: | ---: | ---: |
| Dijkstra over stations | 179 ms | 305 ms | – |
| Connection scan, one pass per round | 267 ms | 378 ms | 1,834,270 |
| Connection scan, single pass with pruning | 75 ms | 207 ms | 97,076 |

All three give the same earliest arrival on all 316 journeys.

## Data

The timetable is the unofficial **Indian Railways GTFS feed** by P. Radha Krishna
(https://github.com/Neo2308/indianrailways-gtfs), copied by the Mobility Database as
`mdb-2867` (https://mobilitydatabase.org/feeds/gtfs/mdb-2867). The version used is
2026-05-30 (SHA-256 `466811f9…de04c`): 8,565 stations and 10,067 passenger trains,
with running days. The data is not committed to this repository.

**Licence:** the feed states no licence. Using it for study and research is fine, and it is
cited above. The data is downloaded from the public mirror, not redistributed here. Before any
public or commercial launch, ask the author or switch to a licensed source. Station data from
datameet/railways is CC0 but has no current timetable.

Limitations: the timetable is a snapshot, so times can be out of date; there are no fares
or seat availability; and the time to change trains is the same at every station.
