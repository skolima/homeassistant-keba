"""Test the Keba config flow.

Seeded from Taraman17's work in dannerph/homeassistant-keba#47; extended here
to cover the paths the Bronze `config-flow-test-coverage` rule requires
(discovery, selection, import, duplicates, and recovery after every error).
"""

from unittest.mock import AsyncMock, patch

from keba_kecontact.connection import SetupError
import pytest

from homeassistant.config_entries import SOURCE_IMPORT, SOURCE_USER
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.keba.const import CONF_RFID, CONF_RFID_CLASS, DOMAIN

from .const import COMPONENT, P30_IP, P30_TITLE, SECOND_IP

ADAPTERS = [
    {
        "name": "eth0",
        "enabled": True,
        "auto": True,
        "default": True,
        "ipv4": [{"address": "192.168.1.5", "network_prefix": 24}],
        "ipv6": [],
    }
]


@pytest.fixture
def mock_adapters():
    """Patch the network helper that the discovery step walks."""
    with patch(
        f"{COMPONENT}.config_flow.network.async_get_adapters",
        return_value=ADAPTERS,
    ) as adapters:
        yield adapters


@pytest.mark.usefixtures("mock_keba_connection")
async def test_config_flow(hass: HomeAssistant) -> None:
    """Test the Keba config flow."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: P30_IP}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == P30_TITLE
    assert result["data"][CONF_HOST] == P30_IP


async def test_config_flow_errors(
    hass: HomeAssistant, mock_keba_connection: AsyncMock
) -> None:
    """Test error handling, and recovery afterwards.

    The mock raises the *library's* exception, not the integration's, so the
    `SetupError` -> `CannotConnect` translation inside `validate_input` is
    actually exercised.
    """
    mock_keba_connection.get_device_info.side_effect = SetupError("nope")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: P30_IP}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

    mock_keba_connection.get_device_info.side_effect = None

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: P30_IP}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_config_flow_unknown_error(
    hass: HomeAssistant, mock_keba_connection: AsyncMock
) -> None:
    """Test the catch-all error branch, and recovery afterwards."""
    mock_keba_connection.get_device_info.side_effect = RuntimeError("boom")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: P30_IP}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unknown"}

    mock_keba_connection.get_device_info.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: P30_IP}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_adapters")
async def test_discovery_single_device(
    hass: HomeAssistant, mock_keba_connection: AsyncMock
) -> None:
    """An empty host triggers discovery; exactly one hit is used directly."""
    mock_keba_connection.discover_devices.return_value = [P30_IP]

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HOST] == P30_IP
    mock_keba_connection.discover_devices.assert_awaited_with("192.168.1.255")


@pytest.mark.usefixtures("mock_adapters")
async def test_discovery_multiple_devices(
    hass: HomeAssistant, mock_keba_connection: AsyncMock
) -> None:
    """Several hits produce the selection step."""
    mock_keba_connection.discover_devices.return_value = [P30_IP, SECOND_IP]

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "select"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: SECOND_IP}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HOST] == SECOND_IP


@pytest.mark.usefixtures("mock_adapters")
async def test_discovery_no_devices(
    hass: HomeAssistant, mock_keba_connection: AsyncMock
) -> None:
    """No hits produce an error on the form."""
    mock_keba_connection.discover_devices.return_value = []

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "no_device_found"}


@pytest.mark.usefixtures("mock_keba_connection")
async def test_duplicate_aborts(hass: HomeAssistant, mock_config_entry) -> None:
    """A station that is already configured aborts on its unique id."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: P30_IP}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.usefixtures("mock_keba_connection")
async def test_import_flow(hass: HomeAssistant) -> None:
    """YAML import creates an entry (the ADR-0021 path)."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_IMPORT},
        data={CONF_HOST: P30_IP, CONF_RFID: "00845500"},
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HOST] == P30_IP


@pytest.mark.usefixtures("mock_keba_connection")
async def test_options_flow(hass: HomeAssistant, mock_config_entry) -> None:
    """RFID options are editable after setup."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_RFID: "deadbeef", CONF_RFID_CLASS: "01010400"}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_config_entry.options[CONF_RFID] == "deadbeef"
