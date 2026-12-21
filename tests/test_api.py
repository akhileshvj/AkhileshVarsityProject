"""Tests the HTTP layer (controllers + views) without the real timetable.

dependency_overrides swaps the PlannerService for one built on the small test network,
which is the payoff of injecting the service instead of importing a global.
"""
import pytest
from fastapi.testclient import TestClient

from railhop.dependencies import get_planner
from railhop.main import app


@pytest.fixture
def client(small):
    app.dependency_overrides[get_planner] = lambda: small
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_station_autocomplete(client):
    r = client.get("/api/stations", params={"q": "chen"})
    assert r.status_code == 200 and r.json()[0]["code"] == "C"


def test_journey_search(client):
    r = client.get("/api/journeys", params={"origin": "C", "target": "E", "day": "2026-12-21", "after": "08:30", "nearby": False})
    body = r.json()
    assert r.status_code == 200
    assert [leg["number"] for leg in body["journeys"][0]["legs"]] == ["102", "103"]
    assert body["origin"]["name"] == "Chengannur" and body["searched"]["ms"] >= 0


def test_bad_input_is_rejected(client):
    assert client.get("/api/journeys", params={"origin": "C", "target": "C", "day": "2026-12-21"}).status_code == 400
    assert client.get("/api/journeys", params={"origin": "XX", "target": "E", "day": "2026-12-21"}).status_code == 404
    assert client.get("/api/journeys", params={"origin": "C", "target": "E", "day": "2026-12-21", "after": "9am"}).status_code == 422


def test_page_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "RailHop" in r.text
