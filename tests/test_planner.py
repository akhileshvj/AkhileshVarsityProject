from datetime import date

from railhop.services.planner_service import JourneyQuery
from railhop.views.journey_view import plan_to_dict
from railhop.views.station_view import station_to_dict

MONDAY, SUNDAY = date(2026, 12, 21), date(2026, 12, 27)


def plan(p, frm, to, day=MONDAY, after="08:30", **kw):
    h, m = map(int, after.split(":"))
    return show(p, JourneyQuery(p.by_code[frm], p.by_code[to], day, h * 60 + m, **kw))


def show(p, query):
    return plan_to_dict(p.feed, p.by_code, p.plan(query))["journeys"]


def stations(p, text):
    return [station_to_dict(p.feed, s) for s in p.find_stations(text)]


def route(j):
    return [leg["number"] for leg in j["legs"]]


def test_freight_trains_are_left_out(small):
    assert "901" not in [t.number for t in small.feed.trips]


def test_going_backwards_first_can_be_faster(small):
    journeys = plan(small, "C", "E", nearby=False)
    best = journeys[0]
    assert route(best) == ["102", "103"]
    assert best["arrive"]["time"] == "10:45" and best["changes"] == 1
    assert best["legs"][1]["change"] == 17  # arrives 09:25, express leaves 09:42
    assert any("away from your destination" in n for n in best["notes"])
    assert any(route(j) == ["101"] for j in journeys), "the direct train is still offered, as the option with no changes"


def test_needs_enough_time_to_change(small):
    journeys = plan(small, "C", "E", nearby=False, change=20)
    assert route(journeys[0]) == ["101"], "15 minutes is not enough when 20 are needed"


def test_trains_run_only_on_their_days(small):
    assert route(plan(small, "C", "E", day=SUNDAY, after="07:30", nearby=False)[0]) == ["104"]
    assert all(route(j) != ["104"] for j in plan(small, "C", "E", day=MONDAY, after="07:30", nearby=False))


def test_nearby_station_counts_as_the_destination(small):
    j = plan(small, "C", "E", after="11:45")[0]
    assert route(j) == ["106"]
    assert any("Ernakulam Town" in n for n in j["notes"])
    later = plan(small, "C", "E", after="11:45", nearby=False)
    assert later[0]["depart"]["day"] == 1, "without nearby stations, nothing is left that day"


def test_train_that_started_yesterday_can_be_caught_after_midnight(small):
    journeys = plan(small, "C", "N", after="00:00")
    first = journeys[0]
    assert route(first) == ["105"] and first["legs"][0]["started"] == "2026-12-20"
    assert first["depart"]["time"] == "00:25" and first["arrive"]["time"] == "01:10"


def test_a_late_train_can_make_you_miss_a_connection(small):
    h, m = 8, 30
    late = show(small, JourneyQuery(small.by_code["C"], small.by_code["E"], MONDAY, h * 60 + m, nearby=False, late=("102", "2026-12-21", 20)))
    assert route(late[0]) == ["101"], "arriving at 09:45 misses the 09:42 express"


def test_station_search(small, real):
    assert {s["code"] for s in stations(small, "ernak")} == {"E", "N"}
    assert stations(real, "cngr")[0]["name"] == "Chengannur"
    assert {"ERS", "ERN"} <= {s["code"] for s in stations(real, "ernakulam")}
    assert stations(real, "new del")[0]["code"] == "NDLS"
