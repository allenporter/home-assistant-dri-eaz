"""Diagnostics support for Dri-Eaz."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant

from . import DriEazConfigEntry
from .const import CONF_SERIAL_NUMBER

TO_REDACT = {CONF_ADDRESS, CONF_SERIAL_NUMBER, "ble_address"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: DriEazConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a Dri-Eaz config entry."""
    coordinator = entry.runtime_data
    service_info = coordinator.last_service_info
    return {
        "entry": async_redact_data(
            {"data": dict(entry.data), "options": dict(entry.options)},
            TO_REDACT,
        ),
        "device_info": async_redact_data(
            asdict(coordinator.cached_device_info)
            if coordinator.cached_device_info is not None
            else None,
            TO_REDACT,
        ),
        "state": (
            async_redact_data(asdict(coordinator.data), TO_REDACT)
            if coordinator.data is not None
            else None
        ),
        "last_advertisement": (
            async_redact_data(asdict(coordinator.last_advertisement), TO_REDACT)
            if coordinator.last_advertisement is not None
            else None
        ),
        "bluetooth": (
            {
                "rssi": service_info.rssi,
                "source": service_info.source,
                "service_uuids": list(service_info.service_uuids),
            }
            if service_info is not None
            else None
        ),
    }
