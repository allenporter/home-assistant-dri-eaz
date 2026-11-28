"""Tests for the Dri-Eaz config flow."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.drieaz.const import (
    CONF_DEVICE_KIND,
    CONF_MODEL_NAME,
    CONF_SERIAL_NUMBER,
    DOMAIN,
)

from .conftest import REVOLUTION_SERVICE_INFO, TEST_ADDRESS


async def test_bluetooth_discovery_flow(hass: HomeAssistant) -> None:
    """Test Bluetooth auto-discovery and confirmation."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_BLUETOOTH},
        data=REVOLUTION_SERVICE_INFO,
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "bluetooth_confirm"

    with patch(
        "custom_components.drieaz.async_setup_entry", return_value=True
    ) as mock_setup:
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={}
        )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Dri-Eaz Revolution (078842)"
    assert result2["data"] == {
        CONF_ADDRESS: TEST_ADDRESS,
        CONF_DEVICE_KIND: "DehuRA6M4",
        CONF_MODEL_NAME: "Revolution",
        CONF_SERIAL_NUMBER: "078842",
    }
    assert mock_setup.call_count == 1


async def test_user_flow_select_discovered_device(hass: HomeAssistant) -> None:
    """Test manual user flow with a discovered Dri-Eaz device."""
    with patch(
        "custom_components.drieaz.config_flow.async_discovered_service_info",
        return_value=[REVOLUTION_SERVICE_INFO],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "user"

        with patch("custom_components.drieaz.async_setup_entry", return_value=True):
            result2 = await hass.config_entries.flow.async_configure(
                result["flow_id"], user_input={CONF_ADDRESS: TEST_ADDRESS}
            )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Dri-Eaz Revolution (078842)"


async def test_user_flow_ignores_hepa_scrubber(hass: HomeAssistant) -> None:
    """Test HEPA air scrubbers sharing manufacturer ID 0x6789 are ignored."""
    hepa_info = BluetoothServiceInfoBleak(
        name="HEPA700",
        address="AA:BB:CC:DD:EE:FF",
        rssi=-60,
        manufacturer_data={0x6789: bytes.fromhex("12 34 56 00 00 00")},
        service_data={},
        service_uuids=["79222ba8-7d08-11eb-9439-0242ac130002"],
        source="A0:76:4E:F1:DD:7E",
        device=REVOLUTION_SERVICE_INFO.device,
        advertisement=REVOLUTION_SERVICE_INFO.advertisement,
        connectable=True,
        time=0.0,
        tx_power=None,
    )
    with patch(
        "custom_components.drieaz.config_flow.async_discovered_service_info",
        return_value=[hepa_info],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_user_flow_no_devices_found(hass: HomeAssistant) -> None:
    """Test user flow aborts when no Dri-Eaz devices are discovered."""
    with patch(
        "custom_components.drieaz.config_flow.async_discovered_service_info",
        return_value=[],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_options_flow(hass: HomeAssistant, config_entry) -> None:
    """Test configuring scan_interval via the options flow."""
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    with patch("custom_components.drieaz.async_setup_entry", return_value=True):
        result2 = await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={"scan_interval": 120}
        )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["data"] == {"scan_interval": 120}
