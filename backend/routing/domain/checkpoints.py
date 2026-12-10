"""Place weather checkpoints along a route and estimate the truck's arrival time."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from .geo import LatLon, cumulative_miles, point_at_mile

ALLOWED_INTERVALS_MILES = (10, 25, 50)


@dataclass(frozen=True)
class Checkpoint:
    lat: float
    lon: float
    mile: float
    segment_miles: float  # route miles this checkpoint represents
    eta: datetime


def checkpoint_miles(total_miles: float, interval_miles: float) -> list[float]:
    """0, interval, 2*interval, ... plus the destination."""
    if interval_miles <= 0:
        raise ValueError("interval_miles must be positive")
    miles: list[float] = []
    mile = 0.0
    while mile < total_miles:
        miles.append(mile)
        mile += interval_miles
    miles.append(total_miles)
    return miles


def sample_checkpoints(
    coords: Sequence[LatLon],
    interval_miles: float,
    departure: datetime,
    duration_s: float,
) -> list[Checkpoint]:
    """Checkpoints every `interval_miles`, with ETAs.

    ETA model: the provider's total duration spread evenly over the distance
    (constant average speed). Each checkpoint covers the route from the midpoint
    with the previous checkpoint to the midpoint with the next one, so the
    segment miles add up to the route length and the start and end both count.
    """
    if len(coords) < 2:
        raise ValueError("a route needs at least two points")
    cumulative = cumulative_miles(coords)
    total = cumulative[-1]
    miles = checkpoint_miles(total, interval_miles)

    checkpoints = []
    for i, mile in enumerate(miles):
        start = 0.0 if i == 0 else (miles[i - 1] + mile) / 2
        end = total if i == len(miles) - 1 else (mile + miles[i + 1]) / 2
        lat, lon = point_at_mile(coords, cumulative, mile)
        fraction = 0.0 if total == 0 else mile / total
        checkpoints.append(
            Checkpoint(
                lat=lat,
                lon=lon,
                mile=mile,
                segment_miles=end - start,
                eta=departure + timedelta(seconds=duration_s * fraction),
            )
        )
    return checkpoints
