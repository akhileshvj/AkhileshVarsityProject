"""Turns trips into a time-sorted list of connections for one travel date."""
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, timedelta

from .gtfs import Feed

DAY = 1440
WINDOW_DAYS = 4  # searches can find journeys lasting up to four days


@dataclass
class Connections:
    """One train moving between two consecutive stops, in parallel lists sorted by departure.

    Times are minutes from midnight at the start of the travel date.
    """
    day: date
    dep: list[int]
    arr: list[int]
    frm: list[int]
    to: list[int]
    run: list[int]        # index into `runs`
    pos: list[int]        # position of the departure stop within the trip
    runs: list[tuple[int, date, int]]  # (trip index, date it starts, delay in minutes)

    def first_after(self, minute: int) -> int:
        return bisect_left(self.dep, minute)


def build(feed: Feed, day: date, delays: dict[tuple[int, date], int] | None = None) -> Connections:
    """Every connection that departs within the search window.

    A train that left its first station days earlier can still be running today, so each trip
    is checked for every start date whose journey overlaps the window.
    `delays` shifts a particular run of a train by some minutes, for "my train is late" searches.
    """
    delays = delays or {}
    rows: list[tuple[int, int, int, int, int, int]] = []
    runs: list[tuple[int, date, int]] = []
    end = WINDOW_DAYS * DAY
    for t, trip in enumerate(feed.trips):
        first = trip.stops[0][2]
        last = trip.stops[-1][1]
        for offset in range(-(last // DAY) - 1, WINDOW_DAYS):
            start = day + timedelta(days=offset)
            shift = offset * DAY
            if shift + last < 0 or shift + first >= end or not trip.service.runs_on(start):
                continue
            late = delays.get((t, start), 0)
            shift += late
            r = len(runs)
            runs.append((t, start, late))
            stops = trip.stops
            for i in range(len(stops) - 1):
                d = stops[i][2] + shift
                if 0 <= d < end:
                    rows.append((d, stops[i + 1][1] + shift, stops[i][0], stops[i + 1][0], r, i))
    rows.sort()
    if not rows:
        return Connections(day, [], [], [], [], [], [], runs)
    dep, arr, frm, to, run, pos = (list(col) for col in zip(*rows))
    return Connections(day, dep, arr, frm, to, run, pos, runs)
