"""A slower, independent way to find the earliest arrival: Dijkstra over stations.

This was my first working version, and I kept it for two reasons:
  1. Correctness: the tests check that the fast CSA search gives exactly the same answer.
  2. Benchmark: it is the "before" in scripts/benchmark.py.

It is "time-dependent" Dijkstra: an edge's cost depends on when you arrive at the station,
because you have to wait for the next train. Arrival time works as the distance label since
it never goes down along a path (you cannot arrive before you leave), so Dijkstra's greedy
choice still holds.
"""
import heapq
from bisect import bisect_left

from ..models.connections import Connections
from ..models.journey import INF, Journey, Stats
from .csa import _Round, _rebuild



def departures_by_station(c: Connections) -> tuple[dict[int, list[int]], list[int]]:
    """Departures from each station in time order, and the next connection on the same train.

    This is an adjacency list for the graph. `following` works like a linked list along each
    train, so from any boarding point we can ride the train stop by stop.
    """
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
    # Min-heap keyed on arrival time. heapq has no decrease-key, so we use "lazy deletion":
    # push duplicates and skip stale entries when they pop (the `t > best` check below).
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
        # Departures are sorted, so binary search finds the first catchable train in O(log d).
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


# The simpler CSA variant: one full scan per number of trains (round 1 = direct trains,
# round 2 = one change, ...). It is like Bellman-Ford's "k iterations = paths of k edges".
# Easy to reason about, but it scans the whole day K times, so it is the slowest of the three.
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
