import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def clear_cache():
    """Each test starts with an empty cache, so cached API answers never leak between tests."""
    cache.clear()
    yield
    cache.clear()


def pytest_configure(config):
    config.addinivalue_line("markers", "osrm_replies(direct, detours=None): replies from the fake OSRM server")
