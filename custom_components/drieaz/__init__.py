"""The Dri-Eaz BLE dehumidifier integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant

from .ble import DeviceKind
from .const import (
    CONF_DEVICE_KIND,
    CONF_MODEL_NAME,
    CONF_SCAN_INTERVAL,
    CONF_SERIAL_NUMBER,
    DEFAULT_SCAN_INTERVAL_SECONDS,
)
from .coordinator import DriEazCoordinator

type DriEazConfigEntry = ConfigEntry[DriEazCoordinator]

PLATFORMS: tuple[Platform, ...] = (
    Platform.HUMIDIFIER,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
)


async def async_setup_entry(hass: HomeAssistant, entry: DriEazConfigEntry) -> bool:
    """Set up Dri-Eaz from a config entry."""
    address: str = entry.data[CONF_ADDRESS]
    kind_raw: str = entry.data.get(CONF_DEVICE_KIND, DeviceKind.UNKNOWN)
    try:
        device_kind = DeviceKind(kind_raw)
    except ValueError:
        device_kind = DeviceKind.UNKNOWN

    coordinator = DriEazCoordinator(
        hass,
        config_entry=entry,
        address=address,
        device_kind=device_kind,
        serial_number=entry.data.get(CONF_SERIAL_NUMBER),
        model_name=entry.data.get(CONF_MODEL_NAME),
        scan_interval=entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_SECONDS
        ),
    )
    entry.async_on_unload(coordinator.async_stop)

    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DriEazConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
