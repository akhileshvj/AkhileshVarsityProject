"""View layer: turns search results (model objects) into the JSON the web page shows.

Keeping this separate from the service means the business logic never thinks about how
things are displayed, e.g. clock formatting or the wording of warnings.
"""
from ..algorithms.geo import distance_km
from ..models.connections import Connections
from ..models.journey import Journey
from ..models.timetable import Feed
from ..services.planner_service import JourneyQuery, PlanResult
from .station_view import station_to_dict


def clock(minute: int) -> dict:
    return {"minute": minute, "time": f"{minute % 1440 // 60:02d}:{minute % 60:02d}", "day": minute // 1440}


def journey_to_dict(feed: Feed, by_code: dict[str, int], c: Connections, j: Journey, q: JourneyQuery, fastest: int) -> dict:
    st = feed.stations
    legs = []
    for n, leg in enumerate(j.legs):
        t, started, late = c.runs[c.run[leg.board]]
        trip = feed.trips[t]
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
            if distance_km(st[by_code[l["to"]["code"]]], target) > distance_km(origin, target) + 5]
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


def plan_to_dict(feed: Feed, by_code: dict[str, int], result: PlanResult) -> dict:
    q, c = result.query, result.connections
    fastest = min((j.arrive - j.depart for j in result.journeys), default=0)
    return {
        "origin": station_to_dict(feed, q.origin),
        "target": station_to_dict(feed, q.target),
        "journeys": [journey_to_dict(feed, by_code, c, j, q, fastest) for j in result.journeys],
        "searched": {"connections": len(c.dep), "scanned": result.stats.scanned},
    }
