from routing.domain.geo import haversine_miles
from routing.domain.heatmap import corridor_grid

ROUTE = [(39.0, -95.0), (39.0, -90.0)]  # about 270 miles west to east


def test_grid_respects_point_cap():
    grid = corridor_grid([ROUTE], buffer_miles=30, max_points=120)
    assert 0 < len(grid.points) <= 120


def test_points_stay_near_the_route():
    grid = corridor_grid([ROUTE], buffer_miles=30, max_points=300)
    for lat, lon in grid.points:
        # Distance to the straight line of latitude 39 (plus one cell of tolerance).
        assert haversine_miles((lat, lon), (39.0, lon)) <= 30 + grid.spacing_miles


def test_empty_routes():
    assert corridor_grid([]).points == []


def test_cells_tile_without_gaps():
    grid = corridor_grid([ROUTE], buffer_miles=30, max_points=300)
    lats = sorted({lat for lat, _ in grid.points})
    # Neighbouring rows are exactly one cell height apart.
    for a, b in zip(lats, lats[1:], strict=False):
        assert abs((b - a) - grid.lat_step) < 1e-3
    assert grid.lon_step > grid.lat_step  # longitude degrees are shorter away from the equator
