from datetime import UTC, datetime, timedelta

import pytest

from routing.domain.checkpoints import checkpoint_miles, sample_checkpoints
from routing.domain.geo import cumulative_miles

DEPARTURE = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)

# Straight line due north, about 138 miles long.
ROUTE = [(40.0, -90.0), (41.0, -90.0), (42.0, -90.0)]


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_spacing_and_endpoints(interval):
    total = cumulative_miles(ROUTE)[-1]
    cps = sample_checkpoints(ROUTE, interval, DEPARTURE, duration_s=3600 * 3)
    assert cps[0].mile == 0
    assert cps[-1].mile == pytest.approx(total)
    assert (cps[0].lat, cps[0].lon) == ROUTE[0]
    assert cps[-1].lat == pytest.approx(ROUTE[-1][0])
    for a, b in zip(cps[:-2], cps[1:-1], strict=False):
        assert b.mile - a.mile == pytest.approx(interval)


def test_segment_miles_cover_whole_route():
    total = cumulative_miles(ROUTE)[-1]
    cps = sample_checkpoints(ROUTE, 25, DEPARTURE, duration_s=7200)
    assert sum(c.segment_miles for c in cps) == pytest.approx(total)


def test_eta_is_proportional_to_distance():
    cps = sample_checkpoints(ROUTE, 50, DEPARTURE, duration_s=4 * 3600)
    assert cps[0].eta == DEPARTURE
    assert cps[-1].eta == DEPARTURE + timedelta(hours=4)
    middle = cps[1]
    fraction = middle.mile / cps[-1].mile
    assert (middle.eta - DEPARTURE).total_seconds() == pytest.approx(4 * 3600 * fraction)


def test_exact_multiple_has_no_duplicate_end():
    assert checkpoint_miles(50, 25) == [0, 25, 50]


def test_invalid_interval():
    with pytest.raises(ValueError):
        checkpoint_miles(100, 0)
