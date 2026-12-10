"""Rate limits of the free weather API: retry only when it helps, and tell the user the truth.

Open-Meteo's free tier has per-minute, per-hour and per-day limits. Its 429
answer says which one in the body and how long to wait in Retry-After, e.g.
(real answer, Dec 2026):

    HTTP 429, Retry-After: 2095
    {"error": true, "reason": "Daily API request limit exceeded. Please try again tomorrow."}
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
import requests
from rest_framework.test import APIClient

from routing.services.directions import RouteOption
from routing.services.geocoding import Place
from routing.services.http import ExternalServiceError, get_json
from routing.views import rate_limit_message

DAILY = "Daily API request limit exceeded. Please try again tomorrow."
HOURLY = "Hourly API request limit exceeded. Please try again in the next hour."
MINUTELY = "Minutely API request limit exceeded. Please try again in one minute."


class FakeResponse:
    def __init__(self, status, body, headers=None):
        self.status_code = status
        self._body = body
        self.headers = headers or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error", response=self)


def too_many(reason, retry_after=None):
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else {}
    return FakeResponse(429, {"error": True, "reason": reason}, headers)


@pytest.fixture
def http():
    with (
        patch("routing.services.http._session.get") as get,
        patch("routing.services.http.time.sleep") as sleep,
    ):
        yield get, sleep


# --- Retries ---------------------------------------------------------------------------------


def test_daily_limit_is_not_retried(http):
    get, sleep = http
    get.return_value = too_many(DAILY, retry_after=2095)
    with pytest.raises(ExternalServiceError) as info:
        get_json("weather", "https://weather.example")
    assert get.call_count == 1  # retrying could only fail again
    sleep.assert_not_called()
    assert info.value.rate_limited
    assert info.value.retry_after == 2095
    assert info.value.reason == DAILY


def test_short_wait_is_retried(http):
    get, _ = http
    get.side_effect = [too_many(MINUTELY, retry_after=2), FakeResponse(200, {"ok": True})]
    assert get_json("weather", "https://weather.example") == {"ok": True}
    assert get.call_count == 2


def test_429_without_retry_after_is_retried(http):
    get, _ = http
    get.return_value = too_many(MINUTELY)
    with pytest.raises(ExternalServiceError) as info:
        get_json("weather", "https://weather.example")
    assert get.call_count == 3  # first try + 2 retries
    assert info.value.retry_after is None


@pytest.mark.parametrize("header", ["Wed, 21 Oct 2026 07:28:00 GMT", "soon", "-5"])
def test_unusable_retry_after_is_ignored(http, header):
    get, _ = http
    get.return_value = FakeResponse(429, {"reason": MINUTELY}, {"Retry-After": header})
    with pytest.raises(ExternalServiceError) as info:
        get_json("weather", "https://weather.example")
    assert info.value.retry_after is None


def test_reason_is_empty_when_the_body_is_not_json_like():
    assert ExternalServiceError("weather", "x", payload="oops").reason == ""
    assert ExternalServiceError("weather", "x").reason == ""
    assert ExternalServiceError("routing", "x", payload={"message": "busy"}).reason == "busy"


# --- Message shown to the user ---------------------------------------------------------------


def limited(reason, retry_after=None):
    return ExternalServiceError(
        "weather", "429", rate_limited=True, payload={"reason": reason}, retry_after=retry_after
    )


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            limited(DAILY, 2095),
            "The free weather service (Open-Meteo) has used up its daily request limit. "
            "Planning will work again in about 35 minutes.",
        ),
        (
            limited(DAILY, 5 * 3600 + 7 * 60),
            "The free weather service (Open-Meteo) has used up its daily request limit. "
            "Planning will work again in about 5 h 07 min.",
        ),
        (
            limited(DAILY),
            "The free weather service (Open-Meteo) has used up its daily request limit. "
            "Planning will work again tomorrow.",
        ),
        (
            limited(HOURLY, 1500),
            "The free weather service (Open-Meteo) has used up its hourly request limit. "
            "Planning will work again in about 25 minutes.",
        ),
        (
            limited(HOURLY),
            "The free weather service (Open-Meteo) has used up its hourly request limit. "
            "Planning will work again within the hour.",
        ),
        (
            limited(MINUTELY, 40),
            "The free weather service (Open-Meteo) rate limit was reached. " "Please wait 1 minute and retry.",
        ),
        (limited(""), "The free weather service (Open-Meteo) rate limit was reached. Please wait a minute and retry."),
    ],
)
def test_message_names_the_limit_and_the_wait(error, expected):
    assert rate_limit_message(error) == expected


def test_daily_limit_never_says_wait_a_minute():
    assert "minute and retry" not in rate_limit_message(limited(DAILY, 2095))


# --- End to end through the endpoint ------------------------------------------------------------


@patch("routing.services.http.time.sleep")
@patch("routing.services.http._session.get", return_value=too_many(DAILY, retry_after=2095))
@patch("routing.planner.route_options")
@patch(
    "routing.planner.geocode",
    side_effect=lambda q: Place(q, 41.88, -87.63) if "Chicago" in q else Place(q, 39.74, -104.99),
)
def test_plan_endpoint_reports_the_daily_limit(_geo, routes, get, _sleep):
    routes.return_value = ([RouteOption([(41.88, -87.63), (39.74, -104.99)], 1000, 15 * 3600)], [])
    departure = (datetime.now(UTC) + timedelta(hours=2)).replace(minute=0, second=0, microsecond=0)
    response = APIClient().post(
        "/api/routes/plan",
        {"origin": "Chicago, IL", "destination": "Denver, CO", "departure": departure.isoformat(), "load_lb": 35000},
        format="json",
    )
    assert response.status_code == 503
    assert response.json()["detail"] == (
        "The free weather service (Open-Meteo) has used up its daily request limit. "
        "Planning will work again in about 35 minutes."
    )
    assert get.call_count == 2  # route weather + heatmap weather, each tried once
