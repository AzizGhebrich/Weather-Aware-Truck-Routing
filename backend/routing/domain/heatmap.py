"""Grid of points covering a corridor around the routes, for the weather heatmap."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .geo import MILES_PER_DEGREE_LAT, LatLon, cumulative_miles, point_at_mile

DEFAULT_BUFFER_MILES = 30.0
DEFAULT_MAX_POINTS = 300
MIN_SPACING_MILES = 8.0


@dataclass(frozen=True)
class CorridorGrid:
    """Cell centres plus the cell size, so the map can draw cells that tile exactly."""

    points: list[LatLon]
    spacing_miles: float
    lat_step: float = 0.0  # cell height in degrees
    lon_step: float = 0.0  # cell width in degrees


def corridor_grid(
    routes: Sequence[Sequence[LatLon]],
    buffer_miles: float = DEFAULT_BUFFER_MILES,
    max_points: int = DEFAULT_MAX_POINTS,
) -> CorridorGrid:
    """Regular grid cells within `buffer_miles` of any route, at most `max_points`.

    The spacing starts from the corridor area divided by `max_points` and grows
    until the cap holds, so long trips get a coarser grid instead of a slow one.
    """
    routes = [r for r in routes if len(r) >= 2]
    if not routes:
        return CorridorGrid([], 0.0)
    length = sum(cumulative_miles(r)[-1] for r in routes)
    area = max(length, 1.0) * 2 * buffer_miles
    spacing = max(MIN_SPACING_MILES, math.sqrt(area / max_points))
    while True:
        grid = _build_grid(routes, buffer_miles, spacing)
        if len(grid.points) <= max_points:
            return grid
        spacing *= 1.2


def _build_grid(routes: Sequence[Sequence[LatLon]], buffer_miles: float, spacing: float) -> CorridorGrid:
    all_lats = [p[0] for r in routes for p in r]
    mid_lat = (min(all_lats) + max(all_lats)) / 2
    lat_step = spacing / MILES_PER_DEGREE_LAT
    lon_step = spacing / (MILES_PER_DEGREE_LAT * max(math.cos(math.radians(mid_lat)), 0.01))
    reach_rows = math.ceil(buffer_miles / spacing)
    cells: set[tuple[int, int]] = set()

    # Walk each route at half-cell steps and mark the cells within the buffer.
    for route in routes:
        cumulative = cumulative_miles(route)
        steps = max(1, math.ceil(cumulative[-1] / (spacing / 2)))
        for k in range(steps + 1):
            lat, lon = point_at_mile(route, cumulative, cumulative[-1] * k / steps)
            row, col = round(lat / lat_step), round(lon / lon_step)
            for dr in range(-reach_rows, reach_rows + 1):
                for dc in range(-reach_rows, reach_rows + 1):
                    if math.hypot(dr, dc) * spacing <= buffer_miles:
                        cells.add((row + dr, col + dc))

    points = sorted((round(r * lat_step, 4), round(c * lon_step, 4)) for r, c in cells)
    return CorridorGrid(points, round(spacing, 2), round(lat_step, 6), round(lon_step, 6))
