"""Unit tests for finding routes from origin to destination (services/directions.py).

The OSRM server is faked at the HTTP layer (requests.Session.get), so these
tests also go through the real `get_json` helper: status codes, JSON parsing
and error mapping are exercised exactly as in production.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch
from urllib.parse import unquote

import pytest
import requests

from routing.domain.geo import haversine_miles
from routing.services.directions import (
    DETOUR_OFFSETS,
    NoRouteFound,
    RouteOption,
    route_options,
)
from routing.services.http import ExternalServiceError

CHICAGO = (41.8781, -87.6298)
DENVER = (39.7392, -104.9903)
METERS_PER_MILE = 1609.344


# --- Fake OSRM ---------------------------------------------------------------


class FakeResponse:
    def __init__(self, status: int, body: Any, headers: dict[str, str] | None = None):
        self.status_code = status
        self._body = body
        self.headers = headers or {}

    def json(self) -> Any:
        return self._body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error", response=self)


def osrm_route(miles: float, hours: float, lonlat: list[tuple[float, float]] | None = None) -> dict:
    coords = lonlat or [(CHICAGO[1], CHICAGO[0]), (DENVER[1], DENVER[0])]
    return {
        "distance": miles * METERS_PER_MILE,
        "duration": hours * 3600,
        "geometry": {"type": "LineString", "coordinates": [list(c) for c in coords]},
    }


def ok(*routes: dict) -> FakeResponse:
    return FakeResponse(200, {"code": "Ok", "routes": list(routes)})


class FakeOsrm:
    """Answers the direct request and each detour request from queued replies."""

    def __init__(self, direct: FakeResponse | Exception, detours: list[FakeResponse | Exception] | None = None):
        self.direct = direct
        self.detours = list(detours or [])
        self.calls: list[tuple[list[tuple[float, float]], dict]] = []

    def __call__(self, url: str, params: dict, timeout: float) -> FakeResponse:
        path = unquote(url.rsplit("/", 1)[-1])
        waypoints = [tuple(float(v) for v in p.split(",")) for p in path.split(";")]  # (lon, lat)
        self.calls.append((waypoints, params))
        reply = self.direct if len(waypoints) == 2 else self._next_detour()
        if isinstance(reply, Exception):
            raise reply
        return reply

    def _next_detour(self) -> FakeResponse | Exception:
        return self.detours.pop(0) if self.detours else ok()

    @property
    def detour_calls(self) -> list[tuple[list[tuple[float, float]], dict]]:
        return [c for c in self.calls if len(c[0]) == 3]


@pytest.fixture
def osrm(request):
    """Install a FakeOsrm built from the test's `osrm_replies` marker."""
    marker = request.node.get_closest_marker("osrm_replies")
    fake = FakeOsrm(*marker.args) if marker else FakeOsrm(ok(osrm_route(1000, 15)))
    with patch("routing.services.http._session.get", side_effect=fake), patch("routing.services.http.time.sleep"):
        yield fake


# --- Request sent to OSRM -------------------------------------------------------


@pytest.mark.osrm_replies(ok(osrm_route(1000, 15), osrm_route(1050, 16), osrm_route(1100, 17)))
def test_request_sends_lon_lat_order_and_asks_for_alternatives(osrm):
    route_options(CHICAGO, DENVER)

    waypoints, params = osrm.calls[0]
    assert waypoints == [(-87.6298, 41.8781), (-104.9903, 39.7392)]  # OSRM wants lon,lat
    assert params["alternatives"] == "3"
    assert params["overview"] == "full"  # full geometry, needed to place checkpoints
    assert params["geometries"] == "geojson"


# --- Parsing the answer ---------------------------------------------------------


@pytest.mark.osrm_replies(
    ok(
        osrm_route(1, 1, lonlat=[(-87.6, 41.8), (-88.0, 41.0)]),
        osrm_route(2, 2),
        osrm_route(3, 3),
    )
)
def test_geometry_is_converted_to_lat_lon_and_units_to_miles(osrm):
    options, _ = route_options(CHICAGO, DENVER)

    first = options[0]
    assert first.coords == [(41.8, -87.6), (41.0, -88.0)]
    assert first.distance_miles == pytest.approx(1.0)
    assert first.duration_s == pytest.approx(3600)


