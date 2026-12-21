import csv
import io
import zipfile
from pathlib import Path

import pytest

from railhop.repositories import gtfs_repository
from railhop.services.planner_service import PlannerService

REAL = Path(__file__).parent.parent / "data" / "gtfs.zip"

# A small made-up network shaped like the Chengannur–Ernakulam case: two lines meet at
# Kayamkulam (K). Chengannur (C) is on the slow line. The fast line runs via Alappuzha (A).
#
#            Kottayam (T) ─── Ernakulam (E) ─ 2 km ─ Ernakulam Town (N)
#           /                /
#   Chengannur (C)          /
#         |                /
#   Kayamkulam (K) ─ Alappuzha (A)
STOPS = [("C", "CHENGANNUR", 9.318, 76.611), ("K", "KAYAMKULAM JN", 9.188, 76.509), ("T", "KOTTAYAM", 9.594, 76.532),
         ("A", "ALAPPUZHA", 9.491, 76.328), ("E", "ERNAKULAM JN", 9.969, 76.290), ("N", "ERNAKULAM TOWN", 9.989, 76.289)]
# number, name, days (Mon..Sun), stops as (code, arrive, depart)
TRAINS = [
    ("101", "SLOW PASSENGER", "1111111", [("C", "09:00", "09:00"), ("T", "09:50", "09:55"), ("E", "11:30", "11:30")]),
    ("102", "SOUTHBOUND MEMU", "1111111", [("C", "09:05", "09:05"), ("K", "09:25", "09:25")]),
    ("103", "COASTAL EXPRESS", "1111111", [("K", "09:40", "09:42"), ("A", "10:05", "10:07"), ("E", "10:45", "10:45")]),
    ("104", "SUNDAY ONLY", "0000001", [("C", "08:00", "08:00"), ("E", "08:30", "08:30")]),
    ("105", "OVERNIGHT MAIL", "1111111", [("K", "23:50", "23:50"), ("C", "24:20", "24:25"), ("N", "25:10", "25:10")]),
    ("106", "TOWN EXPRESS", "1111111", [("C", "12:00", "12:00"), ("N", "12:20", "12:20")]),
    ("901", "RAPID CARGO", "1111111", [("C", "07:00", "07:00"), ("E", "07:10", "07:10")]),
]


def write_feed(path: Path, trains=TRAINS) -> Path:
    def table(rows):
        out = io.StringIO()
        csv.writer(out).writerows(rows)
        return out.getvalue()
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("feed_info.txt", table([["feed_publisher_name", "feed_version", "feed_start_date", "feed_end_date"], ["test", "t1", "20260101", "20271231"]]))
        z.writestr("stops.txt", table([["stop_id", "stop_name", "stop_lat", "stop_lon"], *STOPS]))
        z.writestr("calendar.txt", table([["service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "start_date", "end_date"],
                                          *[[days, *days, "20260101", "20271231"] for days in {t[2] for t in trains}]]))
        z.writestr("routes.txt", table([["route_id", "route_short_name", "route_long_name"], *[[n, n, name] for n, name, *_ in trains]]))
        z.writestr("trips.txt", table([["route_id", "service_id", "trip_id", "trip_short_name"], *[[n, days, n, n] for n, _name, days, _s in trains]]))
        z.writestr("stop_times.txt", table([["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"],
                                            *[[n, a + ":00", d + ":00", s, i + 1] for n, _x, _y, stops in trains for i, (s, a, d) in enumerate(stops)]]))
    return path


@pytest.fixture
def small(tmp_path) -> PlannerService:
    return PlannerService(gtfs_repository.load(str(write_feed(tmp_path / "small.zip"))))


@pytest.fixture(scope="session")
def real() -> PlannerService:
    if not REAL.exists():
        pytest.skip("Real timetable not downloaded. Run scripts/fetch_data.py")
    return PlannerService(gtfs_repository.load(str(REAL)))
