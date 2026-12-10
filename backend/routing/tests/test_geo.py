"""Unit tests for the route geometry helpers (domain/geo.py)."""

import pytest

from routing.domain.geo import (
    cumulative_miles,
    haversine_miles,
    offset_point,
    point_at_mile,
    simplify,
)

CHICAGO = (41.8781, -87.6298)
DENVER = (39.7392, -104.9903)
NEW_YORK = (40.7128, -74.0060)
LOS_ANGELES = (34.0522, -118.2437)


# --- Straight-line distance --------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b", "miles"),
    [
        (CHICAGO, DENVER, 920),  # published great-circle distances, ±1%
        (NEW_YORK, LOS_ANGELES, 2445),
        ((0.0, 0.0), (1.0, 0.0), 69.1),  # one degree of latitude
    ],
)
def test_haversine_matches_known_distances(a, b, miles):
    assert haversine_miles(a, b) == pytest.approx(miles, rel=0.01)


def test_haversine_is_symmetric_and_zero_for_the_same_point():
    assert haversine_miles(CHICAGO, DENVER) == pytest.approx(haversine_miles(DENVER, CHICAGO))
    assert haversine_miles(CHICAGO, CHICAGO) == 0


def test_haversine_crosses_the_antimeridian_the_short_way():
    assert haversine_miles((0.0, 179.5), (0.0, -179.5)) == pytest.approx(69.1, rel=0.01)


# --- Distance along a route --------------------------------------------------------


def test_cumulative_miles_adds_up_each_leg():
    route = [(40.0, -90.0), (41.0, -90.0), (41.0, -89.0)]
    totals = cumulative_miles(route)
    assert totals[0] == 0
    assert totals[1] == pytest.approx(haversine_miles(route[0], route[1]))
    assert totals[2] == pytest.approx(totals[1] + haversine_miles(route[1], route[2]))
    assert totals == sorted(totals)  # never goes backwards


def test_cumulative_miles_ignores_repeated_points():
    assert cumulative_miles([(40.0, -90.0), (40.0, -90.0), (41.0, -90.0)])[1] == 0


# --- Point at a given mile --------------------------------------------------------


ROUTE = [(40.0, -90.0), (41.0, -90.0), (42.0, -90.0)]  # straight north, ~138 miles
TOTALS = cumulative_miles(ROUTE)


def test_point_at_mile_returns_origin_and_destination_at_the_ends():
    assert point_at_mile(ROUTE, TOTALS, 0) == ROUTE[0]
    assert point_at_mile(ROUTE, TOTALS, TOTALS[-1]) == ROUTE[-1]


def test_point_at_mile_clamps_outside_the_route():
    assert point_at_mile(ROUTE, TOTALS, -10) == ROUTE[0]
    assert point_at_mile(ROUTE, TOTALS, TOTALS[-1] + 100) == ROUTE[-1]


def test_point_at_mile_interpolates_inside_a_leg():
    lat, lon = point_at_mile(ROUTE, TOTALS, TOTALS[1] / 2)
    assert lat == pytest.approx(40.5)
    assert lon == pytest.approx(-90.0)


def test_point_at_mile_lands_exactly_on_a_vertex():
    assert point_at_mile(ROUTE, TOTALS, TOTALS[1]) == pytest.approx(ROUTE[1])


def test_point_at_mile_is_that_far_along_the_route():
    for mile in (10, 50, 100, 130):
        point = point_at_mile(ROUTE, TOTALS, mile)
        assert haversine_miles(ROUTE[0], point) == pytest.approx(mile, rel=0.001)


# --- Offset point (used for detour waypoints) --------------------------------------


def test_offset_point_moves_the_requested_distance():
    start = (40.0, -95.0)
    north = offset_point(start, 30, 0)
    east = offset_point(start, 0, 30)
    assert haversine_miles(start, north) == pytest.approx(30, rel=0.01)
    assert haversine_miles(start, east) == pytest.approx(30, rel=0.01)
    assert north[0] > start[0] and north[1] == start[1]
    assert east[1] > start[1] and east[0] == start[0]


def test_offset_point_negative_values_go_south_and_west():
    lat, lon = offset_point((40.0, -95.0), -10, -10)
    assert lat < 40.0 and lon < -95.0


# --- Simplification for display --------------------------------------------------------


def test_simplify_keeps_origin_and_destination():
    wiggly = [(40.0 + i * 0.01, -90.0 + (0.0001 if i % 2 else 0)) for i in range(50)]
    result = simplify(wiggly, 0.001)
    assert result[0] == wiggly[0]
    assert result[-1] == wiggly[-1]


def test_simplify_drops_points_on_a_straight_line():
    straight = [(40.0 + i * 0.1, -90.0) for i in range(20)]
    assert simplify(straight, 0.0005) == [straight[0], straight[-1]]


def test_simplify_keeps_a_real_turn():
    corner = [(40.0, -90.0), (40.5, -90.0), (41.0, -90.0), (41.0, -89.5), (41.0, -89.0)]
    assert (41.0, -90.0) in simplify(corner, 0.0005)


def test_simplify_keeps_the_original_order():
    route = [(40.0, -90.0), (40.3, -89.8), (40.1, -89.5), (40.6, -89.2), (40.2, -89.0)]
    result = simplify(route, 0.0005)
    assert result == [p for p in route if p in result]


@pytest.mark.parametrize("route", [[], [(40.0, -90.0)], [(40.0, -90.0), (41.0, -90.0)]])
def test_simplify_short_routes_are_unchanged(route):
    assert simplify(route, 0.1) == route
