"""Test the Keba sensor platform.

Uses the L2 fixture, so the states asserted here are produced by the library's
real report parsing, from committed fixture payloads.
"""

import json
from unittest.mock import patch

import pytest
from syrupy.assertion import SnapshotAssertion

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import COMPONENT, load_variant
from .helpers import snapshot_entities


@pytest.fixture
def sensor_only():
    """Load only the sensor platform, so the snapshot covers exactly one domain."""
    with patch(f"{COMPONENT}.PLATFORMS", [Platform.SENSOR]):
        yield


@pytest.mark.usefixtures("sensor_only")
async def test_sensors(
    hass: HomeAssistant,
    keba_station,
    setup_integration,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Snapshot every sensor entity, its registry entry and its state."""
    await keba_station()
    entry = await setup_integration()

    await snapshot_entities(hass, entity_registry, snapshot, entry.entry_id)


@pytest.mark.usefixtures("sensor_only")
async def test_state_updates_via_push_callback(
    hass: HomeAssistant, keba_station, setup_integration
) -> None:
    """A new report pushes new states out through the library callback.

    There is no coordinator: entities subscribe with `add_callback()`. This is
    the mechanism a future coordinator rewrite has to preserve.
    """
    station = await keba_station()
    await setup_integration()

    assert hass.states.get("sensor.keba_p30_charging_power").state == "11.02"

    corpus = load_variant("p30_x_series")
    idle = dict(corpus["report_3"], P=0)
    await station.datagram_received(json.dumps(idle))
    await hass.async_block_till_done()

    assert hass.states.get("sensor.keba_p30_charging_power").state == "0.0"


@pytest.mark.usefixtures("sensor_only")
async def test_sensors_without_meter(
    hass: HomeAssistant, keba_station, setup_integration
) -> None:
    """A meterless station still gets every sensor entity, with no data.

    Pinned as-is: `sensor.py` builds the full `SENSOR_TYPES` list regardless of
    what the device reports, so meterless stations get permanently unknown
    power/energy sensors instead of no sensors. See App. B of the ADR.
    """
    await keba_station(variant="p20_e_series", feed=("report_2",))
    await setup_integration()

    assert hass.states.get("sensor.keba_p20_charging_power").state == "unknown"
