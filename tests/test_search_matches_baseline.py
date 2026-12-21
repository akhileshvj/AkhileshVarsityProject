"""The fast search must agree with two independent, slower methods on real journeys."""
import random
from datetime import date

from railhop.algorithms.baseline import departures_by_station, earliest_arrival, search_by_rounds
from railhop.algorithms.csa import search
from railhop.models.journey import INF

DAY = date(2026, 12, 22)


def test_matches_dijkstra_and_round_by_round(real):
    c = real._connections(DAY, None)
    index = departures_by_station(c)
    busy = [s for s, st in enumerate(real.feed.stations) if st.trains >= 20]
    rng = random.Random(4)
    checked = reachable = 0
    for _ in range(150):
        a, b = rng.sample(busy, 2)
        start = rng.randrange(0, 1440)
        fast = search(c, {a: start}, {b}, 10, max_trains=6)
        rounds = search_by_rounds(c, {a: start}, {b}, 10, max_trains=6)
        dijkstra = earliest_arrival(c, {a: start}, {b}, 10, index)
        best_fast = min((j.arrive for j in fast), default=INF)
        assert best_fast == min((j.arrive for j in rounds), default=INF)
        if best_fast < INF:
            reachable += 1
            # Dijkstra has no limit on trains, so it can only be equal or earlier.
            assert dijkstra <= best_fast
            if dijkstra < best_fast:
                continue
        assert dijkstra == best_fast or best_fast == INF
        checked += 1
    assert reachable > 100


def test_every_journey_is_physically_possible(real):
    c = real._connections(DAY, None)
    rng = random.Random(9)
    busy = [s for s, st in enumerate(real.feed.stations) if st.trains >= 20]
    for _ in range(60):
        a, b = rng.sample(busy, 2)
        start = rng.randrange(0, 1440)
        for j in search(c, {a: start}, {b}, 15):
            assert c.frm[j.legs[0].board] == a and c.to[j.legs[-1].alight] == b
            assert c.dep[j.legs[0].board] >= start
            for x, y in zip(j.legs, j.legs[1:]):
                assert c.to[x.alight] == c.frm[y.board], "you change trains where you got off"
                assert c.dep[y.board] - c.arr[x.alight] >= 15, "with at least 15 minutes to change"
            for leg in j.legs:
                assert c.run[leg.board] == c.run[leg.alight] and c.pos[leg.board] <= c.pos[leg.alight]
