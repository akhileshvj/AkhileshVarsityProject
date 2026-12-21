"""Puts the pieces together: several departure options, explained in plain terms."""
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

from . import timetable
from .gtfs import Feed
from .search import Journey, Stats, search
from .stations import StationIndex, distance_km, same_city


@dataclass
class Query:
    origin: int
    target: int
    day: date
    after: int            # minutes after midnight
    change: int = 10
    nearby: bool = True
    options: int = 5
    late: tuple[str, str, int] | None = None  # (train number, start date, minutes late)


def clock(minute: int) -> dict:
    return {"minute": minute, "time": f"{minute % 1440 // 60:02d}:{minute % 60:02d}", "day": minute // 1440}


class Planner:
    def __init__(self, feed: Feed):
        self.feed = feed
        self.index = StationIndex(feed.stations)
        self.by_code = {s.code: i for i, s in enumerate(feed.stations)}
        self.by_number = {}
        for t, trip in enumerate(feed.trips):
            self.by_number.setdefault(trip.number, []).append(t)
        self._connections = lru_cache(maxsize=6)(self._build)

    def _build(self, day: date, late: tuple[str, str, int] | None):
        delays = {}
        if late:
            number, started, minutes = late
            for t in self.by_number.get(number, []):
                delays[(t, date.fromisoformat(started))] = minutes
        return timetable.build(self.feed, day, delays)

    def plan(self, q: Query) -> dict:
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
        journeys = _dominant(list(seen.values()))[: q.options]
        fastest = min((j.arrive - j.depart for j in journeys), default=0)
        return {
            "journeys": [self._describe(c, j, q, fastest) for j in journeys],
            "searched": {"connections": len(c.dep), "scanned": stats.scanned},
        }

    def _describe(self, c, j: Journey, q: Query, fastest: int) -> dict:
        st = self.feed.stations
        legs = []
        for n, leg in enumerate(j.legs):
            t, started, late = c.runs[c.run[leg.board]]
            trip = self.feed.trips[t]
            first, last = c.pos[leg.board], c.pos[leg.alight] + 1
            shift = (started - q.day).days * 1440 + late
            stops = [{"code": st[s].code, "name": st[s].name, "lat": st[s].lat, "lon": st[s].lon,
                      "arrive": clock(a + shift), "depart": clock(d + shift)} for s, a, d in trip.stops[first:last + 1]]
            legs.append({
                "number": trip.number, "name": trip.name, "started": started.isoformat(), "late": late,
                "from": stops[0], "to": stops[-1], "depart": stops[0]["depart"], "arrive": stops[-1]["arrive"],
                "stops": stops,
            })
            if n:
                legs[-1]["change"] = c.dep[leg.board] - c.arr[j.legs[n - 1].alight]
        origin, target = st[q.origin], st[q.target]
        away = [l["to"]["name"] for l in legs[:-1]
                if distance_km(st[self.by_code[l["to"]["code"]]], target) > distance_km(origin, target) + 5]
        notes = []
        if away:
            notes.append(f"Goes away from your destination first, to {away[0]}. You will probably need separate tickets.")
        tight = [l for l in legs if l.get("change", 99) < 20]
        if tight:
            notes.append(f"Only {tight[0]['change']} minutes to change at {tight[0]['from']['name']}. A late train would make you miss it.")
        if st[j.target].code != target.code:
            notes.append(f"Arrives at {st[j.target].name}, {distance_km(st[j.target], target):.0f} km from {target.name}.")
        return {
            "depart": clock(j.depart), "arrive": clock(j.arrive), "minutes": j.arrive - j.depart,
            "changes": len(legs) - 1, "fastest": j.arrive - j.depart == fastest, "legs": legs, "notes": notes,
        }

    def stations(self, query: str) -> list[dict]:
        return [self.station(s) for s in self.index.find(query)]

    def station(self, s: int) -> dict:
        x = self.feed.stations[s]
        return {"code": x.code, "name": x.name, "lat": x.lat, "lon": x.lon, "trains": x.trains}


def _dominant(journeys: list[Journey]) -> list[Journey]:
    """Drop any journey that leaves earlier, arrives later and changes at least as often as another."""
    keep = []
    for j in journeys:
        if not any(o is not j and o.depart >= j.depart and o.arrive <= j.arrive and len(o.legs) <= len(j.legs)
                   and (o.depart, o.arrive, len(o.legs)) != (j.depart, j.arrive, len(j.legs)) for o in journeys):
            keep.append(j)
    return sorted(keep, key=lambda j: (j.arrive, len(j.legs), -j.depart))


def tomorrow() -> date:
    return date.today() + timedelta(days=1)
