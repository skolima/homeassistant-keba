"""Test setup, teardown and services for the Keba integration.

These tests describe the integration as it behaves today, including in two
places where the behaviour looks wrong. Those tests say so in their name and
in a comment rather than asserting what we wish the code did, so that this
pull request stays behaviour-neutral and the fixes can be reviewed separately.
"""

from unittest.mock import AsyncMock

from keba_kecontact.connection import SetupError
import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.keba.const import CHARGING_STATIONS, DOMAIN

from .const import P30_ID, P30_IP, VARIANTS

# Every available service is registered except DISPLAY, which the notify
# platform owns.
EXPECTED_SERVICES = {
    "p30_x_series": {
        "set_failsafe",
        "set_current",
        "set_charging_power",
        "set_output",
        "x2",
        "x2src",
        "set_energy",
        "start",
        "stop",
    },
    "p30_de": {
        "set_failsafe",
        "set_current",
        "set_charging_power",
        "set_output",
        "x2",
        "x2src",
        "start",
        "stop",
    },
    "p20_e_series": {
        "set_failsafe",
        "set_current",
        "set_charging_power",
        "set_output",
        "x2",
        "x2src",
    },
    "bmw_connect": {
        "set_failsafe",
        "set_current",
        "set_charging_power",
        "set_energy",
        "start",
        "stop",
    },
    "unknown_vendor": {"set_failsafe", "set_current", "set_charging_power"},
}


async def test_setup_and_unload(
    hass: HomeAssistant,
    keba_station,
    setup_integration,
    device_registry: dr.DeviceRegistry,
) -> None:
    """A reachable station sets up, registers a device, and unloads again."""
    await keba_station()
    entry = await setup_integration()

    assert entry.state is ConfigEntryState.LOADED
    device = device_registry.async_get_device(identifiers={(DOMAIN, P30_ID)})
    assert device is not None
    assert device.manufacturer == "KEBA"
    assert device.model == "P30"
    assert device.configuration_url == f"http://{P30_IP}"

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.usefixtures("mock_keba_connection")
async def test_setup_not_ready(
    hass: HomeAssistant, mock_keba_connection: AsyncMock, setup_integration
) -> None:
    """An unreachable station raises ConfigEntryNotReady (Bronze rule)."""
    mock_keba_connection.setup_charging_station.side_effect = SetupError("nope")

    entry = await setup_integration()

    assert entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.parametrize("variant", VARIANTS)
async def test_registered_services_per_variant(
    hass: HomeAssistant, keba_station, setup_integration, variant: str
) -> None:
    """The registered service set depends on the device.

    `ChargingStationInfo` derives a station's capabilities from the "Product"
    string in report 1, and `async_setup_entry` registers exactly the services
    that result. A single fixture device would leave most of that untested.
    """
    await keba_station(variant=variant)
    await setup_integration()

    registered = set(hass.services.async_services_for_domain(DOMAIN))
    assert registered == EXPECTED_SERVICES[variant]


async def test_service_call_reaches_the_station(
    hass: HomeAssistant,
    keba_station,
    setup_integration,
    device_registry: dr.DeviceRegistry,
) -> None:
    """A device-targeted service call is dispatched to the right station."""
    station = await keba_station()
    await setup_integration()

    device = device_registry.async_get_device(identifiers={(DOMAIN, P30_ID)})
    station.set_current = AsyncMock()

    await hass.services.async_call(
        DOMAIN,
        "set_current",
        {"device_id": device.id, "current": 10},
        blocking=True,
    )

    station.set_current.assert_awaited_once_with(current=10)


async def test_service_call_with_unknown_device_is_silent(
    hass: HomeAssistant, keba_station, setup_integration
) -> None:
    """An unknown device id logs and returns instead of raising.

    Asserted as-is. Raising ServiceValidationError instead would surface the
    failure in the UI rather than only in the log, but that is a behaviour
    change and belongs in its own pull request.
    """
    await keba_station()
    await setup_integration()

    await hass.services.async_call(
        DOMAIN,
        "set_current",
        {"device_id": "does-not-exist", "current": 10},
        blocking=True,
    )


async def test_rfid_from_options_is_injected(
    hass: HomeAssistant,
    keba_station,
    setup_integration,
    device_registry: dr.DeviceRegistry,
) -> None:
    """`start` picks up the RFID tag configured in the options flow."""
    station = await keba_station()
    entry = await setup_integration()
    hass.config_entries.async_update_entry(
        entry, options={"rfid": "deadbeef", "rfid_class": "01010400"}
    )
    await hass.async_block_till_done()

    device = device_registry.async_get_device(identifiers={(DOMAIN, P30_ID)})
    station.start = AsyncMock()

    await hass.services.async_call(
        DOMAIN, "start", {"device_id": device.id}, blocking=True
    )

    station.start.assert_awaited_once_with(rfid="deadbeef", rfid_class="01010400")


async def test_services_are_removed_even_when_unload_fails(
    hass: HomeAssistant, keba_station, setup_integration, monkeypatch
) -> None:
    """Known defect: services are torn down before `unload_ok` is checked.

    `async_unload_entry` removes every service when this is the last station,
    *before* testing whether the platforms actually unloaded. A failed unload
    therefore leaves an entry that is still loaded but has no services left.

    Asserted as-is rather than fixed here; the fix is a separate change.
    """
    await keba_station()
    entry = await setup_integration()
    assert hass.services.has_service(DOMAIN, "set_current")

    async def _fail_unload(*args, **kwargs) -> bool:
        return False

    monkeypatch.setattr(hass.config_entries, "async_unload_platforms", _fail_unload)

    assert not await hass.config_entries.async_unload(entry.entry_id)

    # The defect: the entry is still loaded, but its services are gone.
    assert not hass.services.has_service(DOMAIN, "set_current")


async def test_unload_tries_to_remove_a_service_it_never_registered(
    hass: HomeAssistant,
    keba_station,
    setup_integration,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Known defect: setup skips DISPLAY, unload does not.

    `async_setup_entry` registers every available service *except* DISPLAY,
    but `async_unload_entry` iterates the same list without that exclusion, so
    every unload of a display-capable station logs
    "Unable to remove unknown service keba/display".

    Asserted as-is rather than fixed here; the fix is a separate change.
    """
    await keba_station(variant="p30_x_series")
    entry = await setup_integration()
    assert not hass.services.has_service(DOMAIN, "display")

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert "Unable to remove unknown service keba/display" in caplog.text


async def test_connection_is_shared_between_entries(
    hass: HomeAssistant, keba_station, setup_integration
) -> None:
    """One connection object is reused across config entries."""
    await keba_station()
    await setup_integration()

    assert DOMAIN in hass.data
    assert len(hass.data[DOMAIN][CHARGING_STATIONS]) == 1
