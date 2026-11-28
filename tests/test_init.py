"""Tests for Dri-Eaz integration setup, entities, commands, and diagnostics."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from bleak import BleakError
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN
from homeassistant.components.button import SERVICE_PRESS
from homeassistant.components.humidifier import (
    ATTR_ACTION,
    ATTR_CURRENT_HUMIDITY,
    ATTR_HUMIDITY,
    ATTR_MODE,
    SERVICE_SET_HUMIDITY,
    SERVICE_SET_MODE,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    HumidifierAction,
)
from homeassistant.components.humidifier import (
    DOMAIN as HUMIDIFIER_DOMAIN,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.drieaz.ble import (
    BleAppState,
    DehumidifierState,
    DeviceRelays,
    DeviceStates,
    HumidistatState,
    IconState,
)
from custom_components.drieaz.const import MODE_CONTINUOUS, MODE_HUMIDISTAT
from custom_components.drieaz.diagnostics import async_get_config_entry_diagnostics

from .conftest import REVOLUTION_SERVICE_INFO, make_revolution_state


async def test_setup_unload_and_entities(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_ble_client: MagicMock,
) -> None:
    """Test full integration setup, entity states, and clean unload."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED

    # Humidifier entity
    hum = hass.states.get("humidifier.dri_eaz_revolution_078842")
    assert hum is not None
    assert hum.state == STATE_ON
    assert hum.attributes[ATTR_ACTION] == HumidifierAction.IDLE
    assert hum.attributes[ATTR_CURRENT_HUMIDITY] == 48
    assert hum.attributes[ATTR_HUMIDITY] == 45
    assert hum.attributes[ATTR_MODE] == MODE_HUMIDISTAT

    # Key sensors
    inlet_temp = hass.states.get("sensor.dri_eaz_revolution_078842_inlet_temperature")
    assert inlet_temp is not None
    assert float(inlet_temp.state) == 23.61

    inlet_rh = hass.states.get("sensor.dri_eaz_revolution_078842_inlet_humidity")
    assert inlet_rh is not None
    assert float(inlet_rh.state) == 47.83

    job_hours = hass.states.get("sensor.dri_eaz_revolution_078842_job_hours")
    assert job_hours is not None
    assert int(job_hours.state) == 1

    delta_moisture = hass.states.get(
        "sensor.dri_eaz_revolution_078842_moisture_removal"
    )
    assert delta_moisture is not None
    assert float(delta_moisture.state) == 0.0

    icon_countdown = hass.states.get(
        "sensor.dri_eaz_revolution_078842_status_countdown"
    )
    assert icon_countdown is not None
    assert int(icon_countdown.state) == 0

    ble_app_state = hass.states.get("sensor.dri_eaz_revolution_078842_controller_state")
    assert ble_app_state is not None
    assert ble_app_state.state == "defrost_wait"

    # Key binary sensors
    drying = hass.states.get("binary_sensor.dri_eaz_revolution_078842_drying")
    assert drying is not None
    assert drying.state == STATE_ON

    blower = hass.states.get("binary_sensor.dri_eaz_revolution_078842_blower")
    assert blower is not None
    assert blower.state == STATE_ON

    # Device registry registers both BLE and Wi-Fi MAC connections, and Wi-Fi MAC is persisted
    dev_reg = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(dev_reg, config_entry.entry_id)
    assert len(devices) == 1
    assert (dr.CONNECTION_NETWORK_MAC, "60:8a:10:e4:05:78") in devices[0].connections
    assert (dr.CONNECTION_BLUETOOTH, "60:8A:10:E4:05:79") in devices[0].connections
    assert config_entry.data["wifi_mac_address"] == "60:8A:10:E4:05:78"
    assert mock_ble_client.read_wifi_mac.await_count == 1

    # Diagnostics redacts address, serial_number & MACs and includes raw bitmasks
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diag["entry"]["data"]["address"] == "**REDACTED**"
    assert diag["entry"]["data"]["serial_number"] == "**REDACTED**"
    assert diag["entry"]["data"]["wifi_mac_address"] == "**REDACTED**"
    assert diag["device_info"]["firmware_version"] == "9.2.3"
    assert diag["raw_bitmasks"]["states_hex"] == "0x00c0"
    assert diag["raw_bitmasks"]["relays_hex"] == "0x01"

    # Unload and reload: Wi-Fi MAC is already in entry.data, so WifiStatus is not re-fetched
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_ble_client.read_wifi_mac.await_count == 1
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_humidifier_commands_and_toggle_guards(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_ble_client: MagicMock,
) -> None:
    """Test humidifier setpoint, mode, and state-guarded power toggle commands."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    entity_id = "humidifier.dri_eaz_revolution_078842"

    # Unit is already running -> turn_on should NOT send toggle_power
    await hass.services.async_call(
        HUMIDIFIER_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )
    mock_ble_client.toggle_power.assert_not_called()

    # Unit is running -> turn_off SHOULD send toggle_power
    await hass.services.async_call(
        HUMIDIFIER_DOMAIN,
        SERVICE_TURN_OFF,
        {ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )
    mock_ble_client.toggle_power.assert_awaited_once()

    # Set target humidity (optimistic update skips redundant full poll_state)
    polls_before = mock_ble_client.poll_state.await_count
    await hass.services.async_call(
        HUMIDIFIER_DOMAIN,
        SERVICE_SET_HUMIDITY,
        {ATTR_ENTITY_ID: entity_id, ATTR_HUMIDITY: 50},
        blocking=True,
    )
    mock_ble_client.set_humidistat_setpoint.assert_awaited_once_with(50)
    assert mock_ble_client.poll_state.await_count == polls_before
    hum_after = hass.states.get(entity_id)
    assert hum_after is not None
    assert hum_after.attributes[ATTR_HUMIDITY] == 50

    # Switch to continuous mode (optimistic update skips redundant full poll_state)
    await hass.services.async_call(
        HUMIDIFIER_DOMAIN,
        SERVICE_SET_MODE,
        {ATTR_ENTITY_ID: entity_id, ATTR_MODE: MODE_CONTINUOUS},
        blocking=True,
    )
    mock_ble_client.set_humidistat.assert_awaited_once_with(False)
    assert mock_ble_client.poll_state.await_count == polls_before
    hum_after = hass.states.get(entity_id)
    assert hum_after is not None
    assert hum_after.attributes[ATTR_MODE] == MODE_CONTINUOUS

    # Invalid mode raises ServiceValidationError
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            HUMIDIFIER_DOMAIN,
            SERVICE_SET_MODE,
            {ATTR_ENTITY_ID: entity_id, ATTR_MODE: "invalid_mode"},
            blocking=True,
        )

    # When unit is in standby (unit_drying=False), turn_on SHOULD send toggle_power
    mock_ble_client.toggle_power.reset_mock()
    standby = make_revolution_state(
        unit_drying=False, ble_app_state=BleAppState.RUNNING
    )
    mock_ble_client.read_power_state.return_value = standby
    mock_ble_client.poll_state.return_value = standby
    await hass.services.async_call(
        HUMIDIFIER_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )
    mock_ble_client.toggle_power.assert_awaited_once()

    # When unit is mid-transition (busy), power toggle is blocked
    mock_ble_client.toggle_power.reset_mock()
    mock_ble_client.read_power_state.return_value = DehumidifierState(
        states=DeviceStates(
            raw=0x0008,
            unit_drying=False,
            defrost=False,
            water_removal=False,
            humidistat_state=HumidistatState.WARMUP,
            ble_app_state=BleAppState.IDLE,
        ),
        relays=DeviceRelays(
            raw=0x00, blower_high=False, blower=False, pump=False, compressor=False
        ),
        icon_state=IconState.NO_ICON,
    )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            HUMIDIFIER_DOMAIN,
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: entity_id},
            blocking=True,
        )
    mock_ble_client.toggle_power.assert_not_called()


async def test_button_presses_and_command_error(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_ble_client: MagicMock,
) -> None:
    """Test purge button, cached device_info preservation, and HomeAssistantError on failure."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    # Reset job hours is disabled by default to prevent accidental taps
    assert hass.states.get("button.dri_eaz_revolution_078842_reset_job_hours") is None

    # Simulate poll_state returning device_info=None after command
    mock_ble_client.poll_state.return_value = make_revolution_state()
    await hass.services.async_call(
        BUTTON_DOMAIN,
        SERVICE_PRESS,
        {ATTR_ENTITY_ID: "button.dri_eaz_revolution_078842_purge_pump"},
        blocking=True,
    )
    mock_ble_client.toggle_purge.assert_awaited_once()
    assert config_entry.runtime_data.data.device_info is not None

    # Failed BLE command must raise HomeAssistantError (not UpdateFailed)
    mock_ble_client.toggle_purge.side_effect = BleakError("Link lost")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: "button.dri_eaz_revolution_078842_purge_pump"},
            blocking=True,
        )


