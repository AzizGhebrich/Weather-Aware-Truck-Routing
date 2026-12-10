from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from django.core.cache import cache

from routing.services.weather import hourly_forecasts

START = datetime(2026, 12, 10, 8, 30, tzinfo=UTC)
END = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)


def fake_response(service, url, params):
    count = len(params["latitude"].split(","))
    hourly = {
        "time": ["2026-12-10T08:00", "2026-12-10T09:00"],
        "wind_speed_10m": [10, 20],
        "rain": [0, None],
        "snowfall": [2.54, 0],
    }
    return [{"hourly": hourly, "hourly_units": {"snowfall": "cm"}} for _ in range(count)]


@patch("routing.services.weather.get_json", side_effect=fake_response)
def test_duplicate_points_are_fetched_once(mock_get):
    cache.clear()
    # The first two points snap to the same grid cell; the third is far away.
    points = [(40.0, -90.0), (40.001, -90.001), (41.0, -91.0)]
    forecasts = hourly_forecasts(points, START, END)

    assert len(forecasts) == 3
    assert forecasts[0] is forecasts[1]
    assert len(mock_get.call_args.kwargs["params"]["latitude"].split(",")) == 2


@patch("routing.services.weather.get_json", side_effect=fake_response)
def test_units_and_missing_values(_mock_get):
    cache.clear()
    forecast = hourly_forecasts([(35.0, -100.0)], START, END)[0]
    hour, weather = forecast.at(datetime(2026, 12, 10, 8, 40, tzinfo=UTC))
    assert hour.hour == 9  # closest hour to 08:40
    assert weather.rain_in_hr == 0.0  # null treated as 0
    assert forecast.snow_in_hr[0] == pytest.approx(1.0)  # 2.54 cm converted to inches


@patch("routing.services.weather.get_json", side_effect=fake_response)
def test_points_already_fetched_are_served_from_cache(mock_get):
    """Re-planning with another checkpoint spacing only fetches new points."""
    cache.clear()
    every_10 = [(40.0, -90.0 + i * 0.2) for i in range(10)]
    hourly_forecasts(every_10, START, END)
    assert mock_get.call_count == 1

    every_50 = every_10[::5]  # a subset: nothing new to fetch
    assert len(hourly_forecasts(every_50, START, END)) == 2
    assert mock_get.call_count == 1

    with_new_point = every_50 + [(45.0, -100.0)]
    hourly_forecasts(with_new_point, START, END)
    assert mock_get.call_count == 2
    assert len(mock_get.call_args.kwargs["params"]["latitude"].split(",")) == 1  # only the new one
