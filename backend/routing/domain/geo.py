"""Small geometry helpers. Points are (lat, lon) tuples in degrees."""

from __future__ import annotations

import math
from collections.abc import Sequence

LatLon = tuple[float, float]

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEGREE_LAT = 69.0


def haversine_miles(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(h))


def cumulative_miles(coords: Sequence[LatLon]) -> list[float]:
    """Distance from the first point to every point along the polyline."""
    totals = [0.0]
    for prev, cur in zip(coords, coords[1:], strict=False):
        totals.append(totals[-1] + haversine_miles(prev, cur))
    return totals


def point_at_mile(coords: Sequence[LatLon], cumulative: Sequence[float], mile: float) -> LatLon:
    """Linear interpolation of the point `mile` miles along the polyline."""
    if mile <= 0:
        return coords[0]
    if mile >= cumulative[-1]:
        return coords[-1]
    # Binary search for the segment containing `mile`.
    lo, hi = 0, len(cumulative) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if cumulative[mid] <= mile:
            lo = mid
        else:
            hi = mid
    seg = cumulative[hi] - cumulative[lo]
    t = 0.0 if seg == 0 else (mile - cumulative[lo]) / seg
    (lat1, lon1), (lat2, lon2) = coords[lo], coords[hi]
    return (lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t)


def offset_point(origin: LatLon, north_miles: float, east_miles: float) -> LatLon:
    lat, lon = origin
    new_lat = lat + north_miles / MILES_PER_DEGREE_LAT
    new_lon = lon + east_miles / (MILES_PER_DEGREE_LAT * max(math.cos(math.radians(lat)), 0.01))
    return (new_lat, new_lon)


def simplify(coords: Sequence[LatLon], tolerance_deg: float) -> list[LatLon]:
    """Ramer-Douglas-Peucker simplification (iterative, planar approximation)."""
    if len(coords) < 3:
        return list(coords)
    keep = [False] * len(coords)
    keep[0] = keep[-1] = True
    stack = [(0, len(coords) - 1)]
    while stack:
        start, end = stack.pop()
        max_dist, index = 0.0, -1
        for i in range(start + 1, end):
            d = _perpendicular_distance(coords[i], coords[start], coords[end])
            if d > max_dist:
                max_dist, index = d, i
        if max_dist > tolerance_deg and index != -1:
            keep[index] = True
            stack.append((start, index))
            stack.append((index, end))
    return [p for p, k in zip(coords, keep, strict=True) if k]


def _perpendicular_distance(p: LatLon, a: LatLon, b: LatLon) -> float:
    (py, px), (ay, ax), (by, bx) = p, a, b
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
