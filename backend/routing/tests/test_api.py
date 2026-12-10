"""Endpoint test with every external API mocked."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from routing.services.directions import NoRouteFound, RouteOption
from routing.services.geocoding import LocationNotFound, Place
from routing.services.http import ExternalServiceError
from routing.services.weather import HourlyForecast

URL = "/api/routes/plan"
CALM, STORM = (5.0, 0.0, 0.0), (50.0, 0.0, 0.0)  # (wind mph, rain, snow)


def departure() -> datetime:
    return (datetime.now(UTC) + timedelta(hours=2)).replace(minute=0, second=0, microsecond=0)


def fake_forecasts(weather):
    def build(points, start, end):
        hours = int((end - start).total_seconds() // 3600) + 2
        times = [start.replace(minute=0, second=0, microsecond=0) + timedelta(hours=h) for h in range(hours)]
        series = []
        for lat, lon in points:
            wind, rain, snow = weather(lat, lon)
            series.append(HourlyForecast(times, [wind] * hours, [rain] * hours, [snow] * hours))
        return series

    return build


def stormy_north_west(lat, lon):
    return STORM if lat >= 41.5 and lon <= -89.5 else CALM


ROUTES = [
    # Fast route through the storm (north-west of 41.5N, 89.5W is stormy in the fake weather).
    RouteOption([(41.0, -90.0), (42.0, -90.0), (43.0, -90.0)], 138, 2.0 * 3600),
    # Slower route that stays east of the storm.
    RouteOption([(41.0, -90.0), (41.0, -89.0), (41.4, -88.5), (43.0, -88.0)], 190, 3.0 * 3600),
]


@pytest.fixture
def client():
    return APIClient()


def payload(**overrides):
    body = {
        "origin": "Peoria, IL",
        "destination": "Madison, WI",
        "departure": departure().isoformat(),
        "load_lb": 35_000,
        "interval_miles": 25,
    }
    body.update(overrides)
    return body


@patch("routing.planner.hourly_forecasts", side_effect=fake_forecasts(stormy_north_west))
@patch("routing.planner.route_options", return_value=(ROUTES, []))
@patch(
    "routing.planner.geocode", side_effect=lambda q: Place(q, 41.0, -90.0) if "Peoria" in q else Place(q, 43.0, -89.4)
)
def test_plan_recommends_the_safer_route(_geo, _routes, _weather, client):
    response = client.post(URL, payload(), format="json")

    assert response.status_code == 200, response.content
    body = response.json()
    assert [r["id"] for r in body["routes"]] == ["A", "B"]
    # 50 mph wind with a 35,000 lb load is No Travel, so the fast route A loses.
    assert body["recommended_id"] == "B"
    route_a = body["routes"][0]
    assert route_a["summary"]["no_travel_miles"] > 0
    assert route_a["checkpoints"][0]["mile"] == 0
    stormy = max(route_a["checkpoints"], key=lambda c: c["level"])
    assert stormy["factors"] == {"wind": 3, "rain": 0, "snow": 0, "load": 4}  # 50 mph Severe, load rule No Travel
    assert body["heatmap"]["points"]
    assert len(body["heatmap"]["hours"]) == 49
    assert len(body["heatmap"]["levels"]) == 49
    assert all(step > 0 for step in body["heatmap"]["cell_deg"])


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"load_lb": 0}, "load_lb"),
        ({"interval_miles": 30}, "interval_miles"),
        ({"departure": "2020-01-01T00:00:00Z"}, "departure"),
        ({"origin": ""}, "origin"),
    ],
)
def test_validation_errors(client, overrides, field):
    response = client.post(URL, payload(**overrides), format="json")
    assert response.status_code == 400
    assert field in response.json()


@patch("routing.planner.geocode", side_effect=LocationNotFound("Atlantis"))
def test_unknown_location(_geo, client):
    response = client.post(URL, payload(origin="Atlantis"), format="json")
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "Atlantis" in detail
    assert "Check the spelling" in detail


@patch("routing.planner.route_options", side_effect=NoRouteFound("Impossible route between points"))
@patch("routing.planner.geocode", side_effect=lambda q: Place(q, 21.3 if "Honolulu" in q else 34.05, -157.9))
def test_no_road_between_places_is_a_clear_400(_geo, _routes, client):
    response = client.post(URL, payload(origin="Honolulu, HI", destination="Los Angeles, CA"), format="json")
    assert response.status_code == 400
    assert "No road route" in response.json()["detail"]


@patch("routing.planner.geocode", side_effect=lambda q: Place("Chicago, Illinois", 41.8781, -87.6298))
def test_two_names_for_the_same_place_is_a_clear_400(_geo, client):
    response = client.post(URL, payload(origin="Chicago", destination="Chicago, IL"), format="json")
    assert response.status_code == 400
    assert "same place" in response.json()["detail"]


def test_identical_origin_and_destination_text_is_rejected(client):
    response = client.post(URL, payload(origin="Denver, CO", destination="denver, co"), format="json")
    assert response.status_code == 400
    assert "different" in str(response.json())


@patch("routing.planner.route_options", side_effect=ExternalServiceError("routing", "503"))
@patch("routing.planner.geocode", side_effect=lambda q: Place(q, 41.0, -90.0 if "Peoria" in q else -89.0))
def test_routing_service_down_is_a_502(_geo, _routes, client):
    response = client.post(URL, payload(), format="json")
    assert response.status_code == 502
    assert "routing" in response.json()["detail"]


@patch("routing.planner.hourly_forecasts", side_effect=fake_forecasts(stormy_north_west))
@patch("routing.planner.route_options", return_value=(ROUTES, []))
@patch("routing.planner.geocode")
def test_plan_with_picked_suggestions_skips_geocoding(geo, routes, _weather, client):
    body = payload(
        origin="Peoria, Illinois",
        destination="Madison, Wisconsin",
        origin_point={"lat": 40.69, "lon": -89.59},
        destination_point={"lat": 43.07, "lon": -89.40},
    )
    response = client.post(URL, body, format="json")
    assert response.status_code == 200, response.content
    geo.assert_not_called()
    routes.assert_called_once_with((40.69, -89.59), (43.07, -89.40))
    assert response.json()["destination"]["name"] == "Madison, Wisconsin"


@pytest.mark.parametrize(
    "point",
    [{"lat": 95, "lon": 0}, {"lat": 0, "lon": -200}, {"lat": "north", "lon": 0}, {"lat": 40}],
)
def test_invalid_picked_point_is_rejected(client, point):
    response = client.post(URL, payload(origin_point=point), format="json")
    assert response.status_code == 400
    assert "origin_point" in response.json()
