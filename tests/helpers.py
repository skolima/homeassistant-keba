"""Local test helpers.

`pytest_homeassistant_custom_component.common.snapshot_platform` - the helper
core integrations use for this - asserts that every entity is enabled. Keba
ships 29 of its ~42 sensors (and 5 binary sensors) as
`entity_registry_enabled_default=False`, so that helper cannot be used here
without first deciding to change the integration's defaults. `snapshot_entities`
below does the same job while recording the enabled/disabled state instead of
rejecting it, so the snapshot documents what a user actually gets out of the box.
"""

from __future__ import annotations

from syrupy.assertion import SnapshotAssertion

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er


async def snapshot_entities(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    config_entry_id: str,
) -> None:
    """Snapshot every entity of one platform, enabled or not."""
    entity_entries = er.async_entries_for_config_entry(entity_registry, config_entry_id)
    assert entity_entries
    assert len({entry.domain for entry in entity_entries}) == 1, (
        "Please limit the loaded platforms to 1 platform."
    )

    for entry in sorted(entity_entries, key=lambda e: e.entity_id):
        assert entry == snapshot(name=f"{entry.entity_id}-entry")
        state = hass.states.get(entry.entity_id)
        if entry.disabled_by is None:
            assert state, f"State not found for {entry.entity_id}"
        assert state == snapshot(name=f"{entry.entity_id}-state")
