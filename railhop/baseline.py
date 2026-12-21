"""A slower, independent way to find the earliest arrival: Dijkstra over stations.

Used to check the main search, and as the "before" in the benchmark.
"""
import heapq
from bisect import bisect_left

from .search import INF, Journey, Stats, _Round, _rebuild
from .timetable import Connections



def departures_by_station(c: Connections) -> tuple[dict[int, list[int]], list[int]]:
    """Departures from each station in time order, and the next connection on the same train."""
    by_station: dict[int, list[int]] = {}
    for i, u in enumerate(c.frm):
        by_station.setdefault(u, []).append(i)
    following = [-1] * len(c.dep)
    last: dict[int, int] = {}
    order = sorted(range(len(c.dep)), key=lambda i: (c.run[i], c.pos[i]))
    for i in order:
        prev = last.get(c.run[i])
        if prev is not None and c.pos[prev] + 1 == c.pos[i]:
            following[prev] = i
        last[c.run[i]] = i
    return by_station, following


def earliest_arrival(c: Connections, origins: dict[int, int], targets: set[int], change: int,
                     index: tuple[dict[int, list[int]], list[int]] | None = None) -> int:
    by_station, following = index or departures_by_station(c)
    best: dict[int, int] = {}
    heap = [(t, u, True) for u, t in origins.items()]
    heapq.heapify(heap)
    while heap:
        t, u, at_start = heapq.heappop(heap)
        if u in targets:
            return t
        if t > best.get(u, INF):
            continue
        ready = t if at_start else t + change
        leaving = by_station.get(u, [])
        first = bisect_left(leaving, ready, key=lambda i: c.dep[i])
        for i in leaving[first:]:
            j = i
            while j != -1:  # ride this train to every later stop
                v, a = c.to[j], c.arr[j]
                if a < best.get(v, INF):
                    best[v] = a
                    heapq.heappush(heap, (a, v, False))
                j = following[j]
    return INF


def search_by_rounds(c: Connections, origins: dict[int, int], targets: set[int], change: int,
           max_trains: int = 4, stats: Stats | None = None, prune: bool = True) -> list[Journey]:
    """Journeys that each arrive earlier than every journey using fewer trains.

    origins maps a starting station to the earliest minute you can be there.
    change is the minimum number of minutes needed to change trains at a station.
    With prune=False the scan never stops early. It exists only to measure what pruning saves.
    """
    stats = stats if stats is not None else Stats()
    if not origins or not targets:
        return []
    dep, arr, frm, to, run = c.dep, c.arr, c.frm, c.to, c.run
    start, n = c.first_after(min(origins.values())), len(c.dep)

    rounds = [_Round()]
    before: dict[int, tuple[int, int]] = {}  # best arrival using fewer trains: station -> (minute, round)
    found: list[Journey] = []
    best = INF

    for k in range(1, max_trains + 1):
        stats.rounds += 1
        reached: dict[int, tuple[int, int, int, int]] = {}
        on_board: dict[int, tuple[int, int]] = {}  # run -> (board connection, round boarded from)
        for i in range(start, n):
            d = dep[i]
            if prune and d >= best:
                break  # anything leaving now arrives too late to beat what we already have
            stats.scanned += 1
            r = run[i]
            boarding = on_board.get(r)
            if boarding is None:
                u = frm[i]
                if k == 1:
                    ready, source = origins.get(u, INF), 0
                else:
                    ready, source = before.get(u, (INF, 0))
                    ready += change
                if ready > d:
                    continue
                boarding = on_board[r] = (i, source)
            v = to[i]
            a = arr[i]
            old = reached.get(v)
            if old is None or a < old[0]:
                reached[v] = (a, boarding[0], i, boarding[1])
        rounds.append(_Round(reached))

        improved = False
        for v, (a, *_rest) in reached.items():
            if a < before.get(v, (INF, 0))[0]:
                before[v] = (a, k)
                improved = True
        arrival = min(((reached[t][0], t) for t in targets if t in reached), default=None)
        if arrival and arrival[0] < best:
            best = arrival[0]
            found.append(_rebuild(c, rounds, k, arrival[1]))
        if not improved:
            break  # another train cannot reach anywhere new
    return found
