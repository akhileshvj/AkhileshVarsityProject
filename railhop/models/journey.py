"""Model layer: what a search produces.

A Journey is a list of Legs (one per train). Legs point into the day's Connections array by
index instead of copying station names and times, which keeps search results tiny.
"""
from dataclasses import dataclass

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
