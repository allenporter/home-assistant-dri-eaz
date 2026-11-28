"""Pure binary encoders and decoders for the Dri-Eaz BLE GATT protocol."""

from __future__ import annotations

import hashlib
import struct
from enum import IntEnum

from .const import (
    ADVERTISEMENT_STATUS_UNSET,
    CALIBRATE_CHALLENGE_LEN,
    CALIBRATE_SHARED_KEY,
    JOB_HOURS_RESET_BYTE,
    SERVICE_UUID_TO_KIND,
    TOGGLE_BYTE,
    WRAP_RTOS_TO_G_PER_KG,
    BleAppState,
    BleResponseType,
    DeviceKind,
    HumidistatState,
    IconState,
    PowerType,
    resolve_model_name,
)
from .models import (
    DeviceInfo,
    DeviceRelays,
    DeviceStates,
    DriEazAdvertisement,
    JobDataReport,
)


def _safe_enum[EnumT: IntEnum](
    enum_cls: type[EnumT], value: int, fallback: EnumT
) -> EnumT:
    try:
        return enum_cls(value)
    except ValueError:
        return fallback


def identify_device_kind(service_uuids: list[str] | tuple[str, ...]) -> DeviceKind:
    """Identify the Dri-Eaz DeviceKind from advertised GATT service UUIDs."""
    for u in service_uuids:
        kind = SERVICE_UUID_TO_KIND.get(u.lower())
        if kind is not None:
            return kind
    return DeviceKind.UNKNOWN


def parse_manufacturer_data(
    payload: bytes,
    device_kind: DeviceKind = DeviceKind.UNKNOWN,
) -> DriEazAdvertisement:
    """Parse Dri-Eaz 6, 9, or 12-byte BLE advertisement manufacturer data."""
    if len(payload) not in (6, 9, 12):
        raise ValueError(
            f"Invalid Dri-Eaz manufacturer data length {len(payload)}; "
            "expected 6, 9, or 12 bytes"
        )

    serial_number = payload[0:3].hex().upper()
    status_raw = payload[4]
    model_index = payload[5]

    if status_raw == ADVERTISEMENT_STATUS_UNSET:
        is_non_idle = None
        is_humidistat_enabled = None
        is_omni_sense_enabled = None
    else:
        is_non_idle = bool(status_raw & 0x01)
        is_humidistat_enabled = bool(status_raw & 0x02)
        is_omni_sense_enabled = bool(status_raw & 0x04)

    firmware_version = (
        f"{payload[6]}.{payload[7]}.{payload[8]}" if len(payload) >= 9 else None
    )
    backup_firmware_version = (
        f"{payload[9]}.{payload[10]}.{payload[11]}" if len(payload) == 12 else None
    )

    return DriEazAdvertisement(
        serial_number=serial_number,
        model_index=model_index,
        device_kind=device_kind,
        model_name=resolve_model_name(device_kind, model_index),
        status_raw=status_raw,
        is_non_idle=is_non_idle,
        is_humidistat_enabled=is_humidistat_enabled,
        is_omni_sense_enabled=is_omni_sense_enabled,
        firmware_version=firmware_version,
        backup_firmware_version=backup_firmware_version,
    )


def build_calibrate_response(challenge: bytes) -> bytes:
    """Compute the 32-byte SHA-256 Calibrate handshake response.

    The peripheral returns a 32-byte buffer (16 challenge bytes followed by
    16 zero-padding bytes) or a 16-byte buffer; only the first 16 bytes are
    concatenated with the 16-byte shared key before hashing.
    """
    if len(challenge) < CALIBRATE_CHALLENGE_LEN:
        raise ValueError(
            f"Calibrate challenge must be at least {CALIBRATE_CHALLENGE_LEN} "
            f"bytes, got {len(challenge)}"
        )
    return hashlib.sha256(
        challenge[:CALIBRATE_CHALLENGE_LEN] + CALIBRATE_SHARED_KEY
    ).digest()


def decode_device_info(
    data: bytes,
    device_kind: DeviceKind = DeviceKind.UNKNOWN,
) -> DeviceInfo:
    """Decode the 48-byte DeviceInfo GATT characteristic."""
    if len(data) != 48:
        raise ValueError(f"Expected 48-byte DeviceInfo payload, got {len(data)}")

    name = "".join(chr(b) for b in data[0:16] if 32 <= b < 127).strip()
    model_index = data[16]
    serial_number = bytes(reversed(data[17:20])).hex().upper()
    ble_address = ":".join(f"{b:02X}" for b in reversed(data[25:31]))
    hardware_version = f"{data[32]}.{data[33]}.{data[34]}"
    firmware_version = f"{data[36]}.{data[37]}.{data[38]}"
    winc_firmware_version = f"{data[39]}.{data[40]}.{data[41]}"

    return DeviceInfo(
        name=name,
        model_index=model_index,
        serial_number=serial_number,
        ble_address=ble_address,
        hardware_version=hardware_version,
        firmware_version=firmware_version,
        winc_firmware_version=winc_firmware_version,
        model_name=resolve_model_name(device_kind, model_index),
    )


def decode_wifi_mac_address(data: bytes) -> str | None:
    """Decode the 6-byte WINC3400 Wi-Fi MAC address from WifiStatus (bytes 0..5).

    Returns None if the MAC is unset (all zeros or all 0xFF).
    """
    if len(data) < 6:
        raise ValueError(
            f"Expected at least 6 bytes for WifiStatus MAC, got {len(data)}"
        )
    mac_bytes = data[0:6]
    if mac_bytes in (b"\x00" * 6, b"\xff" * 6):
        return None
    return ":".join(f"{b:02X}" for b in mac_bytes)


