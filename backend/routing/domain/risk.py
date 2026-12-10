"""Weather risk rules from the assessment brief. Pure functions, no I/O.

Boundary convention: every band includes its lower bound (e.g. wind 35.0 mph is
High, 34.9 is Moderate). The brief's rain/snow table overlaps at the band edges
(0.25, 0.50, 1.0, 2.0), so each edge value goes to the higher band. The "No Travel"
precipitation bands are strictly greater than the top of Severe (rain > 1.00,
snow > 3.0), as written in the brief.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


# (lower bound, level), checked from the highest band down. Lower bound inclusive.
WIND_MPH_BANDS = (
    (55.0, RiskLevel.NO_TRAVEL),
    (45.0, RiskLevel.SEVERE),
    (35.0, RiskLevel.HIGH),
    (25.0, RiskLevel.MODERATE),
)
RAIN_IN_HR_BANDS = (
    (0.50, RiskLevel.SEVERE),
    (0.25, RiskLevel.HIGH),
    (0.10, RiskLevel.MODERATE),
)
RAIN_NO_TRAVEL_ABOVE = 1.00
SNOW_IN_HR_BANDS = (
    (2.0, RiskLevel.SEVERE),
    (1.0, RiskLevel.HIGH),
    (0.5, RiskLevel.MODERATE),
)
SNOW_NO_TRAVEL_ABOVE = 3.0

# Load rules: (wind lower bound, wind upper bound exclusive, load threshold lb, level)
LOAD_RULES = (
    (45.0, 55.0, 30_000, RiskLevel.NO_TRAVEL),
    (35.0, 45.0, 40_000, RiskLevel.SEVERE),
)


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    reasons: tuple[str, ...]


def _band_level(value: float, bands: tuple[tuple[float, RiskLevel], ...]) -> RiskLevel:
    for lower, level in bands:
        if value >= lower:
            return level
    return RiskLevel.LOW


def wind_level(wind_mph: float) -> RiskLevel:
    return _band_level(wind_mph, WIND_MPH_BANDS)


def rain_level(rain_in_hr: float) -> RiskLevel:
    if rain_in_hr > RAIN_NO_TRAVEL_ABOVE:
        return RiskLevel.NO_TRAVEL
    return _band_level(rain_in_hr, RAIN_IN_HR_BANDS)


def snow_level(snow_in_hr: float) -> RiskLevel:
    if snow_in_hr > SNOW_NO_TRAVEL_ABOVE:
        return RiskLevel.NO_TRAVEL
    return _band_level(snow_in_hr, SNOW_IN_HR_BANDS)


def load_level(wind_mph: float, load_lb: int | None) -> RiskLevel:
    """Extra level forced by the load rules (LOW when no rule applies)."""
    if load_lb is None:
        return RiskLevel.LOW
    for lower, upper, threshold, level in LOAD_RULES:
        if lower <= wind_mph < upper and load_lb > threshold:
            return level
    return RiskLevel.LOW


def weather_level(weather: Weather) -> RiskLevel:
    """Risk from weather alone (used by the corridor heatmap, which has no load)."""
    return max(
        wind_level(weather.wind_mph),
        rain_level(weather.rain_in_hr),
        snow_level(weather.snow_in_hr),
    )


def assess(weather: Weather, load_lb: int | None) -> RiskAssessment:
    """Overall checkpoint level = worst of wind, rain, snow and the load rules.

    Load rules can only raise the level, never lower it.
    """
    factors = [
        (wind_level(weather.wind_mph), f"wind {weather.wind_mph:.0f} mph"),
        (rain_level(weather.rain_in_hr), f"rain {weather.rain_in_hr:.2f} in/hr"),
        (snow_level(weather.snow_in_hr), f"snow {weather.snow_in_hr:.2f} in/hr"),
    ]
    if load_lb is not None:
        factors.append(
            (
                load_level(weather.wind_mph, load_lb),
                f"wind {weather.wind_mph:.0f} mph with {load_lb:,} lb load",
            )
        )
    level = max(lvl for lvl, _ in factors)
    if level == RiskLevel.LOW:
        return RiskAssessment(RiskLevel.LOW, ("conditions below all risk thresholds",))
    reasons = tuple(text for lvl, text in factors if lvl == level)
    return RiskAssessment(level, reasons)
