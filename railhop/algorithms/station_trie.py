"""Station autocomplete: a prefix trie over station names and codes."""
import re

from ..models.timetable import Station


class _Node:
    __slots__ = ("children", "top")

    def __init__(self):
        self.children: dict[str, _Node] = {}
        self.top: list[int] = []  # best stations under this prefix, busiest first


class StationIndex:
    """A trie over every word of every station name, plus station codes.

    Each node keeps the busiest stations below it, so a lookup costs the length of the
    query, not the number of stations.

    Why a trie? Autocomplete is a prefix search and runs on every key press. A plain scan of
    8,500 names would work, but the trie makes it O(length of query), and storing a small
    top-k list at each node (a space-for-time trade-off) means we never have to walk the
    subtree to rank results. Inserting busiest stations first keeps each list sorted for free.
    Indexing every word means "town" finds "Ernakulam Town", not just names starting with it.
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
