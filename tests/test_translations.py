"""Translation and service-declaration completeness.

Home Assistant core gets these checks for free: its `tests/components/conftest.py`
validates every flow step, error, abort reason and issue key against
`strings.json` on every single test. `pytest-homeassistant-custom-component`
does not ship that conftest, so a custom component gets no such checking, and
missing strings only surface as an untranslated string in someone's UI.

`xfail(strict=True)` marks a gap that is real today. When the gap is fixed the
test starts passing, `strict=True` turns that into a CI failure, and the marker
gets removed - which is the point, not a nuisance.
"""

import json
import pathlib

import pytest
import yaml

from homeassistant.core import HomeAssistant
from homeassistant.helpers.translation import async_get_translations

from custom_components.keba.const import DOMAIN

COMPONENT_DIR = pathlib.Path(__file__).parents[1] / "custom_components" / "keba"


def _strings() -> dict:
    return json.loads((COMPONENT_DIR / "strings.json").read_text(encoding="utf-8"))


def _services_yaml() -> dict:
    return yaml.safe_load((COMPONENT_DIR / "services.yaml").read_text(encoding="utf-8"))


async def test_user_step_has_translations(hass: HomeAssistant) -> None:
    """The step every user sees is translated."""
    translations = await async_get_translations(hass, "en", "config", {DOMAIN})
    assert f"component.{DOMAIN}.config.step.user.data.host" in translations


@pytest.mark.xfail(
    strict=True,
    reason="The discovery selection step has no entry in strings.json, so its "
    "form renders untranslated. Home Assistant core's own test conftest "
    "would fail on this.",
)
@pytest.mark.usefixtures("mock_keba_connection")
async def test_select_step_has_translations(hass: HomeAssistant) -> None:
    """Every step the flow can show must be translated."""
    assert "select" in _strings()["config"]["step"]


def test_every_error_and_abort_key_is_translated() -> None:
    """Error and abort reasons the flow can produce are all declared."""
    config = _strings()["config"]
    assert {"cannot_connect", "unknown", "no_device_found"} <= set(config["error"])
    assert "already_configured" in config["abort"]


def test_issue_keys_are_translated() -> None:
    """The YAML deprecation repair issue has a description."""
    assert "deprecated_yaml" in _strings()["issues"]


def test_services_yaml_matches_strings_json() -> None:
    """Every described service is declared, and vice versa."""
    assert set(_services_yaml()) == set(_strings()["services"])


async def test_registered_services_are_declared(
    hass: HomeAssistant, keba_station, setup_integration
) -> None:
    """Everything the running integration registers is declared in YAML.

    `display` is deliberately not registered as a service - the notify
    platform owns it - so the declared set is a superset for any one device.
    """
    await keba_station()
    await setup_integration()

    registered = set(hass.services.async_services_for_domain(DOMAIN))
    declared = set(_services_yaml())

    assert registered <= declared
    assert "display" not in declared
