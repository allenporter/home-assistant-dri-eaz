"""Fixtures for the Dri-Eaz custom component tests."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import format_mac
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.drieaz.ble import (
    BleAppState,
    DehumidifierState,
    DeviceInfo,
    DeviceKind,
    DeviceRelays,
    DeviceStates,
    HumidistatState,
    IconState,
)
from custom_components.drieaz.const import (
    CONF_DEVICE_KIND,
    CONF_MODEL_NAME,
    CONF_SERIAL_NUMBER,
    DOMAIN,
)

TEST_ADDRESS = "60:8A:10:E4:05:79"
TEST_SERVICE_UUID = "9a8a9363-635d-9ba2-3843-42039163d01d"
TEST_MFR_DATA = bytes.fromhex("07 88 42 00 03 03")

REVOLUTION_SERVICE_INFO = BluetoothServiceInfoBleak(
    name="608A10E40578",
    address=TEST_ADDRESS,
    rssi=-65,
    manufacturer_data={0x6789: TEST_MFR_DATA},
    service_data={},
    service_uuids=[TEST_SERVICE_UUID],
    source="A0:76:4E:F1:DD:7E",
    device=BLEDevice(TEST_ADDRESS, "608A10E40578", {}),
    advertisement=AdvertisementData(
        local_name="608A10E40578",
        manufacturer_data={0x6789: TEST_MFR_DATA},
        service_data={},
        service_uuids=[TEST_SERVICE_UUID],
        rssi=-65,
        tx_power=None,
        platform_data=(),
    ),
    connectable=True,
    time=0.0,
    tx_power=None,
)


def make_revolution_state(
    *,
    ble_app_state: BleAppState = BleAppState.DEFROST_WAIT,
    unit_drying: bool = True,
    compressor: bool = False,
    humidistat_enabled: bool = True,
    humidistat_setpoint: int = 45,
) -> DehumidifierState:
    """Build a realistic Revolution DehumidifierState based on mac_calibrated2.log."""
    return DehumidifierState(
        device_info=DeviceInfo(
            name="Dehumidifier",
            model_index=3,
            serial_number="078842",
            ble_address=TEST_ADDRESS,
            hardware_version="2.0.1",
            firmware_version="9.2.3",
            winc_firmware_version="1.4.3",
            model_name="Revolution",
        ),
        inlet_temp_c=23.61,
        inlet_rh=47.83,
        inlet_gpp=8.78,
        outlet_temp_c=0.0,
        outlet_rh=0.0,
        outlet_gpp=9.44,
        process_temp_c=26.81,
        process_rh=42.0,
        amps=0.0,
        job_hours=1,
        life_hours=1,
        filter_clean_hours=12,
        coil_clean_hours=123,
        humidistat_enabled=humidistat_enabled,
        humidistat_setpoint=humidistat_setpoint,
        states=DeviceStates(
            raw=0x00C0,
            unit_drying=unit_drying,
            defrost=False,
            water_removal=False,
            humidistat_state=HumidistatState.IDLE,
            ble_app_state=ble_app_state,
        ),
        relays=DeviceRelays(
            raw=0x01,
            blower_high=True,
            blower=False,
            pump=False,
            compressor=compressor,
        ),
        icon_state=IconState.NO_ICON,
        icon_countdown=0,
        purge_countdown=0,
    )


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: None,
) -> Generator[None]:
    """Enable custom integrations in Home Assistant tests."""
    _ = enable_custom_integrations
    yield


@pytest.fixture(name="mock_ble_client")
def fixture_mock_ble_client() -> Generator[MagicMock]:
    """Mock DriEazClient and Home Assistant bluetooth helpers."""
    state = make_revolution_state()
    client_instance = MagicMock()
    client_instance.__aenter__ = AsyncMock(return_value=client_instance)
    client_instance.__aexit__ = AsyncMock(return_value=None)
    client_instance.read_device_info = AsyncMock(return_value=state.device_info)
    client_instance.read_wifi_mac = AsyncMock(return_value="60:8A:10:E4:05:78")
    client_instance.read_power_type = AsyncMock(return_value=state.power_type)
    client_instance.poll_state = AsyncMock(return_value=state)
    client_instance.read_power_state = AsyncMock(return_value=state)
    client_instance.toggle_power = AsyncMock()
    client_instance.toggle_purge = AsyncMock()
    client_instance.set_humidistat = AsyncMock()
    client_instance.set_humidistat_setpoint = AsyncMock()
    client_instance.reset_job_hours = AsyncMock()
    client_instance.write_time_data = AsyncMock()

    with (
        patch(
            "custom_components.drieaz.coordinator.DriEazClient",
            return_value=client_instance,
        ),
        patch(
            "custom_components.drieaz.coordinator.bluetooth.async_ble_device_from_address",
            return_value=REVOLUTION_SERVICE_INFO.device,
        ),
        patch(
            "custom_components.drieaz.coordinator.bluetooth.async_register_callback",
            return_value=lambda: None,
        ),
        patch(
            "custom_components.drieaz.coordinator.COMMAND_SETTLE_SECONDS",
            0.0,
        ),
    ):
        yield client_instance


@pytest.fixture(name="config_entry")
def fixture_config_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Create a MockConfigEntry for a Dri-Eaz Revolution."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=format_mac(TEST_ADDRESS),
        title="Dri-Eaz Revolution (078842)",
        data={
            CONF_ADDRESS: TEST_ADDRESS,
            CONF_DEVICE_KIND: str(DeviceKind.DEHU_RA6M4),
            CONF_MODEL_NAME: "Revolution",
            CONF_SERIAL_NUMBER: "078842",
        },
        options={},
    )
    entry.add_to_hass(hass)
    return entry
