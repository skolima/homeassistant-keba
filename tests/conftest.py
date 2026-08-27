"""Fixtures for Keba integration tests.

There are two layers, used for different things:

* `mock_keba_connection` replaces the whole `KebaKeContact` connection with an
  autospec double. Config-flow and entry-lifecycle tests use it, because there
  the library's behaviour is irrelevant and only this integration's branching
  matters.
* `keba_station` builds *real* `ChargingStationInfo` and `ChargingStation`
  objects out of the committed report fixtures and drives them through the
  library's real parsing via `datagram_received()`. Platform tests use it, so
  that entity states are derived the way they are on real hardware. No sockets
  are involved: the only stubbed thing is the outbound `send()`.
"""

from __future__ import annotations

from collections.abc import Callable, Coroutine, Generator
import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, create_autospec, patch

from keba_kecontact.charging_station import ChargingStation
from keba_kecontact.charging_station_info import ChargingStationInfo
from keba_kecontact.connection import KebaKeContact
import pytest
from syrupy.assertion import SnapshotAssertion

from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.syrupy import (
    HomeAssistantSnapshotExtension,
)

from custom_components.keba.const import DOMAIN

from .const import COMPONENT, P30_ID, P30_IP, P30_TITLE, load_variant


@pytest.fixture
def snapshot(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    """Install Home Assistant's syrupy extension.

    pytest-homeassistant-custom-component provides this fixture too, but
    syrupy's own plugin registers a `snapshot` fixture after it and wins.
    Without this override, snapshots serialise raw `RegistryEntry` reprs -
    including `created_at`, `modified_at` and random registry ids - so they
    generate cleanly and then fail on the very next run. A conftest fixture
    takes precedence over both plugins.
    """
    return snapshot.use_extension(HomeAssistantSnapshotExtension)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: None,
) -> Generator[None]:
    """Enable loading `custom_components` in every test."""
    yield


@pytest.fixture(autouse=True)
def reset_keba_singleton() -> Generator[None]:
    """Reset the library's process-wide singleton between tests.

    `KebaKeContact` is built with `metaclass=SingletonMeta`, which caches the
    instance in class state. Without this, a station configured in one test is
    still present in `_charging_stations` in the next one.
    """
    KebaKeContact._instance = None  # noqa: SLF001
    yield
    KebaKeContact._instance = None  # noqa: SLF001


@pytest.fixture(autouse=True)
def no_real_connection() -> Generator[None]:
    """Fail loudly if a test path reaches the real connection factory.

    `create_keba_connection()` calls `init_socket()`, which binds a UDP socket
    on 0.0.0.0:7090. Tests must never get there; if a future code path stops
    going through `get_keba_connection()`, this turns a hang into an error.
    """

    def _boom(*args: Any, **kwargs: Any) -> None:
        raise AssertionError(
            "create_keba_connection() was reached in a test - it binds a real "
            "UDP socket on 0.0.0.0:7090. Patch the connection instead."
        )

    # Guard the library's own symbol; `mock_keba_connection` patches the
    # component's imported reference to it, so the two do not collide.
    with patch("keba_kecontact.create_keba_connection", side_effect=_boom):
        yield


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return the default mocked config entry."""
    return MockConfigEntry(
        title=P30_TITLE,
        domain=DOMAIN,
        data={CONF_HOST: P30_IP},
        unique_id=P30_ID,
        entry_id="test_entry_id",
    )


@pytest.fixture
def mock_keba_connection() -> Generator[AsyncMock]:
    """L1: replace the KebaKeContact connection with an autospec double.

    Patched one level lower than the obvious `get_keba_connection`, at the
    library factory it calls. That keeps the integration's own connection
    bookkeeping (`hass.data[DOMAIN]` setup, single-connection reuse) under
    test - which matters, because that is exactly the code the `runtime-data`
    Bronze rule will change.
    """
    connection = create_autospec(KebaKeContact, instance=True)

    device_info = MagicMock(spec=ChargingStationInfo)
    device_info.model = P30_TITLE
    device_info.device_id = P30_ID
    device_info.manufacturer = "KEBA"
    device_info.sw_version = "P30 v 3.10.57"
    device_info.webconfigurl = f"http://{P30_IP}"
    device_info.available_services.return_value = []
    connection.get_device_info.return_value = device_info

    # Entry setup follows straight after a flow creates an entry, so the
    # connection needs a station to hand back even in pure flow tests.
    station = MagicMock(spec=ChargingStation)
    station.device_info = device_info
    connection.setup_charging_station.return_value = station
    connection.get_charging_station.return_value = station
    connection.get_charging_stations.return_value = [station]

    with patch(
        f"{COMPONENT}.create_keba_connection", AsyncMock(return_value=connection)
    ):
        yield connection


@pytest.fixture
def keba_station(
    hass: HomeAssistant, mock_keba_connection: AsyncMock
) -> Callable[..., Coroutine[Any, Any, ChargingStation]]:
    """L2: build a real ChargingStation for a variant, wired into the L1 double.

    `periodic_request=False` is not optional: `ChargingStation.__init__`
    otherwise schedules a self-rescheduling polling task on the event loop,
    which trips Home Assistant's lingering-task assertions at teardown.
    """
    stations: dict[str, ChargingStation] = {}

    async def _make(
        variant: str = "p30_x_series",
        host: str = P30_IP,
        feed: tuple[str, ...] = ("report_2", "report_3"),
    ) -> ChargingStation:
        corpus = load_variant(variant)
        info = ChargingStationInfo(host, corpus["report_1"])
        station = ChargingStation(
            mock_keba_connection, info, hass.loop, periodic_request=False
        )
        for report in feed:
            if report in corpus:
                await station.datagram_received(json.dumps(corpus[report]))

        stations[host] = station
        mock_keba_connection.setup_charging_station.return_value = station
        mock_keba_connection.get_charging_station.side_effect = stations.get
        mock_keba_connection.get_charging_stations.return_value = list(
            stations.values()
        )
        mock_keba_connection.get_device_info.return_value = info
        return station

    return _make


@pytest.fixture
async def setup_integration(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> Callable[[], Coroutine[Any, Any, MockConfigEntry]]:
    """Add the config entry to hass and set it up."""

    async def _setup() -> MockConfigEntry:
        mock_config_entry.add_to_hass(hass)
        await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()
        return mock_config_entry

    return _setup
