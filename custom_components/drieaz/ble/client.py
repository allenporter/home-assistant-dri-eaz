"""Async BLE client for Dri-Eaz dehumidifiers."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import Self

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.device import BLEDevice
from bleak_retry_connector import (
    BleakClientWithServiceCache,
    establish_connection,
)

from .const import (
    CALIBRATE_CONFIRMATION,
    CHAR_AMPS,
    CHAR_CALIBRATE,
    CHAR_COIL_CLEAN,
    CHAR_DEVICE_INFO,
    CHAR_FILTER_CLEAN,
    CHAR_HUMIDISTAT,
    CHAR_HUMIDISTAT_SETPOINT,
    CHAR_ICON_COUNTDOWN,
    CHAR_ICON_STATE,
    CHAR_INLET_GPP,
    CHAR_INLET_RH,
    CHAR_INLET_TEMP,
    CHAR_JOB_HOURS,
    CHAR_LIFE_HOURS,
    CHAR_OUTLET_GPP,
    CHAR_POWER_TYPE,
    CHAR_POWER_UNIT_TOGGLE,
    CHAR_PROCESS_RH,
    CHAR_PROCESS_TEMP,
    CHAR_PURGE_COUNTDOWN,
    CHAR_PURGE_UNIT_TOGGLE,
    CHAR_RELAYS,
    CHAR_STATES,
    CHAR_TIME_DATA,
    CHAR_WIFI_STATUS,
    DeviceKind,
    IconState,
    PowerType,
)
from .models import DehumidifierState, DeviceInfo
from .protocol import (
    build_calibrate_response,
    decode_device_info,
    decode_humidistat,
    decode_humidistat_setpoint,
    decode_icon_state,
    decode_int16,
    decode_moisture_ratio,
    decode_power_type,
    decode_relays,
    decode_scaled_int16,
    decode_states,
    decode_wifi_mac_address,
    encode_humidistat,
    encode_humidistat_setpoint,
    encode_job_hours_reset,
    encode_power_toggle,
    encode_purge_toggle,
    encode_time_data,
    identify_device_kind,
)

_LOGGER = logging.getLogger(__name__)


class DriEazError(Exception):
    """Base error for Dri-Eaz BLE operations."""


class DriEazCalibrationError(DriEazError):
    """Raised when the Calibrate challenge-response handshake fails."""


class DriEazClient:
    """Async Bleak client for a Dri-Eaz dehumidifier.

    Works both standalone (with a MAC/UUID string or BLEDevice) and inside
    Home Assistant (with a BLEDevice from habluetooth / ESPHome proxies via
    bleak-retry-connector).
    """

    def __init__(
        self,
        device: BLEDevice | str,
        *,
        name: str | None = None,
        device_kind: DeviceKind = DeviceKind.UNKNOWN,
        calibrate_timeout: float = 8.0,
        ble_device_callback: Callable[[], BLEDevice] | None = None,
    ) -> None:
        self._device = device
        self._name = name or (
            device.name
            if isinstance(device, BLEDevice) and device.name
            else str(device)
        )
        self._device_kind = device_kind
        self._calibrate_timeout = calibrate_timeout
        self._ble_device_callback = ble_device_callback
        self._client: BleakClient | None = None
        self._calibrated = False

    @property
    def is_connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    @property
    def is_calibrated(self) -> bool:
        return self._calibrated and self.is_connected

    async def __aenter__(self) -> Self:
        await self.connect()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.disconnect()

    async def connect(self, *, calibrate: bool = True) -> None:
        """Connect to the dehumidifier and perform the Calibrate handshake."""
        if self.is_connected:
            return

        if isinstance(self._device, BLEDevice):
            self._client = await establish_connection(
                BleakClientWithServiceCache,
                self._device,
                self._name,
                ble_device_callback=self._ble_device_callback,
            )
        else:
            client = BleakClient(self._device)
            await client.connect()
            self._client = client

        if self._device_kind == DeviceKind.UNKNOWN:
            self._device_kind = identify_device_kind(
                [svc.uuid for svc in self._client.services]
            )

        self._calibrated = False
        if calibrate:
            await self.calibrate()

    async def disconnect(self) -> None:
        """Disconnect from the dehumidifier."""
        self._calibrated = False
        if self._client is not None:
            try:
                if self._client.is_connected:
                    await self._client.disconnect()
            finally:
                self._client = None

    def _require_client(self) -> BleakClient:
        if self._client is None or not self._client.is_connected:
            raise DriEazError("Not connected to Dri-Eaz device")
        return self._client

    async def calibrate(self) -> None:
        """Execute the Dri-Eaz Calibrate SHA-256 challenge-response handshake."""
        client = self._require_client()
        confirmed = asyncio.Event()

        def _on_notify(_sender: BleakGATTCharacteristic, data: bytearray) -> None:
            if bytes(data) == CALIBRATE_CONFIRMATION:
                confirmed.set()

        await client.start_notify(CHAR_CALIBRATE, _on_notify)
        try:
            challenge = bytes(await client.read_gatt_char(CHAR_CALIBRATE))
            if challenge == CALIBRATE_CONFIRMATION:
                self._calibrated = True
                return

            digest = build_calibrate_response(challenge)
            await client.write_gatt_char(CHAR_CALIBRATE, digest, response=False)
            await asyncio.wait_for(confirmed.wait(), timeout=self._calibrate_timeout)
            self._calibrated = True
        except TimeoutError as err:
            try:
                await client.stop_notify(CHAR_CALIBRATE)
            except Exception:
                _LOGGER.debug("Failed to stop notify on Calibrate", exc_info=True)
            raise DriEazCalibrationError(
                f"Calibrate handshake timed out after {self._calibrate_timeout}s"
            ) from err
        except Exception:
            try:
                await client.stop_notify(CHAR_CALIBRATE)
            except Exception:
                _LOGGER.debug("Failed to stop notify on Calibrate", exc_info=True)
            raise

    async def _read_optional(self, uuid: str) -> bytes | None:
        client = self._require_client()
        if client.services.get_characteristic(uuid) is None:
            return None
        return bytes(await client.read_gatt_char(uuid))

    async def _read_decoded[T](
        self, uuid: str, decoder: Callable[[bytes], T]
    ) -> T | None:
        raw = await self._read_optional(uuid)
        return decoder(raw) if raw else None

    async def read_device_info(self) -> DeviceInfo | None:
        """Read and decode the 48-byte DeviceInfo characteristic."""
        return await self._read_decoded(
            CHAR_DEVICE_INFO,
            lambda raw: decode_device_info(raw, self._device_kind),
        )

    async def read_wifi_mac(self) -> str | None:
        """Read the 6-byte WINC3400 Wi-Fi MAC address from WifiStatus."""
        raw = await self._read_optional(CHAR_WIFI_STATUS)
        if raw is None or len(raw) < 6:
            return None
        return decode_wifi_mac_address(raw)

    async def read_power_type(self) -> PowerType | None:
        """Read and decode the 1-byte PowerType characteristic."""
        return await self._read_decoded(CHAR_POWER_TYPE, decode_power_type)

    async def read_power_state(self) -> DehumidifierState:
        """Read only the minimal state characteristics needed for power toggle checks."""
        return DehumidifierState(
            states=await self._read_decoded(CHAR_STATES, decode_states),
            relays=await self._read_decoded(CHAR_RELAYS, decode_relays),
            icon_state=await self._read_decoded(CHAR_ICON_STATE, decode_icon_state),
        )

    async def poll_state(
        self, *, include_slow_counters: bool = False
    ) -> DehumidifierState:
        """Poll live dehumidifier telemetry and state characteristics."""
        states = await self._read_decoded(CHAR_STATES, decode_states)
        relays = await self._read_decoded(CHAR_RELAYS, decode_relays)
        icon_state = await self._read_decoded(CHAR_ICON_STATE, decode_icon_state)

        relays_idle = relays is not None and not (
            relays.compressor or relays.blower or relays.blower_high
        )
        pump_idle = (
            states is not None
            and not states.water_removal
            and relays is not None
            and not relays.pump
        )

        return DehumidifierState(
            states=states,
            relays=relays,
            icon_state=icon_state,
            inlet_temp_c=await self._read_decoded(CHAR_INLET_TEMP, decode_scaled_int16),
            inlet_rh=await self._read_decoded(CHAR_INLET_RH, decode_scaled_int16),
            inlet_gpp=await self._read_decoded(
                CHAR_INLET_GPP,
                lambda raw: decode_moisture_ratio(raw, self._device_kind),
            ),
            outlet_gpp=await self._read_decoded(
                CHAR_OUTLET_GPP,
                lambda raw: decode_moisture_ratio(raw, self._device_kind),
            ),
            process_temp_c=await self._read_decoded(
                CHAR_PROCESS_TEMP, decode_scaled_int16
            ),
            process_rh=await self._read_decoded(CHAR_PROCESS_RH, decode_scaled_int16),
            amps=(
                0.0
                if relays_idle
                else await self._read_decoded(CHAR_AMPS, decode_scaled_int16)
            ),
            humidistat_enabled=await self._read_decoded(
                CHAR_HUMIDISTAT, decode_humidistat
            ),
            humidistat_setpoint=await self._read_decoded(
                CHAR_HUMIDISTAT_SETPOINT, decode_humidistat_setpoint
            ),
            icon_countdown=(
                0
                if icon_state == IconState.NO_ICON
                else await self._read_decoded(CHAR_ICON_COUNTDOWN, decode_int16)
            ),
            purge_countdown=(
                0
                if pump_idle
                else await self._read_decoded(CHAR_PURGE_COUNTDOWN, decode_int16)
            ),
            job_hours=(
                await self._read_decoded(CHAR_JOB_HOURS, decode_int16)
                if include_slow_counters
                else None
            ),
            life_hours=(
                await self._read_decoded(CHAR_LIFE_HOURS, decode_int16)
                if include_slow_counters
                else None
            ),
            filter_clean_hours=(
                await self._read_decoded(CHAR_FILTER_CLEAN, decode_int16)
                if include_slow_counters
                else None
            ),
            coil_clean_hours=(
                await self._read_decoded(CHAR_COIL_CLEAN, decode_int16)
                if include_slow_counters
                else None
            ),
        )

    async def toggle_power(self) -> None:
        """Toggle unit power (PowerUnitToggle = [0x03])."""
        client = self._require_client()
        await client.write_gatt_char(
            CHAR_POWER_UNIT_TOGGLE, encode_power_toggle(), response=True
        )

    async def toggle_purge(self) -> None:
        """Toggle condensate pump purge (PurgeUnitToggle = [0x03])."""
        client = self._require_client()
        await client.write_gatt_char(
            CHAR_PURGE_UNIT_TOGGLE, encode_purge_toggle(), response=True
        )

    async def set_humidistat(self, enabled: bool) -> None:
        """Enable or disable humidistat mode."""
        client = self._require_client()
        await client.write_gatt_char(
            CHAR_HUMIDISTAT, encode_humidistat(enabled), response=True
        )

    async def set_humidistat_setpoint(self, rh_percent: int) -> None:
        """Set target relative humidity setpoint (% RH)."""
        client = self._require_client()
        await client.write_gatt_char(
            CHAR_HUMIDISTAT_SETPOINT,
            encode_humidistat_setpoint(rh_percent),
            response=True,
        )

    async def reset_job_hours(self) -> None:
        """Reset the job hours counter to 0."""
        client = self._require_client()
        await client.write_gatt_char(
            CHAR_JOB_HOURS, encode_job_hours_reset(), response=True
        )

    async def write_time_data(
        self,
        timestamp: int | None = None,
        tz_offset_seconds: int | None = None,
    ) -> None:
        """Sync the unit's internal RTC clock (12-byte TimeData characteristic)."""
        client = self._require_client()
        if client.services.get_characteristic(CHAR_TIME_DATA) is None:
            return
        if timestamp is None:
            timestamp = int(time.time())
        if tz_offset_seconds is None:
            offset = datetime.now().astimezone().utcoffset()
            tz_offset_seconds = int(offset.total_seconds()) if offset else 0
        await client.write_gatt_char(
            CHAR_TIME_DATA,
            encode_time_data(timestamp, tz_offset_seconds),
            response=False,
        )