@pytest.mark.osrm_replies(ok(osrm_route(1000, 10), osrm_route(1050, 12), osrm_route(1100, 14)))
def test_truck_duration_factor_slows_down_car_times(osrm, settings):
    settings.TRUCK_DURATION_FACTOR = 1.5
    options, _ = route_options(CHICAGO, DENVER)
    assert [o.duration_s for o in options] == pytest.approx([15 * 3600, 18 * 3600, 21 * 3600])


@pytest.mark.osrm_replies(ok(osrm_route(1100, 17), osrm_route(1000, 15), osrm_route(1050, 16)))
def test_routes_are_returned_fastest_first(osrm):
    options, _ = route_options(CHICAGO, DENVER)
    assert [o.duration_s / 3600 for o in options] == pytest.approx([15, 16, 17])


@pytest.mark.osrm_replies(ok(osrm_route(1000, 15), osrm_route(1050, 16), osrm_route(1100, 17), osrm_route(1200, 18)))
def test_never_more_than_three_routes(osrm):
    options, warnings = route_options(CHICAGO, DENVER)
    assert len(options) == 3
    assert warnings == []


# --- Three alternatives straight from OSRM ----------------------------------------


@pytest.mark.osrm_replies(ok(osrm_route(1000, 15), osrm_route(1050, 16), osrm_route(1100, 17)))
def test_no_detour_requests_when_osrm_already_gives_three(osrm):
    options, warnings = route_options(CHICAGO, DENVER)
    assert len(osrm.calls) == 1
    assert not any(o.via_detour for o in options)
    assert warnings == []


# --- Detour alternatives ------------------------------------------------------------


@pytest.mark.osrm_replies(
    ok(osrm_route(1000, 15)),
    [ok(osrm_route(1080, 16.5)), ok(osrm_route(1150, 17.5))],
)
def test_fills_up_to_three_routes_through_detour_waypoints(osrm):
    options, warnings = route_options(CHICAGO, DENVER)

    assert len(options) == 3
    assert [o.via_detour for o in options] == [False, True, True]
    assert warnings == []
    for waypoints, params in osrm.detour_calls:
        assert waypoints[0] == (-87.6298, 41.8781)  # still starts at the origin
        assert waypoints[-1] == (-104.9903, 39.7392)  # and ends at the destination
        assert params["alternatives"] == "false"


@pytest.mark.osrm_replies(ok(osrm_route(1000, 15)), [ok(osrm_route(1080, 16.5)), ok(osrm_route(1150, 17.5))])
def test_stops_asking_once_it_has_three_routes(osrm):
    route_options(CHICAGO, DENVER)
    assert len(osrm.detour_calls) == 2  # not all four offsets


def _via(call) -> tuple[float, float]:
    lon, lat = call[0][1]
    return lat, lon


@pytest.mark.osrm_replies(ok(osrm_route(500, 8)), [ok(osrm_route(560, 9)), ok(osrm_route(600, 10))])
def test_detour_waypoints_sit_either_side_of_the_midpoint(osrm):
    origin, destination = (40.0, -100.0), (40.0, -90.0)  # due east
    route_options(origin, destination)

    mid = (40.0, -95.0)
    straight = haversine_miles(origin, destination)
    left, right = (_via(c) for c in osrm.detour_calls)

    # Heading east, "left" is north and "right" is south of the midpoint.
    assert left[0] > mid[0] and right[0] < mid[0]
    assert left[1] == pytest.approx(mid[1], abs=0.01)
    assert right[1] == pytest.approx(mid[1], abs=0.01)
    # Each waypoint is 15% of the straight-line trip away from the midpoint.
    for via in (left, right):
        assert haversine_miles(mid, via) == pytest.approx(DETOUR_OFFSETS[0] * straight, rel=0.02)


