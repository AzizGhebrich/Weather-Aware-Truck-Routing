"""Shared HTTP helper for the external API clients: timeout, retries, one error type."""

from __future__ import annotations

import logging
import time
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}
# A 429 that asks us to wait longer than this (e.g. a daily quota) is not
# retried: retrying can only fail again and makes the user wait for nothing.
MAX_RETRY_WAIT_SECONDS = 5


class ExternalServiceError(Exception):
    """An external API failed or returned something unusable."""

    def __init__(
        self,
        service: str,
        message: str,
        rate_limited: bool = False,
        payload: Any = None,
        retry_after: float | None = None,
    ):
        super().__init__(f"{service}: {message}")
        self.service = service
        self.rate_limited = rate_limited
        self.payload = payload  # JSON body of an error response, when there was one
        self.retry_after = retry_after  # seconds, from the Retry-After header

    @property
    def reason(self) -> str:
        """The service's own explanation, e.g. Open-Meteo's "Daily API request limit exceeded"."""
        if isinstance(self.payload, dict):
            return str(self.payload.get("reason") or self.payload.get("message") or "")
        return ""


_session = requests.Session()
_session.headers["User-Agent"] = settings.HTTP_USER_AGENT


def get_json(
    service: str, url: str, params: dict[str, Any] | list[tuple[str, Any]] | None = None, retries: int = 2
) -> Any:
    timeout = settings.HTTP_TIMEOUT_SECONDS
    for attempt in range(retries + 1):
        try:
            response = _session.get(url, params=params, timeout=timeout)
            if response.status_code in RETRY_STATUS and attempt < retries and _worth_retrying(response):
                logger.warning("%s returned %s, retrying", service, response.status_code)
                time.sleep(0.5 * 2**attempt)
                continue
            response.raise_for_status()
            return response.json()
        except (requests.Timeout, requests.ConnectionError) as exc:
            if attempt < retries:
                logger.warning("%s unreachable (%s), retrying", service, exc)
                time.sleep(0.5 * 2**attempt)
                continue
            raise ExternalServiceError(service, "service unreachable") from exc
        except requests.HTTPError as exc:
            rate_limited = exc.response is not None and exc.response.status_code == 429
            raise ExternalServiceError(
                service,
                str(exc),
                rate_limited=rate_limited,
                payload=_error_body(exc.response),
                retry_after=_retry_after(exc.response),
            ) from exc
        except ValueError as exc:
            raise ExternalServiceError(service, f"invalid JSON: {exc}") from exc
    raise ExternalServiceError(service, "retries exhausted")


def _error_body(response: requests.Response | None) -> Any:
    try:
        return response.json() if response is not None else None
    except ValueError:
        return None


def _retry_after(response: requests.Response | None) -> float | None:
    try:
        value = float(response.headers.get("Retry-After", "")) if response is not None else None
    except ValueError:  # missing, or an HTTP date: not worth parsing here
        return None
    return value if value is not None and value >= 0 else None


def _worth_retrying(response: requests.Response) -> bool:
    wait = _retry_after(response)
    return wait is None or wait <= MAX_RETRY_WAIT_SECONDS
