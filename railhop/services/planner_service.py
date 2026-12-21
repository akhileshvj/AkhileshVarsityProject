"""Service layer: the business logic behind a journey search.

The search returns the single best journey for each number of changes. A person wants to
compare a few departures, so the planner runs the search again from just after the last
departure (the "profile" idea, done the simple way) and then filters the results.
"""
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from ..algorithms.csa import search
from ..algorithms.geo import same_city
from ..algorithms.station_trie import StationIndex
from ..models import connections
from ..models.connections import Connections
from ..models.journey import Journey, Stats
from ..models.timetable import Feed


@dataclass(frozen=True)
class JourneyQuery:
    origin: int
    target: int
    day: date
    after: int            # minutes after midnight
    change: int = 10
    nearby: bool = True
    options: int = 5
    late: tuple[str, str, int] | None = None  # (train number, start date, minutes late)


@dataclass
class PlanResult:
    """What the service hands to the view: domain objects, not JSON."""
    query: JourneyQuery
    connections: Connections
    journeys: list[Journey]
    stats: Stats


class PlannerService:
    """Owns the timetable in memory and answers searches.

    Controllers never touch the algorithms or the data directly; they call this service.
    One instance is shared by every request (see dependencies.py).
    """

    def __init__(self, feed: Feed):
        self.feed = feed
        self.index = StationIndex(feed.stations)
        self.by_code = {s.code: i for i, s in enumerate(feed.stations)}
        self.by_number = {}
        for t, trip in enumerate(feed.trips):
            self.by_number.setdefault(trip.number, []).append(t)
        # Cache: building a day's connections costs ~0.4 s (mostly the sort), a search ~75 ms.
        # Most people search for today or tomorrow, so an LRU cache of a few dates means
        # almost every request skips the build. This cache lives inside one process; with
        # several servers behind a load balancer a shared cache such as Redis would be next.
        self._connections = lru_cache(maxsize=6)(self._build)

    def _build(self, day: date, late: tuple[str, str, int] | None):
        delays = {}
        if late:
            number, started, minutes = late
            for t in self.by_number.get(number, []):
                delays[(t, date.fromisoformat(started))] = minutes
        return connections.build(self.feed, day, delays)

    def plan(self, q: JourneyQuery) -> PlanResult:
        c = self._connections(q.day, q.late)
        st = self.feed.stations
        origins = {s: q.after for s in (same_city(st, q.origin) if q.nearby else [q.origin])}
        targets = set(same_city(st, q.target) if q.nearby else [q.target])
        stats = Stats()
        seen: dict[tuple, Journey] = {}
        after = q.after
        horizon = q.after + 1440  # offer departures within a day of the requested time
        for _ in range(q.options * 3):
            if after >= horizon:
                break
            batch = search(c, {s: after for s in origins}, targets, q.change, stats=stats)
            if not batch:
                break
            for j in batch:
                if j.depart >= horizon:
                    continue
                seen.setdefault(tuple((c.run[l.board], c.frm[l.board], c.to[l.alight]) for l in j.legs), j)
            after = min(j.depart for j in batch) + 1
            if len(seen) >= q.options * 2:
                break
        return PlanResult(q, c, _dominant(list(seen.values()))[: q.options], stats)

    def find_stations(self, text: str) -> list[int]:
        return self.index.find(text)


def _dominant(journeys: list[Journey]) -> list[Journey]:
    """Drop any journey that leaves earlier, arrives later and changes at least as often as another.

    This is a Pareto filter over (departure, arrival, changes): keep a journey only if no other
    one is at least as good on all three and better on one. It is O(n^2), which is fine
    because n is at most about 15 here.
    """
    keep = []
    for j in journeys:
        if not any(o is not j and o.depart >= j.depart and o.arrive <= j.arrive and len(o.legs) <= len(j.legs)
                   and (o.depart, o.arrive, len(o.legs)) != (j.depart, j.arrive, len(j.legs)) for o in journeys):
            keep.append(j)
    return sorted(keep, key=lambda j: (j.arrive, len(j.legs), -j.depart))

