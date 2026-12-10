"""Unit tests for turning the origin and destination text into coordinates (services/geocoding.py)."""

from unittest.mock import patch

import pytest

from routing.services.geocoding import LocationNotFound, Place, geocode
from routing.services.http import ExternalServiceError

CHICAGO_RESULT = [
    {
        "display_name": "Chicago, Cook County, Illinois, United States",
        "lat": "41.8755616",
        "lon": "-87.6244212",
        "place_rank": 16,
    }
]


@patch("routing.services.geocoding.get_json", return_value=CHICAGO_RESULT)
def test_returns_name_and_coordinates_as_numbers(mock_get):
    place = geocode("Chicago, IL")
    assert place == Place("Chicago, Cook County, Illinois, United States", 41.8755616, -87.6244212)


@patch("routing.services.geocoding.get_json", return_value=CHICAGO_RESULT)
def test_asks_for_one_result_limited_to_north_america(mock_get, settings):
    settings.GEOCODE_COUNTRY_CODES = "us,ca"
    geocode("Chicago, IL")
    params = mock_get.call_args.kwargs["params"]
    assert params["q"] == "Chicago, IL"
    assert params["limit"] == 5  # a few candidates, to skip streets and shops
    assert params["countrycodes"] == "us,ca"


@patch("routing.services.geocoding.get_json", return_value=[])
def test_unknown_place_raises_location_not_found(mock_get):
    with pytest.raises(LocationNotFound) as info:
        geocode("Atlantis")
    assert info.value.query == "Atlantis"


@patch("routing.services.geocoding.get_json", return_value=CHICAGO_RESULT)
def test_same_place_typed_differently_uses_the_cache(mock_get):
    geocode("Chicago, IL")
    geocode("  chicago,  IL ")
    assert mock_get.call_count == 1


@patch("routing.services.geocoding.get_json", return_value=CHICAGO_RESULT)
def test_origin_and_destination_are_cached_separately(mock_get):
    mock_get.side_effect = [
        CHICAGO_RESULT,
        [{"display_name": "Denver", "lat": "39.74", "lon": "-104.99", "place_rank": 16}],
    ]
    origin, destination = geocode("Chicago, IL"), geocode("Denver, CO")
    assert (origin.lat, destination.lat) == (41.8755616, 39.74)
    assert mock_get.call_count == 2


@patch("routing.services.geocoding.get_json", return_value=[])
def test_a_not_found_answer_is_not_cached(mock_get):
    for _ in range(2):
        with pytest.raises(LocationNotFound):
            geocode("Springfeild")
    assert mock_get.call_count == 2


@patch("routing.services.geocoding.get_json", side_effect=ExternalServiceError("geocoding", "down"))
def test_service_failure_is_passed_on(mock_get):
    with pytest.raises(ExternalServiceError):
        geocode("Chicago, IL")


# --- Ambiguous names (real Nominatim answers, trimmed) ------------------------------------


def result(name: str, rank: int, lat: float = 40.0, lon: float = -80.0) -> dict:
    return {"display_name": name, "lat": str(lat), "lon": str(lon), "place_rank": rank}


# "Colombus" (misspelt): no city has that name, so Nominatim returns streets and shops.
COLOMBUS_MISSPELT = [
    result("Rue du Colombus, Saint-Émile, Québec, Canada", 26, 46.87, -71.33),
    result("Colombus Road, Town of Freeman, Wisconsin, United States", 26),
    result("901 colombus cafe, Columbus Avenue, San Francisco, California, United States", 30),
    result("Knights of Colombus, Cedar Street, Jacksonville, Florida, United States", 30),
]
COLUMBUS = [
    result("Columbus, Franklin County, Ohio, United States", 16, 39.96, -83.0),
    result("Columbus, Muscogee County, Georgia, United States", 16, 32.46, -84.99),
]


@patch("routing.services.geocoding.get_json", return_value=COLOMBUS_MISSPELT)
def test_misspelt_city_never_resolves_to_a_street_in_quebec(mock_get):
    with pytest.raises(LocationNotFound) as info:
        geocode("Colombus")
    assert info.value.query == "Colombus"


@patch("routing.services.geocoding.get_json", return_value=COLUMBUS)
def test_city_name_resolves_to_the_best_known_city(mock_get):
    assert geocode("Columbus").name.startswith("Columbus, Franklin County, Ohio")


@patch("routing.services.geocoding.get_json")
def test_a_city_further_down_the_list_wins_over_a_street(mock_get):
    mock_get.return_value = [result("Columbus Street, Somewhere, United States", 26), *COLUMBUS]
    assert geocode("Columbus").name.startswith("Columbus, Franklin County, Ohio")


@pytest.mark.parametrize(
    ("query", "rank"),
    [("New York", 10), ("Ohio", 8), ("Franklin County", 12), ("Brooklyn", 18), ("Kansas City", 16)],
)
def test_states_counties_cities_and_boroughs_are_accepted(query, rank):
    with patch("routing.services.geocoding.get_json", return_value=[result(query, rank)]):
        assert geocode(query).name == query


@pytest.mark.parametrize(
    ("query", "found"),
    [
        ("350 5th Ave, New York", result("Empire State Building, 350, 5th Avenue, Manhattan, New York", 30)),
        ("Main Street, Springfield, IL", result("North Main Street, Springfield, Illinois", 26)),
        ("JFK Airport, New York", result("John F. Kennedy International Airport, Queens, New York", 30)),
        ("1600 Pennsylvania Ave", result("White House, 1600, Pennsylvania Avenue NW, Washington", 30)),
    ],
)
def test_detailed_queries_may_resolve_to_an_address_or_landmark(query, found):
    with patch("routing.services.geocoding.get_json", return_value=[found]):
        assert geocode(query).name == found["display_name"]
