"""Settings for the test run: debug defaults, no real secret needed."""

import os

os.environ.setdefault("DJANGO_DEBUG", "true")

from .settings import *  # noqa: E402,F403
