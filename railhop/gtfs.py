"""Reads a GTFS timetable zip into compact Python structures."""
import csv
import io
import zipfile
from dataclasses import dataclass, field
from datetime import date

# Freight, parcel and test services appear in the feed but carry no passengers.
NOT_FOR_PASSENGERS = ("CARGO", "PARCEL", "GOODS", "TEST ", "TEST FOR", "MILK", "AUTOMOBILE")


@dataclass
class Station:
    code: str
    name: str
    lat: float
    lon: float
    trains: int = 0  # how many trains stop here, used to rank search results


@dataclass
class Service:
    weekdays: tuple[bool, ...]  # Monday first
    start: date
    end: date

    def runs_on(self, day: date) -> bool:
        return self.start <= day <= self.end and self.weekdays[day.weekday()]


@dataclass
class Trip:
    number: str
    name: str
    service: Service
    # (station index, arrival minute, departure minute), minutes counted from midnight
    # of the day the train leaves its first station. They can exceed 1440.
    stops: list[tuple[int, int, int]] = field(default_factory=list)


@dataclass
class Feed:
    stations: list[Station]
    trips: list[Trip]
    version: str
    valid_from: str
    valid_to: str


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
        stations: list[Station] = []
        index: dict[str, int] = {}
        for r in rows("stops.txt"):
            if not r["stop_lat"] or not r["stop_lon"]:
                continue
            index[r["stop_id"]] = len(stations)
            stations.append(Station(r["stop_id"], _title(r["stop_name"]), float(r["stop_lat"]), float(r["stop_lon"])))

        services = {
            r["service_id"]: Service(
                tuple(r[d] == "1" for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")),
                _day(r["start_date"]), _day(r["end_date"]),
            )
            for r in rows("calendar.txt")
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