def decode_scaled_int16(data: bytes) -> float:
    """Decode a signed 16-bit little-endian fixed-point value (raw / 100.0)."""
    if len(data) != 2:
        raise ValueError(f"Expected 2 bytes for scaled int16, got {len(data)}")
    return struct.unpack("<h", data)[0] / 100.0


def decode_moisture_ratio(
    data: bytes, device_kind: DeviceKind = DeviceKind.UNKNOWN
) -> float:
    """Decode InletGPP / OutletGPP to g/kg across all dehumidifier families.

    DehuSAMD51 and DehuRA6M4 report g/kg * 100 directly; DehuWrap and RTOS
    report gr/kg * 100 and are normalized to g/kg.
    """
    value = decode_scaled_int16(data)
    if device_kind in (DeviceKind.DEHU_WRAP, DeviceKind.RTOS):
        return round(value * WRAP_RTOS_TO_G_PER_KG, 2)
    return value


def decode_power_type(data: bytes) -> PowerType:
    """Decode the 1-byte PowerType enum."""
    if len(data) != 1:
        raise ValueError(f"Expected 1 byte for PowerType, got {len(data)}")
    return _safe_enum(PowerType, data[0], PowerType.UNKNOWN)


def decode_int16(data: bytes) -> int:
    """Decode a signed 16-bit little-endian integer."""
    if len(data) != 2:
        raise ValueError(f"Expected 2 bytes for int16, got {len(data)}")
    return struct.unpack("<h", data)[0]


def decode_states(data: bytes) -> DeviceStates:
    """Decode the 2-byte little-endian States bitfield."""
    if len(data) != 2:
        raise ValueError(f"Expected 2 bytes for States, got {len(data)}")
    raw = struct.unpack("<H", data)[0]
    humidistat_raw = (raw & 0x0038) >> 3
    ble_app_raw = (raw & 0x01C0) >> 6
    return DeviceStates(
        raw=raw,
        unit_drying=bool(raw & 0x0001),
        defrost=bool(raw & 0x0002),
        water_removal=bool(raw & 0x0004),
        humidistat_state=_safe_enum(
            HumidistatState, humidistat_raw, HumidistatState.UNKNOWN
        ),
        ble_app_state=_safe_enum(BleAppState, ble_app_raw, BleAppState.UNKNOWN),
    )


def decode_relays(data: bytes) -> DeviceRelays:
    """Decode the 1-byte Relays bitfield."""
    if len(data) != 1:
        raise ValueError(f"Expected 1 byte for Relays, got {len(data)}")
    raw = data[0]
    return DeviceRelays(
        raw=raw,
        blower_high=bool(raw & 0x01),
        blower=bool(raw & 0x02),
        pump=bool(raw & 0x04),
        compressor=bool(raw & 0x08),
    )


def decode_icon_state(data: bytes) -> IconState:
    """Decode the 1-byte IconState enum."""
    if len(data) != 1:
        raise ValueError(f"Expected 1 byte for IconState, got {len(data)}")
    return _safe_enum(IconState, data[0], IconState.UNKNOWN)


def decode_humidistat(data: bytes) -> bool:
    """Decode the 1-byte Humidistat on/off flag."""
    if len(data) != 1:
        raise ValueError(f"Expected 1 byte for Humidistat, got {len(data)}")
    return data[0] != 0


def decode_humidistat_setpoint(data: bytes) -> int:
    """Decode the 1-byte HumidistatSetpoint (% RH)."""
    if len(data) != 1:
        raise ValueError(f"Expected 1 byte for HumidistatSetpoint, got {len(data)}")
    return data[0]


def decode_job_data_report(data: bytes) -> JobDataReport:
    """Decode a 15-byte JobDataReport binary record."""
    if len(data) != 15:
        raise ValueError(f"Expected 15 bytes for JobDataReport, got {len(data)}")
    timestamp, raw_temp, raw_rh, job_index, resp_type = struct.unpack("<qhhhB", data)
    return JobDataReport(
        timestamp=timestamp,
        inlet_temp_c=raw_temp / 100.0,
        inlet_rh=raw_rh / 100.0,
        job_index=job_index,
        response_type=_safe_enum(BleResponseType, resp_type, BleResponseType.UNKNOWN),
    )


def encode_power_toggle() -> bytes:
    """Encode the 1-byte PowerUnitToggle command."""
    return bytes((TOGGLE_BYTE,))


def encode_purge_toggle() -> bytes:
    """Encode the 1-byte PurgeUnitToggle command."""
    return bytes((TOGGLE_BYTE,))


def encode_humidistat(enabled: bool) -> bytes:
    """Encode the 1-byte Humidistat enable/disable command."""
    return bytes((0x01 if enabled else 0x00,))


def encode_humidistat_setpoint(rh_percent: int) -> bytes:
    """Encode the 1-byte HumidistatSetpoint (% RH, 0..100)."""
    if not 0 <= rh_percent <= 100:
        raise ValueError(f"Humidistat setpoint must be 0..100, got {rh_percent}")
    return bytes((rh_percent,))


def encode_job_hours_reset() -> bytes:
    """Encode the 1-byte JobHours reset command."""
    return bytes((JOB_HOURS_RESET_BYTE,))


def encode_time_data(timestamp: int, tz_offset_seconds: int = 0) -> bytes:
    """Encode the 12-byte TimeData payload (int64_le epoch + int32_le TZ offset)."""
    return struct.pack("<qi", timestamp, tz_offset_seconds)
