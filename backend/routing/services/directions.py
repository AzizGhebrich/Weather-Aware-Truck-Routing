"""Route options from OSRM (free public server, no key).

OSRM returns at most 1-2 alternatives on most trips. When it gives fewer than
three, we ask it again through a detour waypoint placed to one side of the
trip's midpoint. Those are still real routes from the routing engine, not
invented geometry.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from ..domain.geo import LatLon, haversine_miles, offset_point
from .http import ExternalServiceError, get_json

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
WANTED_ROUTES = 3
# Detour offsets as a fraction of the straight-line trip length, + is left.
DETOUR_OFFSETS = (0.15, -0.15, 0.3, -0.3)
SAME_ROUTE_TOLERANCE = 0.01  # within 1% distance and time = same route
NO_ROUTE_CODES = {"NoRoute", "NoSegment"}  # OSRM: no road between / near the points


class NoRouteFound(ExternalServiceError):
    """The routing engine works, but no road connects these places (e.g. across an ocean)."""

    def __init__(self, message: str = "no road route connects these places"):
        super().__init__("routing", message)


@dataclass(frozen=True)
class RouteOption:
    coords: list[LatLon]  # (lat, lon)
    distance_miles: float
    duration_s: float
    via_detour: bool = False


def route_options(origin: LatLon, destination: LatLon) -> tuple[list[RouteOption], list[str]]:
    """Up to three distinct routes, fastest first, plus any warnings."""
    key = f"routes:{origin[0]:.4f},{origin[1]:.4f}:{destination[0]:.4f},{destination[1]:.4f}"
    cached = cache.get(key)
    if cached:
        return cached

    options = _fetch([origin, destination], alternatives=True)
    if not options:
        raise NoRouteFound()

    straight = haversine_miles(origin, destination)
    mid = ((origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2)
    # Unit vector perpendicular to the trip direction, in miles.
    north = (destination[0] - origin[0]) * 69.0
    east = haversine_miles((mid[0], origin[1]), (mid[0], destination[1])) * (1 if destination[1] >= origin[1] else -1)
    norm = max((north**2 + east**2) ** 0.5, 1e-9)
    left = (east / norm, -north / norm)  # rotate 90 degrees

    for fraction in DETOUR_OFFSETS:
        if len(options) >= WANTED_ROUTES:
            break
        shift = straight * fraction
        via = offset_point(mid, left[0] * shift, left[1] * shift)
        try:
            detour = _fetch([origin, via, destination], alternatives=False)
        except ExternalServiceError as exc:
            logger.info("Detour route failed: %s", exc)
            continue
        for option in detour:
            if not any(_same_route(option, existing) for existing in options):
                options.append(RouteOption(option.coords, option.distance_miles, option.duration_s, via_detour=True))

    warnings = []
    if len(options) < WANTED_ROUTES:
        warnings.append(f"The routing service found only {len(options)} distinct route(s) for this trip.")
    result = (sorted(options[:WANTED_ROUTES], key=lambda o: o.duration_s), warnings)
    cache.set(key, result, CACHE_SECONDS)
    return result


def _same_route(a: RouteOption, b: RouteOption) -> bool:
    return (
        abs(a.distance_miles - b.distance_miles) <= SAME_ROUTE_TOLERANCE * b.distance_miles
        and abs(a.duration_s - b.duration_s) <= SAME_ROUTE_TOLERANCE * b.duration_s
    )


def _fetch(points: list[LatLon], alternatives: bool) -> list[RouteOption]:
    path = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in points)
    try:
        data = get_json(
            "routing",
            f"{settings.OSRM_URL}/route/v1/driving/{path}",
            params={
                "alternatives": str(WANTED_ROUTES) if alternatives else "false",
                "overview": "full",
                "geometries": "geojson",
                "steps": "false",
            },
        )
    except ExternalServiceError as exc:
        # OSRM answers "no road here" with HTTP 400 and a code in the body.
        if isinstance(exc.payload, dict) and exc.payload.get("code") in NO_ROUTE_CODES:
            raise NoRouteFound(exc.payload.get("message", "no road route connects these places")) from exc
        raise
    if data.get("code") in NO_ROUTE_CODES:
        raise NoRouteFound(data.get("message", "no road route connects these places"))
    if data.get("code") != "Ok":
        raise ExternalServiceError("routing", data.get("message", data.get("code", "unknown error")))
    return [
        RouteOption(
            coords=[(lat, lon) for lon, lat in route["geometry"]["coordinates"]],
            distance_miles=route["distance"] / 1609.344,
            duration_s=route["duration"] * settings.TRUCK_DURATION_FACTOR,
        )
        for route in data.get("routes", [])
    ]
