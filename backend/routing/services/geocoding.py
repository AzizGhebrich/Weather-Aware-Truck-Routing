"""Geocoding with OpenStreetMap Nominatim (free, no key, 1 request/second policy)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from .http import get_json

CACHE_SECONDS = 24 * 3600
CANDIDATES = 5
# Nominatim place_rank: 4-12 country/state/county, 13-20 city/town/village,
# 21-25 suburb/locality. 26+ are streets, buildings and points of interest.
MAX_AREA_RANK = 25


class LocationNotFound(Exception):
    def __init__(self, query: str):
        super().__init__(f"Location not found: {query}")
        self.query = query


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float


def geocode(query: str) -> Place:
    """Coordinates for a place typed by the user.

    A single name ("Columbus") must match a city, town, county or state. When
    nothing like that exists, Nominatim falls back to anything containing the
    word: "Colombus" (misspelt) returns "Rue du Colombus" in Quebec, then a
    cafe. Such a match is not what the user meant, so it counts as not found.
    A more detailed query (with a comma or a number, e.g. "350 5th Ave, New
    York") may resolve to a street, building or landmark.
    """
    # Same key for "Chicago, IL" and " chicago,  il"; hashed so any cache backend accepts it.
    normalized = " ".join(query.lower().split())
    key = f"geocode:{hashlib.sha1(normalized.encode()).hexdigest()}"
    cached = cache.get(key)
    if cached:
        return cached

    results = get_json(
        "geocoding",
        settings.NOMINATIM_URL,
        params={
            "q": query,
            "format": "jsonv2",
            "limit": CANDIDATES,
            "countrycodes": settings.GEOCODE_COUNTRY_CODES,
        },
    )
    top = _best_match(query, results or [])
    if top is None:
        raise LocationNotFound(query)
    place = Place(name=top["display_name"], lat=float(top["lat"]), lon=float(top["lon"]))
    cache.set(key, place, CACHE_SECONDS)
    return place


def _best_match(query: str, results: list[dict]) -> dict | None:
    if _is_detailed(query):
        return results[0] if results else None
    return next((r for r in results if int(r.get("place_rank", 30)) <= MAX_AREA_RANK), None)


def _is_detailed(query: str) -> bool:
    return "," in query or any(ch.isdigit() for ch in query)
