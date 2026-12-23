"""Model layer: a day's timetable as a time-sorted list of connections, and how to build it.

A "connection" is the smallest piece of a journey: one train going from one stop to the next.
Example: 16346 leaves Kayamkulam 11:08, reaches Alappuzha 11:52. One day in India has
about 142,000 of them; a search looks across 4 days (to allow long journeys), about 570,000.

The whole trick of CSA is that this list is sorted by departure time. We pay
O(n log n) to sort once per date, then every search is a cheap linear scan.
The planner caches the result per date, so the sort cost is shared by many searches.
"""
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, timedelta

from .timetable import Feed

DAY = 1440
WINDOW_DAYS = 4  # searches can find journeys lasting up to four days


@dataclass
class Connections:
    """One train moving between two consecutive stops, in parallel lists sorted by departure.

    Times are minutes from midnight at the start of the travel date.

    Design note: this is a "struct of arrays" (dep[i], arr[i], frm[i]... all describe
    connection i) rather than a list of objects. It uses far less memory than 570k Python
    objects and makes the scan loop faster because it only touches the fields it needs.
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
        # Binary search, O(log n): jump straight to the first train leaving after `minute`
        # instead of scanning from midnight.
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
        # The tricky bit about Indian trains: a long-distance train can run for 2-3 days.
        # The Kanyakumari-bound train passing Chengannur today may have left Delhi two days
        # ago, so we check every start date whose journey overlaps our window, and each one
        # only if the train actually runs on that weekday.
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
