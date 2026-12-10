"""Place suggestions while the user types, from Photon (komoot's OpenStreetMap search; free, no key).

Photon is built for search-as-you-type: it matches partial words ("colum")
and tolerates typos ("colombus" → Columbus, Ohio). Only cities, counties and
states are suggested, which is what a truck trip starts and ends at; a full
address can still be typed and is geocoded with Nominatim when planning.

The public server asks for fair use: the browser never calls it directly.
The frontend waits for a pause in typing, and answers are cached for a day.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass

from django.conf import settings
from django.core.cache import cache

from .http import get_json

CACHE_SECONDS = 24 * 3600
MIN_QUERY_LENGTH = 2
MAX_SUGGESTIONS = 6
FETCH_LIMIT = 12  # ask for more: some are dropped by the country filter
LAYERS = ("city", "county", "state")
# Photon has no country filter; a box around North America cuts most of the
# rest, and the country code filter below removes what is left (e.g. Mexico).
NORTH_AMERICA_BBOX = "-170,14,-50,72"


@dataclass(frozen=True)
class Suggestion:
    label: str  # "Columbus, Ohio"
    detail: str  # "City · Franklin County · United States"
    kind: str  # city, county or state
    lat: float
    lon: float

    def as_dict(self) -> dict:
        return asdict(self)


def suggest_places(query: str) -> list[Suggestion]:
    normalized = " ".join(query.lower().split())
    if len(normalized) < MIN_QUERY_LENGTH:
        return []
    key = f"places:{hashlib.sha1(normalized.encode()).hexdigest()}"
    cached = cache.get(key)
    if cached is not None:
        return cached

    data = get_json(
        "place search",
        settings.PHOTON_URL,
        params=[
            ("q", normalized),
            ("limit", FETCH_LIMIT),
            ("lang", "en"),
            ("bbox", NORTH_AMERICA_BBOX),
            *(("layer", layer) for layer in LAYERS),
        ],
    )
    allowed = {code.strip().upper() for code in settings.GEOCODE_COUNTRY_CODES.split(",") if code.strip()}
    suggestions: list[Suggestion] = []
    seen: set[tuple[str, str]] = set()
    for feature in data.get("features", []):
        suggestion = _parse(feature, allowed)
        if suggestion is None or (suggestion.label, suggestion.kind) in seen:
            continue
        seen.add((suggestion.label, suggestion.kind))
        suggestions.append(suggestion)
        if len(suggestions) == MAX_SUGGESTIONS:
            break
    cache.set(key, suggestions, CACHE_SECONDS)
    return suggestions


def _parse(feature: dict, allowed_countries: set[str]) -> Suggestion | None:
    props = feature.get("properties") or {}
    coords = (feature.get("geometry") or {}).get("coordinates") or []
    name = props.get("name")
    country_code = str(props.get("countrycode", "")).upper()
    if not name or len(coords) != 2 or (allowed_countries and country_code not in allowed_countries):
        return None
    kind = props.get("type") or "place"
    if kind == "county" and "county" not in name.lower() and "(" not in name:
        name = f"{name} County"  # "Montrose" the county, not the city of the same name
    state = props.get("state")
    label = f"{name}, {state}" if state and kind != "state" else name
    detail = " · ".join(part for part in (kind.capitalize(), props.get("county"), props.get("country")) if part)
    lon, lat = coords
    return Suggestion(label=label, detail=detail, kind=kind, lat=float(lat), lon=float(lon))