@pytest.mark.osrm_replies(ok(osrm_route(500, 8)), [ok(osrm_route(560, 9)), ok(osrm_route(600, 10))])
def test_detour_is_perpendicular_for_a_northbound_trip(osrm):
    route_options((35.0, -100.0), (45.0, -100.0))  # due north
    left, right = (_via(c) for c in osrm.detour_calls)
    # Heading north, "left" is west and "right" is east; latitude stays at the midpoint.
    assert left[1] < -100.0 < right[1]
    assert left[0] == pytest.approx(40.0, abs=0.01) and right[0] == pytest.approx(40.0, abs=0.01)


@pytest.mark.osrm_replies(
    ok(osrm_route(1000, 15)),
    [
        ok(osrm_route(1005, 15.1)),  # within 1% of the direct route: same road, skipped
        ok(osrm_route(1080, 16.5)),
        ok(osrm_route(1082, 16.55)),  # duplicate of the previous detour, skipped
        ok(osrm_route(1150, 17.5)),
    ],
)
def test_near_identical_routes_are_not_counted_twice(osrm):
    options, warnings = route_options(CHICAGO, DENVER)
    assert [round(o.distance_miles) for o in options] == [1000, 1080, 1150]
    assert len(osrm.detour_calls) == 4
    assert warnings == []


@pytest.mark.osrm_replies(ok(osrm_route(1000, 15)), [ok(osrm_route(1001, 15.01))] * 4)
def test_warns_when_fewer_than_three_distinct_routes_exist(osrm):
    options, warnings = route_options(CHICAGO, DENVER)
    assert len(options) == 1
    assert warnings == ["The routing service found only 1 distinct route(s) for this trip."]


@pytest.mark.osrm_replies(
    ok(osrm_route(1000, 15)),
    [
        requests.ConnectionError("network down"),
        FakeResponse(400, {"code": "NoRoute", "message": "Impossible route between points"}),
        ok(osrm_route(1080, 16.5)),
        ok(osrm_route(1150, 17.5)),
    ],
)
def test_a_failed_detour_does_not_fail_the_trip(osrm):
    options, warnings = route_options(CHICAGO, DENVER)
    assert len(options) == 3
    assert warnings == []


# --- No route / errors ------------------------------------------------------------------


@pytest.mark.osrm_replies(FakeResponse(400, {"code": "NoRoute", "message": "Impossible route between points"}))
def test_no_road_between_places_is_reported_as_no_route(osrm):
    honolulu, los_angeles = (21.307, -157.858), (34.052, -118.244)
    with pytest.raises(NoRouteFound):
        route_options(honolulu, los_angeles)


@pytest.mark.osrm_replies(ok())
def test_empty_route_list_is_reported_as_no_route(osrm):
    with pytest.raises(NoRouteFound):
        route_options(CHICAGO, DENVER)


@pytest.mark.osrm_replies(FakeResponse(503, {"message": "busy"}))
def test_server_failure_is_a_service_error_not_no_route(osrm):
    with pytest.raises(ExternalServiceError) as info:
        route_options(CHICAGO, DENVER)
    assert not isinstance(info.value, NoRouteFound)
    assert len(osrm.calls) == 3  # first try + 2 retries


# --- Caching ----------------------------------------------------------------------------------


@pytest.mark.osrm_replies(ok(osrm_route(1000, 15), osrm_route(1050, 16), osrm_route(1100, 17)))
def test_same_trip_is_served_from_cache(osrm):
    first = route_options(CHICAGO, DENVER)
    second = route_options(CHICAGO, DENVER)
    assert second == first
    assert len(osrm.calls) == 1


@pytest.mark.osrm_replies(ok(osrm_route(1000, 15), osrm_route(1050, 16), osrm_route(1100, 17)))
def test_reverse_trip_is_a_different_request(osrm):
    route_options(CHICAGO, DENVER)
    route_options(DENVER, CHICAGO)
    assert len(osrm.calls) == 2
    assert osrm.calls[1][0][0] == (-104.9903, 39.7392)  # starts in Denver


def test_route_option_is_immutable():
    option = RouteOption([(1.0, 2.0)], 1.0, 60.0)
    with pytest.raises(AttributeError):
        option.distance_miles = 2.0  # type: ignore[misc]
