"""Earliest-arrival journeys, with the best answer for each number of trains used.

This is the Connection Scan Algorithm (Dibbelt et al., 2013), run once per round:
round k finds the earliest arrival at every station using exactly k trains, boarding
only where an earlier round, or the start, got you there in time to change.
"""
from dataclasses import dataclass, field

from .timetable import Connections

INF = 10**9


@dataclass
class Leg:
    board: int    # connection where you get on
    alight: int   # last connection before you get off


@dataclass
class Journey:
    legs: list[Leg]
    depart: int
    arrive: int
    target: int


@dataclass
class Stats:
    scanned: int = 0
    rounds: int = 0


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
        if r not in boarded and u not in origins and u not in reachable:
            continue
        stats.scanned += 1
        v = to[i]
        a = arr[i]
        for k in range(1, K + 1):
            if d >= bound[k]:
                continue  # cannot beat a journey with this many trains or fewer
            b = on_board[k].get(r)
            if b is None:
                if k == 1:
                    ready, source = origins.get(u, INF), 0
                else:
                    x = fewer[k].get(u)
                    if x is None:
                        continue
                    ready, source = x[0] + change, x[1]
                if ready > d:
                    continue
                b = on_board[k][r] = (i, source)
                boarded.add(r)
            old = reach[k].get(v)
            if old is not None and a >= old[0]:
                continue
            reach[k][v] = (a, b[0], i, b[1])
            for m in range(k + 1, K + 2):
                y = fewer[m].get(v)
                if y is None or a < y[0]:
                    fewer[m][v] = (a, k)
            if v in targets:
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
    legs: list[Leg] = []
    v = target
    while k > 0:
        _a, board, alight, source = rounds[k].reached[v]
        legs.append(Leg(board, alight))
        v = c.frm[board]
        k = source
    legs.reverse()
    return Journey(legs, c.dep[legs[0].board], c.arr[legs[-1].alight], target)
