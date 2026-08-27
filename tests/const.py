"""Constants for the Keba integration tests.

Every reference to the component's import path lives here, and nowhere else,
so that moving these tests into `home-assistant/core` later is a one-line
change rather than a search-and-replace.
"""

from __future__ import annotations

COMPONENT = "custom_components.keba"

P30_IP = "192.168.1.11"
P30_TITLE = "P30"
P30_ID = "12345678"

SECOND_IP = "192.168.1.12"
