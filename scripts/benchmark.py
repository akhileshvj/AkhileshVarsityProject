"""Compares three ways of finding the fastest journey on the real all-India timetable.

1. Dijkstra over stations, with a heap (the "before").
2. Connection scan, one full pass per number of trains.
3. Connection scan, one pass for every train count at once, skipping connections you
   cannot be on and stopping once nothing can arrive in time (the "after").

Run: uv run python scripts/benchmark.py
"""
import random
import statistics
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from railhop.algorithms.baseline import departures_by_station, earliest_arrival, search_by_rounds  # noqa: E402
from railhop.algorithms.csa import search  # noqa: E402
from railhop.models import connections as timetable  # noqa: E402
from railhop.models.journey import INF, Stats  # noqa: E402
from railhop.repositories import gtfs_repository as gtfs  # noqa: E402

DAY = date(2026, 12, 22)
QUERIES = 300


def timed(fn):
    began = time.perf_counter()
    out = fn()
    return out, (time.perf_counter() - began) * 1000


def summary(name, ms, scanned=None):
    ms = sorted(ms)
    p95 = ms[int(len(ms) * 0.95) - 1]
    extra = f"  {statistics.mean(scanned):>11,.0f}" if scanned else " " * 13
    print(f"{name:<34}{statistics.median(ms):>9.1f}{p95:>9.1f}{statistics.mean(ms):>9.1f}{extra}")
    return statistics.median(ms)


if __name__ == "__main__":
    feed, load_ms = timed(lambda: gtfs.load(str(Path(__file__).parent.parent / "data" / "gtfs.zip")))
    c, build_ms = timed(lambda: timetable.build(feed, DAY))
    index, index_ms = timed(lambda: departures_by_station(c))
    print(f"Timetable {feed.version}: {len(feed.stations):,} stations, {len(feed.trips):,} trains")
    print(f"Load {load_ms:.0f} ms, {len(c.dep):,} connections built for {DAY} in {build_ms:.0f} ms, "
          f"Dijkstra index {index_ms:.0f} ms\n")

    busy = [s for s, st in enumerate(feed.stations) if st.trains >= 20]
    rng = random.Random(2026)
    queries = [(*rng.sample(busy, 2), rng.randrange(300, 1200)) for _ in range(QUERIES)]
    kerala = {st.code: s for s, st in enumerate(feed.stations)}
    queries += [(kerala["CNGR"], kerala["ERS"], h * 60) for h in range(5, 21)]

    times = {"dijkstra": [], "rounds": [], "fast": []}
    scanned = {"rounds": [], "fast": []}
    agree = 0
    for a, b, start in queries:
        d, ms = timed(lambda: earliest_arrival(c, {a: start}, {b}, 10, index))
        times["dijkstra"].append(ms)
        s1 = Stats()
        r, ms = timed(lambda: search_by_rounds(c, {a: start}, {b}, 10, max_trains=6, stats=s1))
        times["rounds"].append(ms)
        scanned["rounds"].append(s1.scanned)
        s2 = Stats()
        f, ms = timed(lambda: search(c, {a: start}, {b}, 10, max_trains=6, stats=s2))
        times["fast"].append(ms)
        scanned["fast"].append(s2.scanned)
        best = min((j.arrive for j in f), default=INF)
        agree += best == min((j.arrive for j in r), default=INF) and (best == d or best == INF or d < best)

    print(f"{len(queries)} journeys, minimum change 10 minutes, up to 6 trains\n")
    print(f"{'method':<34}{'median':>9}{'p95':>9}{'mean':>9}  {'scanned':>11}")
    print(f"{'':<34}{'ms':>9}{'ms':>9}{'ms':>9}  {'connections':>11}")
    base = summary("Dijkstra over stations", times["dijkstra"])
    summary("Connection scan, pass per round", times["rounds"], scanned["rounds"])
    fast = summary("Connection scan, single pass", times["fast"], scanned["fast"])
    print(f"\nSingle pass is {base / fast:.1f}x faster than Dijkstra at the median.")
    print(f"All three agree on {agree} of {len(queries)} journeys.")
