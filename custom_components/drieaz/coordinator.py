"""DataUpdateCoordinator for Dri-Eaz BLE dehumidifiers."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import timedelta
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
    PowerType,
    parse_manufacturer_data,
)
from .const import (
    ACTIVE_SCAN_INTERVAL_SECONDS,
    CONF_WIFI_MAC,
    DOMAIN,
    IDLE_SCAN_INTERVAL_SECONDS,
    SLOW_COUNTER_INTERVAL_SECONDS,
)

_LOGGER = logging.getLogger(__name__)

COMMAND_SETTLE_SECONDS = 1.5
ACTIVE_SCAN_INTERVAL = timedelta(seconds=ACTIVE_SCAN_INTERVAL_SECONDS)
IDLE_SCAN_INTERVAL = timedelta(seconds=IDLE_SCAN_INTERVAL_SECONDS)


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
        wifi_mac_address: str | None = None,
    ) -> None:
        """Initialize the Dri-Eaz coordinator."""
        self.address = address
        self.device_kind = device_kind
        self.serial_number = serial_number
        self.model_name = model_name
        self.wifi_mac_address = wifi_mac_address
        self.cached_device_info: DeviceInfo | None = None
        self.cached_power_type: PowerType | None = None
        self.last_advertisement: DriEazAdvertisement | None = None
        self.last_service_info: bluetooth.BluetoothServiceInfoBleak | None = None
        self._last_mfr_bytes: bytes | None = None
        self._last_slow_poll_monotonic: float | None = None
        self._lock = asyncio.Lock()

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_{address}",
            update_interval=ACTIVE_SCAN_INTERVAL,
            always_update=False,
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
        if not mfr or mfr == self._last_mfr_bytes:
            return
        try:
            adv = parse_manufacturer_data(mfr, self.device_kind)
        except ValueError:
            return
        self._last_mfr_bytes = mfr
        prev_adv = self.last_advertisement
        self.last_advertisement = adv
        if self.serial_number is None:
            self.serial_number = adv.serial_number
        if self.model_name is None and adv.model_name:
            self.model_name = adv.model_name

        # Invalidate cached DeviceInfo if firmware version changed (e.g. after OTA)
        if (
            adv.firmware_version
            and self.cached_device_info is not None
            and adv.firmware_version != self.cached_device_info.firmware_version
        ):
            self.cached_device_info = None

        # Trigger an immediate refresh when physical buttons flip advertised state
        if (
            prev_adv is not None
            and self.data is not None
            and not self._lock.locked()
            and (
                (
                    adv.is_non_idle is not None
                    and prev_adv.is_non_idle is not None
                    and adv.is_non_idle != prev_adv.is_non_idle
                )
                or (
                    adv.is_humidistat_enabled is not None
                    and prev_adv.is_humidistat_enabled is not None
                    and adv.is_humidistat_enabled != prev_adv.is_humidistat_enabled
                )
            )
        ):
            self.hass.async_create_task(self.async_request_refresh())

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
        connections: set[tuple[str, str]] = {(dr.CONNECTION_BLUETOOTH, self.address)}
        if self.wifi_mac_address:
            connections.add(
                (dr.CONNECTION_NETWORK_MAC, dr.format_mac(self.wifi_mac_address))
            )
        return dr.DeviceInfo(
            identifiers={(DOMAIN, self.address)},
            connections=connections,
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

    def _update_polling_cadence(self, state: DehumidifierState) -> None:
        """Use active scan interval while running and back off when idle."""
        target = ACTIVE_SCAN_INTERVAL if state.is_running else IDLE_SCAN_INTERVAL
        if self.update_interval != target:
            self.update_interval = target

    async def _async_fetch_static_metadata(self, client: DriEazClient) -> None:
        """Fetch one-time hardware metadata (DeviceInfo, PowerType, Wi-Fi MAC) if missing."""
        if self.cached_device_info is None:
            info = await client.read_device_info()
            if info is not None:
                self.cached_device_info = info
                if self.serial_number is None:
                    self.serial_number = info.serial_number
                if self.model_name is None and info.model_name:
                    self.model_name = info.model_name
            self.cached_power_type = await client.read_power_type()

        if self.wifi_mac_address is None:
            wifi_mac = await client.read_wifi_mac()
            if wifi_mac is not None:
                self.wifi_mac_address = wifi_mac
                if self.config_entry is not None:
                    self.hass.config_entries.async_update_entry(
                        self.config_entry,
                        data={
                            **self.config_entry.data,
                            CONF_WIFI_MAC: wifi_mac,
                        },
                    )

    def _merge_state(self, state: DehumidifierState) -> DehumidifierState:
        """Merge cached metadata and slow-changing counters into a new snapshot."""
        prev = self.data
        updates: dict[str, Any] = {}

        if state.device_info is None and self.cached_device_info is not None:
            updates["device_info"] = self.cached_device_info
        if state.power_type is None and self.cached_power_type is not None:
            updates["power_type"] = self.cached_power_type

        if prev is not None:
            for field in (
                "job_hours",
                "life_hours",
                "filter_clean_hours",
                "coil_clean_hours",
            ):
                if getattr(state, field) is None:
                    prev_val = getattr(prev, field)
                    if prev_val is not None:
                        updates[field] = prev_val

        return replace(state, **updates) if updates else state

    async def _async_update_data(self) -> DehumidifierState:
        """Connect, calibrate, poll state, and disconnect."""
        async with self._lock:
            try:
                ble_device = self._get_ble_device()
                now = time.monotonic()
                include_slow = (
                    self._last_slow_poll_monotonic is None
                    or (now - self._last_slow_poll_monotonic)
                    >= SLOW_COUNTER_INTERVAL_SECONDS
                )
                client = DriEazClient(
                    ble_device,
                    name=self.device_name,
                    device_kind=self.device_kind,
                    ble_device_callback=self._get_ble_device,
                )
                async with client:
                    await self._async_fetch_static_metadata(client)
                    state = await client.poll_state(
                        include_slow_counters=include_slow,
                    )
            except (BleakError, DriEazError, TimeoutError) as err:
                raise UpdateFailed(
                    f"Error communicating with Dri-Eaz {self.address}: {err}"
                ) from err

            if include_slow:
                self._last_slow_poll_monotonic = now
            merged = self._merge_state(state)
            self._update_polling_cadence(merged)
            return merged

    async def async_execute_command(
        self,
        command: Callable[[DriEazClient], Awaitable[bool | None]],
        *,
        refresh_slow_counters: bool = False,
        optimistic_update: Callable[[DehumidifierState], DehumidifierState]
        | None = None,
    ) -> DehumidifierState:
        """Connect, calibrate, run a command, re-poll state, and disconnect."""
        async with self._lock:
            try:
                ble_device = self._get_ble_device()
                client = DriEazClient(
                    ble_device,
                    name=self.device_name,
                    device_kind=self.device_kind,
                    ble_device_callback=self._get_ble_device,
                )
                async with client:
                    did_write = await command(client)
                    if optimistic_update is not None and self.data is not None:
                        state = optimistic_update(self.data)
                    else:
                        if did_write is not False:
                            await asyncio.sleep(COMMAND_SETTLE_SECONDS)
                        await self._async_fetch_static_metadata(client)
                        state = await client.poll_state(
                            include_slow_counters=refresh_slow_counters,
                        )
            except HomeAssistantError:
                raise
            except (BleakError, DriEazError, TimeoutError) as err:
                raise HomeAssistantError(
                    f"Command failed for Dri-Eaz {self.address}: {err}"
                ) from err

            merged = self._merge_state(state)
            self._update_polling_cadence(merged)
            self.async_set_updated_data(merged)
            return merged
