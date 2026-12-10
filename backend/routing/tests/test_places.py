"""Unit tests for place suggestions from Photon (services/places.py) and GET /api/places/suggest."""

from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from routing.services.http import ExternalServiceError
from routing.services.places import MAX_SUGGESTIONS, Suggestion, suggest_places

GET_JSON = "routing.services.places.get_json"


def feature(name, kind="city", state=None, county=None, country="United States", code="US", lon=-83.0, lat=39.96):
    props = {"name": name, "type": kind, "countrycode": code, "country": country}
    if state:
        props["state"] = state
    if county:
        props["county"] = county
    return {"type": "Feature", "properties": props, "geometry": {"type": "Point", "coordinates": [lon, lat]}}


def photon(*features):
    return {"type": "FeatureCollection", "features": list(features)}


# Trimmed real answer for "colombus" (typo): Photon still finds Columbus.
COLOMBUS = photon(
    feature("Columbus", state="Ohio", county="Franklin County", lon=-83.0007, lat=39.9623),
    feature("Columbus", state="Georgia", county="Muscogee", lon=-84.99, lat=32.46),
    feature("Colombes", state="Île-de-France", country="France", code="FR", lon=2.25, lat=48.92),
    feature("Columbus", kind="county", state="North Carolina", lon=-78.65, lat=34.26),
)


# --- Request sent to Photon -------------------------------------------------------------


@patch(GET_JSON, return_value=photon())
def test_asks_photon_for_cities_counties_and_states_around_north_america(mock_get, settings):
    settings.PHOTON_URL = "https://photon.example/api/"
    suggest_places("  Colum ")
    url, params = mock_get.call_args.args[1], dict(mock_get.call_args.kwargs["params"])
    layers = [v for k, v in mock_get.call_args.kwargs["params"] if k == "layer"]
    assert url == "https://photon.example/api/"
    assert params["q"] == "colum"  # trimmed and lower-cased
    assert params["lang"] == "en"
    assert params["bbox"] == "-170,14,-50,72"
    assert layers == ["city", "county", "state"]


@pytest.mark.parametrize("query", ["", " ", "c", "  c  "])
@patch(GET_JSON)
def test_too_short_queries_do_not_call_photon(mock_get, query):
    assert suggest_places(query) == []
    mock_get.assert_not_called()


# --- Parsing ---------------------------------------------------------------------------------


@patch(GET_JSON, return_value=COLOMBUS)
def test_typo_still_suggests_the_right_city_with_exact_coordinates(mock_get):
    first = suggest_places("colombus")[0]
    assert first == Suggestion(
        label="Columbus, Ohio",
        detail="City · Franklin County · United States",
        kind="city",
        lat=39.9623,
        lon=-83.0007,
    )


@patch(GET_JSON, return_value=COLOMBUS)
def test_places_outside_the_allowed_countries_are_dropped(mock_get, settings):
    settings.GEOCODE_COUNTRY_CODES = "us,ca"
    labels = [s.label for s in suggest_places("colombus")]
    assert "Colombes, Île-de-France" not in labels
    assert labels == ["Columbus, Ohio", "Columbus, Georgia", "Columbus County, North Carolina"]


@patch(GET_JSON)
def test_country_filter_follows_the_setting(mock_get, settings):
    settings.GEOCODE_COUNTRY_CODES = "ca"
    mock_get.return_value = photon(
        feature("Toronto", state="Ontario", country="Canada", code="CA"),
        feature("Toronto", state="Ohio"),
    )
    assert [s.label for s in suggest_places("toronto")] == ["Toronto, Ontario"]


@patch(GET_JSON)
def test_counties_and_states_get_clear_labels(mock_get):
    mock_get.return_value = photon(
        feature("Montrose", kind="county", state="Colorado"),
        feature("Montrose", state="Colorado"),
        feature("Montreal (administrative region)", kind="county", state="Quebec", code="CA"),
        feature("Cook County", kind="county", state="Illinois"),
        feature("New York", kind="state"),
    )
    assert [s.label for s in suggest_places("mont")] == [
        "Montrose County, Colorado",  # not confused with the city below
        "Montrose, Colorado",
        "Montreal (administrative region), Quebec",
        "Cook County, Illinois",  # no "County County"
        "New York",
    ]


@patch(GET_JSON)
def test_duplicates_are_removed_and_at_most_six_kept(mock_get):
    mock_get.return_value = photon(
        feature("Springfield", state="Illinois"),
        feature("Springfield", state="Illinois"),  # same label and kind: dropped
        *(feature(f"Springfield {i}", state="Ohio") for i in range(10)),
    )
    results = suggest_places("springf")
    assert len(results) == MAX_SUGGESTIONS
    assert len({s.label for s in results}) == MAX_SUGGESTIONS


@patch(GET_JSON)
def test_incomplete_features_are_skipped(mock_get):
    mock_get.return_value = photon(
        {"properties": {"type": "city", "countrycode": "US"}, "geometry": {"coordinates": [-83.0, 39.9]}},  # no name
        {"properties": {"name": "Nowhere", "countrycode": "US"}, "geometry": {}},  # no point
        feature("Dayton", state="Ohio"),
    )
    assert [s.label for s in suggest_places("dayton")] == ["Dayton, Ohio"]


# --- Caching ------------------------------------------------------------------------------


@patch(GET_JSON, return_value=COLOMBUS)
def test_same_query_typed_again_is_served_from_cache(mock_get):
    suggest_places("Colombus")
    suggest_places("colombus ")
    assert mock_get.call_count == 1


@patch(GET_JSON, return_value=photon())
def test_empty_answers_are_cached_too(mock_get):
    suggest_places("zzzz")
    suggest_places("zzzz")
    assert mock_get.call_count == 1


# --- Endpoint ---------------------------------------------------------------------------------


@pytest.fixture
def client():
    return APIClient()


@patch(GET_JSON, return_value=COLOMBUS)
def test_endpoint_returns_suggestions(mock_get, client):
    response = client.get("/api/places/suggest", {"q": "colombus"})
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["results"][0] == {
        "label": "Columbus, Ohio",
        "detail": "City · Franklin County · United States",
        "kind": "city",
        "lat": 39.9623,
        "lon": -83.0007,
    }


@patch(GET_JSON, side_effect=ExternalServiceError("place search", "down"))
def test_endpoint_degrades_quietly_when_photon_is_down(mock_get, client):
    response = client.get("/api/places/suggest", {"q": "colum"})
    assert response.status_code == 200
    assert response.json() == {"results": [], "available": False}


@patch(GET_JSON)
def test_endpoint_without_query_returns_nothing(mock_get, client):
    response = client.get("/api/places/suggest")
    assert response.json() == {"results": [], "available": True}
    mock_get.assert_not_called()


@patch(GET_JSON, return_value=photon())
def test_endpoint_caps_very_long_queries(mock_get, client):
    client.get("/api/places/suggest", {"q": "a" * 500})
    assert len(dict(mock_get.call_args.kwargs["params"])["q"]) == 100
