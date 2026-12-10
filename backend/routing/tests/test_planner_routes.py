"""Unit tests for how plan_trip builds the routes from origin to destination.

Geocoding, routing and weather are replaced by fakes; the planner and all the
domain logic run for real.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

from routing.domain.geo import cumulative_miles
from routing.planner import SamePlace, TripOutOfRange, TripRequest, plan_trip
from routing.services.directions import RouteOption
from routing.services.geocoding import Place
from routing.services.weather import HourlyForecast

PEORIA = Place("Peoria, Illinois", 40.69, -89.59)
MADISON = Place("Madison, Wisconsin", 43.07, -89.40)

FAST = RouteOption([(40.69, -89.59), (41.5, -89.5), (43.07, -89.40)], 175.0, 3.0 * 3600)
MEDIUM = RouteOption([(40.69, -89.59), (41.6, -89.0), (43.07, -89.40)], 190.0, 3.5 * 3600, via_detour=True)
SLOW = RouteOption([(40.69, -89.59), (41.6, -90.2), (43.07, -89.40)], 205.0, 4.0 * 3600, via_detour=True)


def calm_weather(points, start, end):
    hours = int((end - start).total_seconds() // 3600) + 2
    base = start.replace(minute=0, second=0, microsecond=0)
    times = [base + timedelta(hours=h) for h in range(hours)]
    return [HourlyForecast(times, [5.0] * hours, [0.0] * hours, [0.0] * hours) for _ in points]


def departure() -> datetime:
    return (datetime.now(UTC) + timedelta(hours=2)).replace(minute=0, second=0, microsecond=0)


def trip(interval: int = 25, **kw) -> TripRequest:
    values = {"origin": "Peoria, IL", "destination": "Madison, WI", "departure": departure(), "load_lb": 20_000}
    values.update(kw)
    return TripRequest(interval_miles=interval, **values)


@pytest.fixture
def fakes():
    places = {"Peoria, IL": PEORIA, "Madison, WI": MADISON}
    with (
        patch("routing.planner.geocode", side_effect=lambda q: places[q]) as geo,
        patch("routing.planner.route_options", return_value=([FAST, MEDIUM, SLOW], [])) as routes,
        patch("routing.planner.hourly_forecasts", side_effect=calm_weather) as weather,
    ):
        yield geo, routes, weather


def test_routes_are_requested_from_origin_to_destination(fakes):
    geo, routes, _ = fakes
    result = plan_trip(trip())

    assert [c.args[0] for c in geo.call_args_list] == ["Peoria, IL", "Madison, WI"]
    routes.assert_called_once_with((PEORIA.lat, PEORIA.lon), (MADISON.lat, MADISON.lon))
    assert result["origin"] == {"name": PEORIA.name, "lat": PEORIA.lat, "lon": PEORIA.lon}
    assert result["destination"] == {"name": MADISON.name, "lat": MADISON.lat, "lon": MADISON.lon}


def test_three_routes_labelled_a_b_c_in_fastest_first_order(fakes):
    result = plan_trip(trip())
    assert [(r["id"], r["label"]) for r in result["routes"]] == [("A", "Route A"), ("B", "Route B"), ("C", "Route C")]
    durations = [r["summary"]["duration_s"] for r in result["routes"]]
    assert durations == sorted(durations)


def test_each_route_starts_at_origin_and_ends_at_destination(fakes):
    for route in plan_trip(trip())["routes"]:
        assert route["geometry"][0] == [PEORIA.lat, PEORIA.lon]
        assert route["geometry"][-1] == [MADISON.lat, MADISON.lon]
        first, last = route["checkpoints"][0], route["checkpoints"][-1]
        assert (first["lat"], first["lon"]) == (PEORIA.lat, PEORIA.lon)
        assert (last["lat"], last["lon"]) == (MADISON.lat, MADISON.lon)


def test_route_summary_distance_duration_and_arrival(fakes):
    start = departure()
    route_a = plan_trip(trip(departure=start))["routes"][0]["summary"]
    assert route_a["distance_miles"] == 175.0
    assert route_a["duration_s"] == 3 * 3600
    assert datetime.fromisoformat(route_a["arrival"]) == start + timedelta(hours=3)


def test_detour_flag_is_passed_to_the_client(fakes):
    assert [r["via_detour"] for r in plan_trip(trip())["routes"]] == [False, True, True]


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_checkpoints_run_from_mile_zero_to_the_end_of_each_route(fakes, interval):
    for route, option in zip(plan_trip(trip(interval))["routes"], [FAST, MEDIUM, SLOW], strict=True):
        miles = [c["mile"] for c in route["checkpoints"]]
        assert miles[0] == 0
        assert miles[-1] == pytest.approx(cumulative_miles(option.coords)[-1], abs=0.1)
        assert all(b - a <= interval + 0.1 for a, b in zip(miles, miles[1:], strict=False))
        assert route["summary"]["checkpoint_count"] == len(miles)


def test_checkpoint_arrival_times_go_from_departure_to_arrival(fakes):
    start = departure()
    for route in plan_trip(trip(departure=start))["routes"]:
        etas = [datetime.fromisoformat(c["eta"]) for c in route["checkpoints"]]
        assert etas[0] == start
        assert etas[-1] == datetime.fromisoformat(route["summary"]["arrival"])
        assert etas == sorted(etas)


def test_one_route_only_still_plans_and_passes_the_warning(fakes):
    _, routes, _ = fakes
    routes.return_value = ([FAST], ["The routing service found only 1 distinct route(s) for this trip."])
    result = plan_trip(trip())
    assert [r["id"] for r in result["routes"]] == ["A"]
    assert result["recommended_id"] == "A"
    assert result["warnings"] == ["The routing service found only 1 distinct route(s) for this trip."]


def test_same_weather_recommends_the_fastest_route(fakes):
    result = plan_trip(trip())
    assert result["recommended_id"] == "A"


def test_names_that_point_to_the_same_place_are_rejected(fakes):
    geo, routes, _ = fakes
    geo.side_effect = lambda q: Place(q, 41.8781, -87.6298)  # "Chicago" and "Chicago, IL"
    with pytest.raises(SamePlace):
        plan_trip(trip(origin="Chicago", destination="Chicago, IL"))
    routes.assert_not_called()


def test_trip_ending_past_the_forecast_range_is_rejected(fakes):
    _, routes, _ = fakes
    very_long = RouteOption([(40.69, -89.59), (43.07, -89.40)], 175.0, 20 * 24 * 3600)
    routes.return_value = ([very_long], [])
    with pytest.raises(TripOutOfRange):
        plan_trip(trip())


def test_geometry_is_simplified_and_rounded_for_the_map(fakes):
    _, routes, _ = fakes
    straight = [(40.0 + i * 0.01, -89.5) for i in range(301)]  # 301 points on a straight line
    routes.return_value = ([RouteOption(straight, 207.0, 3.5 * 3600)], [])
    geometry = plan_trip(trip())["routes"][0]["geometry"]
    assert geometry == [[40.0, -89.5], [43.0, -89.5]]


# --- Picked suggestions (exact coordinates) ---------------------------------------------------


def test_picked_places_are_used_as_is_without_geocoding(fakes):
    geo, routes, _ = fakes
    result = plan_trip(
        trip(
            origin="New York, New York",
            destination="Columbus, Ohio",
            origin_point=(40.7127, -74.006),
            destination_point=(39.9623, -83.0007),
        )
    )
    geo.assert_not_called()
    routes.assert_called_once_with((40.7127, -74.006), (39.9623, -83.0007))
    assert result["origin"] == {"name": "New York, New York", "lat": 40.7127, "lon": -74.006}
    assert result["destination"]["name"] == "Columbus, Ohio"


def test_one_picked_place_and_one_typed_place(fakes):
    geo, routes, _ = fakes
    plan_trip(trip(destination_point=(39.9623, -83.0007)))
    assert [c.args[0] for c in geo.call_args_list] == ["Peoria, IL"]  # only the typed one
    routes.assert_called_once_with((PEORIA.lat, PEORIA.lon), (39.9623, -83.0007))


def test_picked_points_at_the_same_spot_are_rejected(fakes):
    with pytest.raises(SamePlace):
        plan_trip(trip(origin_point=(39.96, -83.0), destination_point=(39.961, -83.001)))
