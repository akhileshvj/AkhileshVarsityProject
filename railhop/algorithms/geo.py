"""Geographic helpers: distances between stations and grouping stations in the same town."""
import math

from ..models.timetable import Station


# Haversine formula: great-circle distance between two lat/lon points on a sphere.
# Good enough here (within a fraction of a percent), and much simpler than a geodesic library.
def distance_km(a: Station, b: Station) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a.lat, a.lon, b.lat, b.lon))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def same_city(stations: list[Station], s: int, within_km: float = 6) -> list[int]:
    """Stations that share the first word of the name and are close by, such as
    Ernakulam Jn and Ernakulam Town.

    A real problem I hit while testing: plenty of fast trains stop only at Ernakulam Town,
    so searching just Ernakulam Jn hid good options. Treating both as one destination is a
    simple heuristic; a proper version would use a curated list of station groups.
    """
    first = stations[s].name.split()[0].lower()
    return [o for o, st in enumerate(stations)
            if o == s or (st.name.split()[0].lower() == first and st.trains and distance_km(stations[s], st) <= within_km)]
