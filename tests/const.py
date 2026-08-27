"""Constants and test-data loading for the Keba integration tests.

Every reference to the component's import path lives here, and nowhere else.
When these tests are transplanted into `home-assistant/core` as
`tests/components/keba/`, only `COMPONENT` below has to change from
`custom_components.keba` to `homeassistant.components.keba`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

COMPONENT = "custom_components.keba"

FIXTURE_DIR = Path(__file__).parent / "fixtures"

P30_IP = "192.168.1.11"
P30_TITLE = "P30"
P30_ID = "12345678"

SECOND_IP = "192.168.1.12"


def load_variant(name: str) -> dict[str, Any]:
    """Load the report corpus for one device variant."""
    return json.loads((FIXTURE_DIR / f"{name}.json").read_text(encoding="utf-8"))


# Device variants, keyed by the capability-gating behaviour they exercise in
# `ChargingStationInfo.__init__` (which derives features from report 1's
# "Product" string). The names describe what each one is *for*, not just what
# hardware it is.
VARIANTS = (
    "p30_x_series",  # KC P30, meter + display + authorisation + data logger
    "p30_de",        # KC P30-DE special case: no meter, no display
    "p20_e_series",  # KC P20 e-series: no meter, no data logger, no auth
    "bmw_connect",   # BMW branding: meter + auth, but no output/x2/x2src
    "unknown_vendor",  # unparseable vendor: minimum service set + warning
)
