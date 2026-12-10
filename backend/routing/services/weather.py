"""Hourly forecasts from Open-Meteo (free, no key), batched for many points."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.core.cache import cache

from ..domain.geo import LatLon
from ..domain.risk import Weather
from .http import ExternalServiceError, get_json

logger = logging.getLogger(__name__)

CACHE_SECONDS = 30 * 60
POINTS_PER_REQUEST = 100  # keeps the URL short and stays well under Open-Meteo limits
CM_PER_INCH = 2.54
SNAP_DEG = 0.05  # about 3.5 miles of latitude


@dataclass(frozen=True)
class HourlyForecast:
    """Hourly forecast at one point. `times` are UTC hours."""

    times: list[datetime]
    wind_mph: list[float]
    rain_in_hr: list[float]
    snow_in_hr: list[float]

    def at(self, moment: datetime) -> tuple[datetime, Weather]:
        """Forecast for the hour closest to `moment`."""
        i = min(range(len(self.times)), key=lambda k: abs(self.times[k] - moment))
        return self.times[i], self.weather(i)

    def weather(self, index: int) -> Weather:
        return Weather(self.wind_mph[index], self.rain_in_hr[index], self.snow_in_hr[index])


def floor_hour(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def hourly_forecasts(points: list[LatLon], start: datetime, end: datetime) -> list[HourlyForecast]:
    """One forecast per point covering [start, end] rounded out to whole hours.

    Open-Meteo's free tier counts every location as one call, so we keep that
    number low:
    - points are snapped to a ~3.5 mile grid (finer than the weather model) and
      de-duplicated, since routes often share their first miles;
    - forecasts are cached per point, so re-planning the same trip with another
      checkpoint spacing only fetches points it has not seen (50-mile
      checkpoints are a subset of 10-mile ones and cost nothing).
    """
    start_hour = floor_hour(start)
    end_hour = floor_hour(end) + timedelta(hours=1)
    snapped = [_snap(p) for p in points]
    unique = list(dict.fromkeys(snapped))

    keys = {p: _cache_key(p, start_hour, end_hour) for p in unique}
    cached = cache.get_many(list(keys.values()))
    by_point = {p: cached[k] for p, k in keys.items() if k in cached}
    missing = [p for p in unique if p not in by_point]
    for i in range(0, len(missing), POINTS_PER_REQUEST):
        chunk = missing[i : i + POINTS_PER_REQUEST]
        fetched = dict(zip(chunk, _fetch_chunk(chunk, start_hour, end_hour), strict=True))
        cache.set_many({keys[p]: f for p, f in fetched.items()}, CACHE_SECONDS)
        by_point.update(fetched)
    return [by_point[p] for p in snapped]


def _snap(point: LatLon) -> LatLon:
    lat, lon = point
    return (round(round(lat / SNAP_DEG) * SNAP_DEG, 3), round(round(lon / SNAP_DEG) * SNAP_DEG, 3))


def _cache_key(point: LatLon, start: datetime, end: datetime) -> str:
    return f"weather:{point[0]:.3f},{point[1]:.3f}:{start:%Y%m%d%H}:{end:%Y%m%d%H}"


def _fetch_chunk(points: list[LatLon], start: datetime, end: datetime) -> list[HourlyForecast]:
    lats = ",".join(f"{lat:.3f}" for lat, _ in points)
    lons = ",".join(f"{lon:.3f}" for _, lon in points)
    data = get_json(
        "weather",
        settings.OPEN_METEO_URL,
        params={
            "latitude": lats,
            "longitude": lons,
            "hourly": "wind_speed_10m,rain,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "start_hour": f"{start:%Y-%m-%dT%H:%M}",
            "end_hour": f"{end:%Y-%m-%dT%H:%M}",
        },
    )
    items = data if isinstance(data, list) else [data]  # single point returns an object
    if len(items) != len(points):
        raise ExternalServiceError("weather", f"expected {len(points)} forecasts, got {len(items)}")
    return [_parse(item) for item in items]


def _parse(item: dict) -> HourlyForecast:
    hourly = item["hourly"]
    snow_factor = 1 / CM_PER_INCH if item.get("hourly_units", {}).get("snowfall") == "cm" else 1.0
    times = [datetime.fromisoformat(t).replace(tzinfo=UTC) for t in hourly["time"]]
    if not times:
        raise ExternalServiceError("weather", "empty forecast (date outside the forecast range?)")
    return HourlyForecast(
        times=times,
        wind_mph=_clean(hourly["wind_speed_10m"]),
        rain_in_hr=_clean(hourly["rain"]),
        snow_in_hr=[v * snow_factor for v in _clean(hourly["snowfall"])],
    )


def _clean(values: list[float | None]) -> list[float]:
    """Open-Meteo uses null for missing hours. Treat them as calm/dry and log it."""
    if any(v is None for v in values):
        logger.info("Forecast has missing hours; treating them as 0")
    return [float(v) if v is not None else 0.0 for v in values]
