"""Repository layer: reads a GTFS timetable zip into the model objects.

This is the only module that knows the data comes from a GTFS zip file. If the timetable
moved into PostgreSQL later, only this repository would change; the services and
controllers would not notice (that separation is the point of the repository pattern).


GTFS (General Transit Feed Specification) is the standard format Google Maps and most
journey planners use: a zip of CSV files (stops, trips, stop_times, calendar...).
Using a standard format means RailHop could load another country's railway without changes.
"""
import csv
import io
import zipfile
from datetime import date

from ..models.timetable import Feed, Service, Station, Trip

# Freight, parcel and test services appear in the feed but carry no passengers.
NOT_FOR_PASSENGERS = ("CARGO", "PARCEL", "GOODS", "TEST ", "TEST FOR", "MILK", "AUTOMOBILE")


# GTFS writes times after midnight as 24:20, 49:05 and so on (hours since the train's
# first day began), so we keep plain minutes and never wrap them at 1440.
def _minutes(text: str) -> int:
    h, m, _s = text.split(":")
    return int(h) * 60 + int(m)


def _day(text: str) -> date:
    return date(int(text[:4]), int(text[4:6]), int(text[6:]))


def _title(name: str) -> str:
    small = {"JN": "Jn", "JN.": "Jn", "HALT": "Halt"}
    return " ".join(small.get(w, w.capitalize()) for w in name.split())


def load(path: str) -> Feed:
    with zipfile.ZipFile(path) as z:
        def rows(name: str):
            return csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig"))

        info = next(rows("feed_info.txt"), {})
        # Station codes like "CNGR" become small integers (0, 1, 2...). The search then uses
        # ints everywhere, which is faster and lighter than comparing strings.
        stations: list[Station] = []
        index: dict[str, int] = {}
        for r in rows("stops.txt"):
            if not r["stop_lat"] or not r["stop_lon"]:
                continue
            index[r["stop_id"]] = len(stations)
            stations.append(Station(r["stop_id"], _title(r["stop_name"]), float(r["stop_lat"]), float(r["stop_lon"])))

        # A running pattern whose start date is after its end date can never run (the feed
        # has one: a Kumbh special from 2099 to 2027). The database rejects such rows with a
        # check constraint, so we drop them here and both data sources stay identical.
        services = {
            r["service_id"]: Service(
                tuple(r[d] == "1" for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")),
                _day(r["start_date"]), _day(r["end_date"]),
            )
            for r in rows("calendar.txt")
            if r["start_date"] <= r["end_date"]  # YYYYMMDD strings sort like dates
        }
        routes = {r["route_id"]: (r["route_short_name"], r["route_long_name"].strip()) for r in rows("routes.txt")}

        trips: dict[str, Trip] = {}
        for r in rows("trips.txt"):
            number, name = routes[r["route_id"]]
            if any(word in f"{name.upper()} " for word in NOT_FOR_PASSENGERS) or r["service_id"] not in services:
                continue
            trips[r["trip_id"]] = Trip(r["trip_short_name"] or number, _title(name), services[r["service_id"]])

        found: dict[str, list[tuple[int, int, int, int]]] = {}
        for r in rows("stop_times.txt"):
            if r["trip_id"] in trips and r["stop_id"] in index:
                found.setdefault(r["trip_id"], []).append(
                    (int(r["stop_sequence"]), index[r["stop_id"]], _minutes(r["arrival_time"]), _minutes(r["departure_time"])))

    kept = []
    for trip_id, trip in trips.items():
        stops = sorted(found.get(trip_id, []))
        if len(stops) < 2:
            continue
        trip.stops = [(s, a, d) for _seq, s, a, d in stops]
        for s, _a, _d in trip.stops:
            stations[s].trains += 1
        kept.append(trip)
    return Feed(stations, kept, info.get("feed_version", "unknown"), info.get("feed_start_date", ""), info.get("feed_end_date", ""))
