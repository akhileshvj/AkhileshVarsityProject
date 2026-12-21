"""Station lookup: autocomplete by name or code, and nearby stations."""
import math
import re

from .gtfs import Station


class _Node:
    __slots__ = ("children", "top")

    def __init__(self):
        self.children: dict[str, _Node] = {}
        self.top: list[int] = []  # best stations under this prefix, busiest first


class StationIndex:
    """A trie over every word of every station name, plus station codes.

    Each node keeps the busiest stations below it, so a lookup costs the length of the
    query, not the number of stations.
    """
    KEEP = 12

    def __init__(self, stations: list[Station]):
        self.stations = stations
        self.root = _Node()
        order = sorted(range(len(stations)), key=lambda s: -stations[s].trains)
        for s in order:
            st = stations[s]
            for word in {st.code.lower(), *self._words(st.name)}:
                node = self.root
                for ch in word:
                    node = node.children.setdefault(ch, _Node())
                    if len(node.top) < self.KEEP and s not in node.top:
                        node.top.append(s)

    @staticmethod
    def _words(text: str) -> list[str]:
        return [w for w in re.split(r"[^a-z0-9]+", text.lower()) if w]

    def find(self, query: str, limit: int = 8) -> list[int]:
        words = self._words(query)
        if not words:
            return []
        node = self.root
        for ch in words[0]:
            node = node.children.get(ch)
            if node is None:
                return []
        rest = words[1:]
        hits = [s for s in node.top if all(any(w.startswith(r) for w in self._words(self.stations[s].name)) for r in rest)]
        exact = [s for s in hits if self.stations[s].code.lower() == query.strip().lower()]
        return (exact + [s for s in hits if s not in exact])[:limit]


def distance_km(a: Station, b: Station) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a.lat, a.lon, b.lat, b.lon))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def same_city(stations: list[Station], s: int, within_km: float = 6) -> list[int]:
    """Stations that share the first word of the name and are close by, such as
    Ernakulam Jn and Ernakulam Town."""
    first = stations[s].name.split()[0].lower()
    return [o for o, st in enumerate(stations)
            if o == s or (st.name.split()[0].lower() == first and st.trains and distance_km(stations[s], st) <= within_km)]