async def test_passive_advertisement_triggers_refresh_and_slow_counter_merge(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_ble_client: MagicMock,
) -> None:
    """Test passive BLE advertisement state flips trigger refresh and slow counters persist."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = config_entry.runtime_data
    assert mock_ble_client.poll_state.await_count == 1

    # Intermediate poll omits slow counters, coordinator preserves previous values
    # and backs off update_interval to idle cadence (300s) when not running
    mock_ble_client.poll_state.return_value = DehumidifierState(
        inlet_temp_c=24.0,
        inlet_rh=46.0,
        inlet_gpp=9.0,
        outlet_gpp=7.5,
    )
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.data.job_hours == 1
    assert coordinator.data.life_hours == 1
    assert coordinator.data.delta_gpp == 1.5
    assert coordinator.update_interval is not None
    assert coordinator.update_interval.total_seconds() == 300

    # First advertisement establishes baseline without triggering refresh
    calls_before = mock_ble_client.poll_state.await_count
    coordinator._async_handle_bluetooth_event(REVOLUTION_SERVICE_INFO, MagicMock())
    await hass.async_block_till_done()
    assert mock_ble_client.poll_state.await_count == calls_before

    # Second advertisement with flipped is_non_idle triggers immediate refresh
    flipped_info = MagicMock(
        rssi=-60,
        source=REVOLUTION_SERVICE_INFO.source,
        service_uuids=REVOLUTION_SERVICE_INFO.service_uuids,
        manufacturer_data={0x6789: bytes.fromhex("07 88 42 00 02 03")},
    )
    coordinator._async_handle_bluetooth_event(flipped_info, MagicMock())
    await hass.async_block_till_done()
    assert mock_ble_client.poll_state.await_count == calls_before + 1

    # Diagnostics redacts the 3-byte serial prefix in manufacturer_data_hex
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diag["bluetooth"]["manufacturer_data_hex"] == "******000203"
