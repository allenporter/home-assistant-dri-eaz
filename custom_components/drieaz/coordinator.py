"""DataUpdateCoordinator for Dri-Eaz BLE dehumidifiers."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import timedelta
import logging
from typing import Any

from bleak import BleakError

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .ble import (
    MANUFACTURER_ID,
    DehumidifierState,
    DeviceInfo,
    DeviceKind,
    DriEazAdvertisement,
    DriEazClient,
    DriEazError,
    parse_manufacturer_data,
)
from .const import DEFAULT_SCAN_INTERVAL_SECONDS, DOMAIN

_LOGGER = logging.getLogger(__name__)

COMMAND_SETTLE_SECONDS = 0.25


class DriEazCoordinator(DataUpdateCoordinator[DehumidifierState]):
    """Coordinator managing serialized BLE polls and commands for a Dri-Eaz unit."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        config_entry: ConfigEntry[Any],
        address: str,
        device_kind: DeviceKind,
        serial_number: str | None = None,
        model_name: str | None = None,
        scan_interval: int = DEFAULT_SCAN_INTERVAL_SECONDS,
    ) -> None:
        """Initialize the Dri-Eaz coordinator."""
        self.address = address
        self.device_kind = device_kind
        self.serial_number = serial_number
        self.model_name = model_name
        self.cached_device_info: DeviceInfo | None = None
        self.last_advertisement: DriEazAdvertisement | None = None
        self.last_service_info: bluetooth.BluetoothServiceInfoBleak | None = None
        self._lock = asyncio.Lock()

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_{address}",
            update_interval=timedelta(seconds=scan_interval),
        )

        self._unsub_bluetooth: Callable[[], None] = bluetooth.async_register_callback(
            hass,
            self._async_handle_bluetooth_event,
            bluetooth.BluetoothCallbackMatcher(address=address, connectable=False),
            bluetooth.BluetoothScanningMode.PASSIVE,
        )

    @callback
    def async_stop(self) -> None:
        """Unregister passive Bluetooth advertisement listener."""
        self._unsub_bluetooth()

    @callback
    def _async_handle_bluetooth_event(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        _change: bluetooth.BluetoothChange,
    ) -> None:
        """Track passive BLE advertisements between active GATT polls."""
        self.last_service_info = service_info
        mfr = service_info.manufacturer_data.get(MANUFACTURER_ID)
        if not mfr:
            return
        try:
            adv = parse_manufacturer_data(mfr, self.device_kind)
        except ValueError:
            return
        self.last_advertisement = adv
        if self.serial_number is None:
            self.serial_number = adv.serial_number
        if self.model_name is None and adv.model_name:
            self.model_name = adv.model_name

    @property
    def device_name(self) -> str:
        """Return a human-readable device name."""
        model = (
            (self.cached_device_info.model_name if self.cached_device_info else None)
            or self.model_name
            or "Dehumidifier"
        )
        if self.serial_number:
            return f"Dri-Eaz {model} ({self.serial_number})"
        return f"Dri-Eaz {model}"

    @property
    def device_info(self) -> dr.DeviceInfo:
        """Return Home Assistant device registry info."""
        info = self.cached_device_info
        return dr.DeviceInfo(
            identifiers={(DOMAIN, self.address)},
            connections={(dr.CONNECTION_BLUETOOTH, self.address)},
            manufacturer="Dri-Eaz",
            model=(info.model_name if info else None)
            or self.model_name
            or "Dehumidifier",
            name=self.device_name,
            serial_number=(info.serial_number if info else None) or self.serial_number,
            hw_version=info.hardware_version if info else None,
            sw_version=info.firmware_version if info else None,
        )

    def _get_ble_device(self) -> Any:
        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if ble_device is None:
            raise DriEazError(
                f"Dri-Eaz device {self.address} is not reachable via Bluetooth"
            )
        return ble_device

    def _merge_device_info(self, state: DehumidifierState) -> DehumidifierState:
        """Update cached DeviceInfo and ensure state always carries it."""
        if state.device_info is not None:
            self.cached_device_info = state.device_info
            if self.serial_number is None:
                self.serial_number = state.device_info.serial_number
            if self.model_name is None and state.device_info.model_name:
                self.model_name = state.device_info.model_name
            return state
        if self.cached_device_info is not None:
            return replace(state, device_info=self.cached_device_info)
        return state

    async def _async_update_data(self) -> DehumidifierState:
        """Connect, calibrate, poll state, and disconnect."""
        async with self._lock:
            try:
                ble_device = self._get_ble_device()
                include_info = self.cached_device_info is None
                client = DriEazClient(
                    ble_device,
                    name=self.device_name,
                    device_kind=self.device_kind,
                )
                async with client:
                    state = await client.poll_state(include_device_info=include_info)
            except (BleakError, DriEazError, TimeoutError) as err:
                raise UpdateFailed(
                    f"Error communicating with Dri-Eaz {self.address}: {err}"
                ) from err

            return self._merge_device_info(state)

    async def async_execute_command(
        self,
        command: Callable[[DriEazClient], Awaitable[None]],
    ) -> DehumidifierState:
        """Connect, calibrate, run a command, re-poll state, and disconnect."""
        async with self._lock:
            try:
                ble_device = self._get_ble_device()
                client = DriEazClient(
                    ble_device,
                    name=self.device_name,
                    device_kind=self.device_kind,
                )
                async with client:
                    await command(client)
                    await asyncio.sleep(COMMAND_SETTLE_SECONDS)
                    state = await client.poll_state(
                        include_device_info=self.cached_device_info is None
                    )
            except (BleakError, DriEazError, TimeoutError) as err:
                raise HomeAssistantError(
                    f"Command failed for Dri-Eaz {self.address}: {err}"
                ) from err

            merged = self._merge_device_info(state)
            self.async_set_updated_data(merged)
            return merged
