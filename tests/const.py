"""Constants for the Keba integration tests.

Every reference to the component's import path lives here, and nowhere else,
so that moving these tests into `home-assistant/core` later is a one-line
change rather than a search-and-replace.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

COMPONENT = "custom_components.keba"

P30_IP = "192.168.1.11"
P30_TITLE = "P30"
P30_ID = "12345678"

SECOND_IP = "192.168.1.12"

FIXTURE_DIR = Path(__file__).parent / "fixtures"


def load_variant(name: str) -> dict[str, Any]:
    """Load the report corpus for one device variant."""
    return json.loads((FIXTURE_DIR / f"{name}.json").read_text(encoding="utf-8"))


# Device variants, named for the capability gating they exercise. The library
# derives a station's features - and therefore the set of services this
# integration registers - from the "Product" string in report 1, so one golden
# device would leave most of that logic untested.
VARIANTS = (
    "p30_x_series",  # KC P30: meter + display + authorisation + data logger
    "p30_de",  # KC P30-DE special case: no meter, no display
    "p20_e_series",  # KC P20 e-series: no meter, no data logger, no auth
    "bmw_connect",  # BMW branding: meter + auth, but no output/x2/x2src
    "unknown_vendor",  # unparsable vendor string: minimum service set
)
