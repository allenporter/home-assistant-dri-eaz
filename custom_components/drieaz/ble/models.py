"""Data models for Dri-Eaz BLE advertisements, device info, and live state."""

from __future__ import annotations

from dataclasses import dataclass

from .const import (
    BleAppState,
    BleResponseType,
    DeviceKind,
    HumidistatState,
    IconState,
    PowerType,
)


@dataclass(frozen=True)
class DriEazAdvertisement:
    """Parsed Dri-Eaz BLE manufacturer data payload (6, 9, or 12 bytes)."""

    serial_number: str
    model_index: int
    device_kind: DeviceKind = DeviceKind.UNKNOWN
    model_name: str | None = None
    status_raw: int = 0xA3
    is_non_idle: bool | None = None
    is_humidistat_enabled: bool | None = None
    is_omni_sense_enabled: bool | None = None
    firmware_version: str | None = None
    backup_firmware_version: str | None = None


@dataclass(frozen=True)
class DeviceInfo:
    """Parsed 48-byte DeviceInfo GATT characteristic."""

    name: str
    model_index: int
    serial_number: str
    ble_address: str
    hardware_version: str
    firmware_version: str
    winc_firmware_version: str
    model_name: str | None = None


@dataclass(frozen=True)
class DeviceStates:
    """Parsed 2-byte States bitfield characteristic."""

    raw: int
    unit_drying: bool
    defrost: bool
    water_removal: bool
    humidistat_state: HumidistatState
    ble_app_state: BleAppState


@dataclass(frozen=True)
class DeviceRelays:
    """Parsed 1-byte Relays bitfield characteristic."""

    raw: int
    blower_high: bool
    blower: bool
    pump: bool
    compressor: bool


@dataclass(frozen=True)
class JobDataReport:
    """Parsed 15-byte JobDataReport notification."""

    timestamp: int
    inlet_temp_c: float
    inlet_rh: float
    job_index: int
    response_type: BleResponseType


@dataclass(frozen=True)
class DehumidifierState:
    """Complete polled telemetry and state snapshot from a Dri-Eaz dehumidifier."""

    device_info: DeviceInfo | None = None
    inlet_temp_c: float | None = None
    inlet_rh: float | None = None
    inlet_gpp: float | None = None
    outlet_temp_c: float | None = None
    outlet_rh: float | None = None
    outlet_gpp: float | None = None
    process_temp_c: float | None = None
    process_rh: float | None = None
    amps: float | None = None
    job_hours: int | None = None
    life_hours: int | None = None
    filter_clean_hours: int | None = None
    coil_clean_hours: int | None = None
    humidistat_enabled: bool | None = None
    humidistat_setpoint: int | None = None
    states: DeviceStates | None = None
    relays: DeviceRelays | None = None
    icon_state: IconState | None = None
    icon_countdown: int | None = None
    purge_countdown: int | None = None
    power_type: PowerType | None = None

    @property
    def is_running(self) -> bool:
        """Return True if the unit is powered on / actively running.

        Matches the Command Center Pro ControlsDetailFrg.updatePowerButtonState
        state machine, supplemented with unit_drying and blower/compressor relays.
        """
        if self.icon_state in (
            IconState.DRYING,
            IconState.COMPRESSOR_DELAY,
            IconState.DEFROST,
            IconState.DROPLETS,
            IconState.WAIT,
        ):
            return True
        if self.states is not None:
            if self.states.unit_drying:
                return True
            if (
                self.states.ble_app_state == BleAppState.RUNNING
                and self.states.humidistat_state != HumidistatState.IDLE
            ):
                return True
            if self.states.ble_app_state in (
                BleAppState.COMPRESSOR_WAIT,
                BleAppState.DEFROST_WAIT,
            ) or self.states.humidistat_state in (
                HumidistatState.WARMUP,
                HumidistatState.COOLDOWN,
                HumidistatState.COMPRESSOR_WAIT,
            ):
                return True
        return self.relays is not None and (
            self.relays.blower or self.relays.compressor
        )

    @property
    def is_busy(self) -> bool:
        """Return True if the unit is mid-transition (app disables power toggle)."""
        if self.icon_state not in (None, IconState.NO_ICON):
            return False
        if self.states is None or self.states.unit_drying:
            return False
        if (
            self.states.ble_app_state == BleAppState.RUNNING
            and self.states.humidistat_state != HumidistatState.IDLE
        ):
            return False
        return self.states.ble_app_state in (
            BleAppState.INIT,
            BleAppState.COMPRESSOR_WAIT,
            BleAppState.DEFROST_WAIT,
        ) or self.states.humidistat_state in (
            HumidistatState.WARMUP,
            HumidistatState.COOLDOWN,
            HumidistatState.COMPRESSOR_WAIT,
        )

    @property
    def is_drying(self) -> bool:
        """Return True if the compressor/drying cycle is active."""
        if self.relays is not None and self.relays.compressor:
            return True
        return self.icon_state == IconState.DRYING

    @property
    def delta_gpp(self) -> float | None:
        """Return moisture removed (inlet - outlet in g/kg, clamped at 0.0)."""
        if self.inlet_gpp is None or self.outlet_gpp is None:
            return None
        return round(max(0.0, self.inlet_gpp - self.outlet_gpp), 2)
