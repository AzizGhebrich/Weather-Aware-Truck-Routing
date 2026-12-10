import pytest

from routing.domain.risk import (
    RiskLevel,
    Weather,
    assess,
    load_level,
    rain_level,
    snow_level,
    weather_level,
    wind_level,
)

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


@pytest.mark.parametrize(
    ("mph", "expected"),
    [(0, L), (24.9, L), (25, M), (34.9, M), (35, H), (44.9, H), (45, S), (54.9, S), (55, N), (80, N)],
)
def test_wind_bands(mph, expected):
    assert wind_level(mph) == expected


@pytest.mark.parametrize(
    ("inches", "expected"),
    [(0, L), (0.09, L), (0.10, M), (0.24, M), (0.25, H), (0.49, H), (0.50, S), (1.00, S), (1.01, N)],
)
def test_rain_bands(inches, expected):
    assert rain_level(inches) == expected


@pytest.mark.parametrize(
    ("inches", "expected"),
    [(0, L), (0.49, L), (0.5, M), (0.99, M), (1.0, H), (1.99, H), (2.0, S), (3.0, S), (3.01, N)],
)
def test_snow_bands(inches, expected):
    assert snow_level(inches) == expected


@pytest.mark.parametrize(
    ("mph", "load", "expected"),
    [
        (45, 30_000, L),  # rule needs load strictly above 30,000 lb
        (45, 30_001, N),
        (54.9, 45_000, N),
        (55, 45_000, L),  # >=55 handled by the wind band itself
        (35, 40_000, L),
        (35, 40_001, S),
        (44.9, 50_000, S),
        (34.9, 50_000, L),
    ],
)
def test_load_rules(mph, load, expected):
    assert load_level(mph, load) == expected


def test_wind_55_is_no_travel_for_any_load():
    assert assess(Weather(55, 0, 0), load_lb=1).level == N


def test_heavy_load_raises_high_wind_to_severe():
    result = assess(Weather(40, 0, 0), load_lb=42_000)
    assert result.level == S
    assert any("42,000 lb" in r for r in result.reasons)


def test_load_rule_never_lowers_level():
    # Heavy rain is Severe on its own; a light load must not change that.
    assert assess(Weather(10, 0.6, 0), load_lb=1_000).level == S
    # Severe wind with a light load stays Severe.
    assert assess(Weather(50, 0, 0), load_lb=10_000).level == S


def test_level_is_worst_factor():
    assert weather_level(Weather(30, 0.3, 2.5)) == S


def test_low_has_reason():
    result = assess(Weather(5, 0, 0), load_lb=20_000)
    assert result.level == L
    assert result.reasons
