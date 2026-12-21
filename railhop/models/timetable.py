"""Model layer: the core timetable entities.

These are plain data classes with no knowledge of files, HTTP or JSON. Everything else in
the app (repository, algorithms, services, views) is built around them.
"""
from dataclasses import dataclass, field
from datetime import date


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
