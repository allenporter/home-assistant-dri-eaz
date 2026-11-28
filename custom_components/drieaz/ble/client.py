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
    CHAR_OUTLET_RH,
    CHAR_OUTLET_TEMP,
    CHAR_POWER_TYPE,
    CHAR_POWER_UNIT_TOGGLE,
    CHAR_PROCESS_RH,
    CHAR_PROCESS_TEMP,
    CHAR_PURGE_COUNTDOWN,
    CHAR_PURGE_UNIT_TOGGLE,
    CHAR_RELAYS,
    CHAR_STATES,
    CHAR_TIME_DATA,
    DeviceKind,
    IconState,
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

    async def read_device_info(self) -> DeviceInfo | None:
        """Read and decode the 48-byte DeviceInfo characteristic."""
        raw = await self._read_optional(CHAR_DEVICE_INFO)
        if raw is None:
            return None
        return decode_device_info(raw, self._device_kind)

    async def read_power_state(self) -> DehumidifierState:
        """Read only the minimal state characteristics needed for power toggle checks."""
        states = await self._read_optional(CHAR_STATES)
        relays = await self._read_optional(CHAR_RELAYS)
        icon_state = await self._read_optional(CHAR_ICON_STATE)
        return DehumidifierState(
            states=decode_states(states) if states else None,
            relays=decode_relays(relays) if relays else None,
            icon_state=decode_icon_state(icon_state) if icon_state else None,
        )

    async def poll_state(
        self,
        *,
        include_device_info: bool = True,
        include_outlet_sensors: bool = False,
        include_slow_counters: bool = True,
    ) -> DehumidifierState:
        """Poll dehumidifier telemetry and state characteristics."""
        device_info = await self.read_device_info() if include_device_info else None
        power_type = (
            await self._read_optional(CHAR_POWER_TYPE) if include_device_info else None
        )

        # Read core state bitfields first so we can skip zero-in-idle characteristics
        states_raw = await self._read_optional(CHAR_STATES)
        relays_raw = await self._read_optional(CHAR_RELAYS)
        icon_state_raw = await self._read_optional(CHAR_ICON_STATE)

        states = decode_states(states_raw) if states_raw else None
        relays = decode_relays(relays_raw) if relays_raw else None
        icon_state = decode_icon_state(icon_state_raw) if icon_state_raw else None

        inlet_temp = await self._read_optional(CHAR_INLET_TEMP)
        inlet_rh = await self._read_optional(CHAR_INLET_RH)
        inlet_gpp = await self._read_optional(CHAR_INLET_GPP)
        outlet_temp = (
            await self._read_optional(CHAR_OUTLET_TEMP)
            if include_outlet_sensors
            else None
        )
        outlet_rh = (
            await self._read_optional(CHAR_OUTLET_RH)
            if include_outlet_sensors
            else None
        )
        outlet_gpp = await self._read_optional(CHAR_OUTLET_GPP)
        process_temp = await self._read_optional(CHAR_PROCESS_TEMP)
        process_rh = await self._read_optional(CHAR_PROCESS_RH)

        if relays is not None and not (
            relays.compressor or relays.blower or relays.blower_high
        ):
            amps_val: float | None = 0.0
        else:
            amps_raw = await self._read_optional(CHAR_AMPS)
            amps_val = decode_scaled_int16(amps_raw) if amps_raw else None

        job_hours = (
            await self._read_optional(CHAR_JOB_HOURS) if include_slow_counters else None
        )
        life_hours = (
            await self._read_optional(CHAR_LIFE_HOURS)
            if include_slow_counters
            else None
        )
        filter_clean = (
            await self._read_optional(CHAR_FILTER_CLEAN)
            if include_slow_counters
            else None
        )
        coil_clean = (
            await self._read_optional(CHAR_COIL_CLEAN)
            if include_slow_counters
            else None
        )
        humidistat = await self._read_optional(CHAR_HUMIDISTAT)
        setpoint = await self._read_optional(CHAR_HUMIDISTAT_SETPOINT)

        if icon_state == IconState.NO_ICON:
            icon_countdown_val: int | None = 0
        else:
            icon_countdown_raw = await self._read_optional(CHAR_ICON_COUNTDOWN)
            icon_countdown_val = (
                decode_int16(icon_countdown_raw) if icon_countdown_raw else None
            )

        if (
            states is not None
            and not states.water_removal
            and relays is not None
            and not relays.pump
        ):
            purge_countdown_val: int | None = 0
        else:
            purge_countdown_raw = await self._read_optional(CHAR_PURGE_COUNTDOWN)
            purge_countdown_val = (
                decode_int16(purge_countdown_raw) if purge_countdown_raw else None
            )

        return DehumidifierState(
            device_info=device_info,
            inlet_temp_c=decode_scaled_int16(inlet_temp) if inlet_temp else None,
            inlet_rh=decode_scaled_int16(inlet_rh) if inlet_rh else None,
            inlet_gpp=(
                decode_moisture_ratio(inlet_gpp, self._device_kind)
                if inlet_gpp
                else None
            ),
            outlet_temp_c=decode_scaled_int16(outlet_temp) if outlet_temp else None,
            outlet_rh=decode_scaled_int16(outlet_rh) if outlet_rh else None,
            outlet_gpp=(
                decode_moisture_ratio(outlet_gpp, self._device_kind)
                if outlet_gpp
                else None
            ),
            process_temp_c=decode_scaled_int16(process_temp) if process_temp else None,
            process_rh=decode_scaled_int16(process_rh) if process_rh else None,
            amps=amps_val,
            job_hours=decode_int16(job_hours) if job_hours else None,
            life_hours=decode_int16(life_hours) if life_hours else None,
            filter_clean_hours=decode_int16(filter_clean) if filter_clean else None,
            coil_clean_hours=decode_int16(coil_clean) if coil_clean else None,
            humidistat_enabled=decode_humidistat(humidistat) if humidistat else None,
            humidistat_setpoint=(
                decode_humidistat_setpoint(setpoint) if setpoint else None
            ),
            states=states,
            relays=relays,
            icon_state=icon_state,
            icon_countdown=icon_countdown_val,
            purge_countdown=purge_countdown_val,
            power_type=decode_power_type(power_type) if power_type else None,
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
