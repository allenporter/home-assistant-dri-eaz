"""Diagnostics support for Dri-Eaz."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant

from . import DriEazConfigEntry
from .ble import MANUFACTURER_ID
from .const import CONF_SERIAL_NUMBER

TO_REDACT = {CONF_ADDRESS, CONF_SERIAL_NUMBER, "ble_address", "wifi_mac_address"}


def _redact_manufacturer_data_hex(raw: bytes | None) -> str | None:
    """Format manufacturer data as hex with the 3-byte serial prefix redacted."""
    if not raw:
        return None
    if len(raw) <= 3:
        return "**REDACTED**"
    return f"******{raw[3:].hex()}"


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: DriEazConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a Dri-Eaz config entry."""
    coordinator = entry.runtime_data
    service_info = coordinator.last_service_info
    state = coordinator.data
    mfr_raw = (
        service_info.manufacturer_data.get(MANUFACTURER_ID)
        if service_info is not None
        else None
    )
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
            async_redact_data(asdict(state), TO_REDACT) if state is not None else None
        ),
        "raw_bitmasks": (
            {
                "states_hex": (
                    f"0x{state.states.raw:04x}" if state.states is not None else None
                ),
                "relays_hex": (
                    f"0x{state.relays.raw:02x}" if state.relays is not None else None
                ),
            }
            if state is not None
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
                "manufacturer_data_hex": _redact_manufacturer_data_hex(mfr_raw),
            }
            if service_info is not None
            else None
        ),
    }
