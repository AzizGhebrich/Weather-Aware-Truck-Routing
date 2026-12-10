"""Use case: plan a trip. Glues the API clients to the pure domain logic."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from .domain.checkpoints import Checkpoint, sample_checkpoints
from .domain.geo import LatLon, haversine_miles, simplify
from .domain.heatmap import CorridorGrid, corridor_grid
from .domain.recommend import RouteCandidate, ScoredSegment, comparison_route, explain, rank, summarize
from .domain.risk import RiskLevel, assess, load_level, rain_level, snow_level, weather_level, wind_level
from .services.directions import RouteOption, route_options
from .services.geocoding import Place, geocode
from .services.weather import HourlyForecast, floor_hour, hourly_forecasts

HEATMAP_HOURS = 48
FORECAST_HORIZON = timedelta(days=15)  # Open-Meteo forecasts reach 16 days
DISPLAY_TOLERANCE_DEG = 0.0005  # about 50 m; keeps map polylines light


SAME_PLACE_MILES = 1.0  # origin and destination closer than this are the same place


class InvalidTrip(Exception):
    """The request is valid on its own but cannot be planned; shown to the user as is."""


class TripOutOfRange(InvalidTrip):
    pass


class SamePlace(InvalidTrip):
    pass


@dataclass(frozen=True)
class TripRequest:
    origin: str
    destination: str
    departure: datetime
    load_lb: int
    interval_miles: int
    origin_point: LatLon | None = None  # from a picked suggestion: no geocoding needed
    destination_point: LatLon | None = None


def plan_trip(req: TripRequest) -> dict[str, Any]:
    origin = _place(req.origin, req.origin_point)
    destination = _place(req.destination, req.destination_point)
    if haversine_miles((origin.lat, origin.lon), (destination.lat, destination.lon)) < SAME_PLACE_MILES:
        raise SamePlace(f"Origin and destination are the same place: {destination.name}.")
    options, warnings = route_options((origin.lat, origin.lon), (destination.lat, destination.lon))

    checkpoints = [sample_checkpoints(o.coords, req.interval_miles, req.departure, o.duration_s) for o in options]
    last_eta = max(cp.eta for cps in checkpoints for cp in cps)
    if last_eta > datetime.now(UTC) + FORECAST_HORIZON:
        raise TripOutOfRange("The trip ends beyond the 15-day weather forecast range.")

    grid = corridor_grid([o.coords for o in options])
    heatmap_start = floor_hour(req.departure)
    all_checkpoints = [cp for cps in checkpoints for cp in cps]

    # The two weather lookups are independent: run them in parallel.
    with ThreadPoolExecutor(max_workers=2) as pool:
        route_weather = pool.submit(
            hourly_forecasts, [(cp.lat, cp.lon) for cp in all_checkpoints], req.departure, last_eta
        )
        heat_weather = pool.submit(
            hourly_forecasts, grid.points, heatmap_start, heatmap_start + timedelta(hours=HEATMAP_HOURS)
        )
        forecasts = iter(route_weather.result())
        heat_forecasts = heat_weather.result()

    routes = []
    candidates = []
    for index, (option, cps) in enumerate(zip(options, checkpoints, strict=True)):
        route_id = "ABC"[index]
        scored = [_score(cp, next(forecasts), req.load_lb) for cp in cps]
        risk = summarize([ScoredSegment(RiskLevel(s["level"]), s["segment_miles"]) for s in scored])
        candidate = RouteCandidate(route_id, f"Route {route_id}", option.duration_s, risk)
        candidates.append(candidate)
        routes.append(_route_payload(candidate, option, scored, req.departure))

    ranked = rank(candidates)
    best = ranked[0]
    return {
        "origin": {"name": origin.name, "lat": origin.lat, "lon": origin.lon},
        "destination": {"name": destination.name, "lat": destination.lat, "lon": destination.lon},
        "departure": req.departure.isoformat(),
        "load_lb": req.load_lb,
        "interval_miles": req.interval_miles,
        "routes": routes,
        "recommended_id": best.route_id,
        "recommendation_reason": explain(best, comparison_route(best, ranked)),
        "heatmap": _heatmap_payload(grid, heat_forecasts, heatmap_start),
        "warnings": warnings,
    }


def _place(text: str, point: LatLon | None) -> Place:
    return Place(name=text, lat=point[0], lon=point[1]) if point else geocode(text)


def _score(cp: Checkpoint, forecast: HourlyForecast, load_lb: int) -> dict[str, Any]:
    forecast_time, weather = forecast.at(cp.eta)
    result = assess(weather, load_lb)
    return {
        "lat": round(cp.lat, 5),
        "lon": round(cp.lon, 5),
        "mile": round(cp.mile, 1),
        "segment_miles": round(cp.segment_miles, 2),
        "eta": cp.eta.isoformat(),
        "forecast_time": forecast_time.isoformat(),
        "wind_mph": round(weather.wind_mph, 1),
        "rain_in_hr": round(weather.rain_in_hr, 3),
        "snow_in_hr": round(weather.snow_in_hr, 3),
        "level": int(result.level),
        "level_label": result.level.label,
        "reasons": list(result.reasons),
        # Level of each factor on its own, so the map can show what drove the risk.
        "factors": {
            "wind": int(wind_level(weather.wind_mph)),
            "rain": int(rain_level(weather.rain_in_hr)),
            "snow": int(snow_level(weather.snow_in_hr)),
            "load": int(load_level(weather.wind_mph, load_lb)),
        },
    }


def _route_payload(
    candidate: RouteCandidate, option: RouteOption, scored: list[dict[str, Any]], departure: datetime
) -> dict[str, Any]:
    risk = candidate.risk
    return {
        "id": candidate.route_id,
        "label": candidate.label,
        "via_detour": option.via_detour,
        "geometry": [[round(lat, 5), round(lon, 5)] for lat, lon in simplify(option.coords, DISPLAY_TOLERANCE_DEG)],
        "summary": {
            "distance_miles": round(option.distance_miles, 1),
            "duration_s": round(option.duration_s),
            "arrival": (departure + timedelta(seconds=option.duration_s)).isoformat(),
            "no_travel_miles": risk.no_travel_miles,
            "severe_miles": risk.severe_miles,
            "high_miles": risk.high_miles,
            "avg_risk": risk.avg_risk,
            "max_level": int(risk.max_level),
            "checkpoint_count": len(scored),
        },
        "checkpoints": scored,
    }


def _heatmap_payload(grid: CorridorGrid, forecasts: list[HourlyForecast], start: datetime) -> dict[str, Any]:
    hours = [start + timedelta(hours=h) for h in range(HEATMAP_HOURS + 1)]
    levels = [[int(weather_level(f.at(hour)[1])) for f in forecasts] for hour in hours]
    return {
        "points": [[lat, lon] for lat, lon in grid.points],
        "spacing_miles": grid.spacing_miles,
        "cell_deg": [grid.lat_step, grid.lon_step],  # [height, width] of one cell
        "hours": [h.isoformat() for h in hours],
        "levels": levels,  # levels[hour][point], 0 (Low) .. 4 (No Travel)
    }
