"""Earliest-arrival journeys, with the best answer for each number of trains used.

This is the heart of RailHop. It is the Connection Scan Algorithm (CSA) from
Dibbelt, Pajor, Strasser and Wagner, "Intriguingly Simple and Fast Transit Routing" (2013).

The idea in one line: if every train movement ("connection") is sorted by departure time,
then a single left-to-right scan is enough to find the earliest arrival everywhere. By the
time we look at a connection leaving at 12:47, every way of reaching its station before
12:47 has already been processed, because those connections came earlier in the list.

Why not plain Dijkstra? Dijkstra needs a priority queue (O(log n) per push/pop) and jumps
around memory. CSA just walks an array, so it does O(1) work per connection and is very
cache friendly. See railhop/baseline.py and scripts/benchmark.py for the comparison.

Two extensions on top of the textbook version:
  * Pareto results by number of trains (borrowed from the "rounds" idea in RAPTOR):
    reach[k] holds the best arrival using exactly k trains, so we can offer
    "direct, arrives 14:50" next to "1 change, arrives 14:10".
  * Pruning (branch and bound): skip connections from stations we cannot be at, and
    stop scanning once nothing departing later can beat what we already found.

Complexity: O(n * K) in the worst case for n connections and K trains, but pruning
means we usually touch only ~100k of the ~570k connections in the 4-day search window.
"""
from dataclasses import dataclass, field

from ..models.connections import Connections
from ..models.journey import INF, Journey, Leg, Stats

@dataclass
class _Round:
    # station -> (arrival, board connection, alight connection, round the boarding came from)
    reached: dict[int, tuple[int, int, int, int]] = field(default_factory=dict)


def search(c: Connections, origins: dict[int, int], targets: set[int], change: int,
           max_trains: int = 4, stats: Stats | None = None) -> list[Journey]:
    """Journeys that each arrive earlier than every journey using fewer trains.

    One pass over the connections tracks every train count at once. Because connections are
    sorted by departure, any arrival early enough to catch a train has already been seen.

    origins maps a starting station to the earliest minute you can be there.
    change is the minimum number of minutes needed to change trains at a station.
    """
    stats = stats if stats is not None else Stats()
    if not origins or not targets:
        return []
    K = max_trains
    dep, arr, frm, to, run = c.dep, c.arr, c.frm, c.to, c.run
    start, n = c.first_after(min(origins.values())), len(c.dep)
    query = min(origins.values())

    # State, one hash map per train count k (dicts give O(1) average lookup by station id):
    #   reach[k][station]    -> best arrival there using exactly k trains, plus parent pointers
    #   fewer[k][station]    -> best arrival using fewer than k trains (where you can change into train k)
    #   on_board[k][run]     -> where we boarded this train, if we are on it in round k
    # Keeping "fewer" separately is what stops a 1-train answer from hiding a faster 2-train one.
    reach: list[dict[int, tuple[int, int, int, int]]] = [{} for _ in range(K + 1)]  # exactly k trains
    fewer: list[dict[int, tuple[int, int]]] = [{} for _ in range(K + 2)]  # best with fewer than k: (minute, k)
    on_board: list[dict[int, tuple[int, int]]] = [{} for _ in range(K + 1)]
    boarded: set[int] = set()
    bound = [INF] * (K + 1)  # earliest arrival at a target using k trains or fewer
    reachable = fewer[K]     # every station reached with fewer than K trains
    limit = INF
    stats.rounds = K

    for i in range(start, n):
        d = dep[i]
        if d >= limit:
            break
        r = run[i]
        u = frm[i]
        # Pruning #1: if we are not on this train and have never reached its station,
        # no round can use it. This skips most of India for a Kerala search.
        if r not in boarded and u not in origins and u not in reachable:
            continue
        stats.scanned += 1
        v = to[i]
        a = arr[i]
        for k in range(1, K + 1):
            if d >= bound[k]:
                continue  # cannot beat a journey with this many trains or fewer
            # Either we are already sitting on this train, or we try to board it now.
            b = on_board[k].get(r)
            if b is None:
                if k == 1:
                    ready, source = origins.get(u, INF), 0
                else:
                    x = fewer[k].get(u)
                    if x is None:
                        continue
                    ready, source = x[0] + change, x[1]  # need `change` minutes to swap platforms
                if ready > d:
                    continue
                b = on_board[k][r] = (i, source)
                boarded.add(r)
            # Relaxation step, same idea as in Dijkstra/Bellman-Ford: keep it only if it is better.
            old = reach[k].get(v)
            if old is not None and a >= old[0]:
                continue
            reach[k][v] = (a, b[0], i, b[1])
            for m in range(k + 1, K + 2):
                y = fewer[m].get(v)
                if y is None or a < y[0]:
                    fewer[m][v] = (a, k)
            if v in targets:
                # Pruning #2 (branch and bound): a journey with k trains that arrives at `a`
                # is an upper bound for every k' >= k, so later departures can be ignored there.
                for m in range(k, K + 1):
                    bound[m] = min(bound[m], a)
                # Stop looking once nothing can arrive much later than the best journey so far.
                # Slower options with fewer changes are still shown, within reason.
                limit = min(bound[1], bound[K] + max(120, (bound[K] - query) // 2))

    rounds = [_Round(x) for x in reach]
    found, best = [], INF
    for k in range(1, K + 1):
        arrival = min(((reach[k][t][0], t) for t in targets if t in reach[k]), default=None)
        if arrival and arrival[0] < best:
            best = arrival[0]
            found.append(_rebuild(c, rounds, k, arrival[1]))
    return found


def _rebuild(c: Connections, rounds: list[_Round], k: int, target: int) -> Journey:
    """Walk the parent pointers back from the destination, like printing a path after BFS.

    Each entry remembers where we boarded and which round that boarding came from,
    so we hop backwards one train at a time and reverse the list at the end.
    """
    legs: list[Leg] = []
    v = target
    while k > 0:
        _a, board, alight, source = rounds[k].reached[v]
        legs.append(Leg(board, alight))
        v = c.frm[board]
        k = source
    legs.reverse()
    return Journey(legs, c.dep[legs[0].board], c.arr[legs[-1].alight], target)
