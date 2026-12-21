"""View layer: how a station looks in API responses."""
from ..models.timetable import Feed


def station_to_dict(feed: Feed, s: int) -> dict:
    x = feed.stations[s]
    return {"code": x.code, "name": x.name, "lat": x.lat, "lon": x.lon, "trains": x.trains}
