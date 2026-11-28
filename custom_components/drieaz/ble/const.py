"""Constants and UUIDs for the Dri-Eaz / Legend Brands BLE GATT protocol."""

from __future__ import annotations

from enum import IntEnum, StrEnum

MANUFACTURER_ID = 0x6789

# Calibrate SHA-256 challenge-response handshake
CALIBRATE_SHARED_KEY = b"-KaPdSgVkYp3s6v9"
CALIBRATE_CHALLENGE_LEN = 16
CALIBRATE_CONFIRMATION = bytes((0x07, 0x08, 0x09, 0x0A))

# Control opcodes
TOGGLE_BYTE = 0x03
JOB_HOURS_RESET_BYTE = 0x00

# Advertisement status sentinel
ADVERTISEMENT_STATUS_UNSET = 0xA3

# Moisture ratio conversion: DehuWrap & RTOS report gr/kg (app scales by 0.4536 -> GPP),
# whereas DehuSAMD51 & DehuRA6M4 report g/kg (app scales by 7.0 -> GPP).
WRAP_RTOS_TO_G_PER_KG = 0.4536 / 7.0


class DeviceKind(StrEnum):
    """Dri-Eaz hardware platform families, identified by primary BLE service UUID."""

    DEHU_SAMD51 = "DehuSAMD51"
    DEHU_RA6M4 = "DehuRA6M4"
    DEHU_WRAP = "DehuWrap"
    RTOS = "RTOS"
    HEPA = "Hepa"
    PROTIMETER = "Protimeter"
    UNKNOWN = "Unknown"


SERVICE_UUID_TO_KIND: dict[str, DeviceKind] = {
    "1efbd3de-eed9-4092-9afc-664d6507d6e1": DeviceKind.DEHU_SAMD51,
    "9a8a9363-635d-9ba2-3843-42039163d01d": DeviceKind.DEHU_RA6M4,
    "64e33819-6435-471c-9f10-8e62edd66eac": DeviceKind.DEHU_WRAP,
    "b0ec3639-6d95-44fd-a0f3-083f127249bd": DeviceKind.RTOS,
    "79222ba8-7d08-11eb-9439-0242ac130002": DeviceKind.HEPA,
    "00005500-d102-11e1-9b23-00025b00a5a5": DeviceKind.PROTIMETER,
}

DEHUMIDIFIER_SERVICE_UUIDS: tuple[str, ...] = (
    "1efbd3de-eed9-4092-9afc-664d6507d6e1",
    "9a8a9363-635d-9ba2-3843-42039163d01d",
    "64e33819-6435-471c-9f10-8e62edd66eac",
    "b0ec3639-6d95-44fd-a0f3-083f127249bd",
)

# GATT Characteristic UUIDs
CHAR_CALIBRATE = "a7d004b3-1781-49e3-b8ce-ea482c20dfbd"
CHAR_DEVICE_INFO = "efe88407-d7e3-408b-9d8e-838ba98c2b6e"
CHAR_SERIAL_NUMBER = "71d24ddc-919f-07b1-8242-6d27bacc68b9"
CHAR_MODEL_INDEX = "ef623a05-11d0-b1ae-9a4d-15c483f04b34"
CHAR_POWER_TYPE = "ef623a05-5f44-11eb-ae93-0242ac130002"
CHAR_TIME_DATA = "a13ec3e9-5cfe-435d-938a-4a42488e9e9a"
CHAR_JOB_HOURS = "f61f9763-db15-4f0f-a7fe-d0ce7eda582a"
CHAR_LIFE_HOURS = "ac8e31c2-f4f8-49b5-946f-bf6ce944962f"
CHAR_FILTER_CLEAN = "a938a7e5-4824-4a74-8d99-a5cfad4296d4"
CHAR_COIL_CLEAN = "7c73e69f-eeb6-4f9c-8ae4-0ad7659c6652"

CHAR_INLET_TEMP = "87fba8e7-b134-4218-817c-60861c2b73c2"
CHAR_INLET_RH = "af0e9cd0-c46b-4d09-b26e-8b226b363dec"
CHAR_INLET_GPP = "1e267c26-1d96-421a-bc87-0f0b8c49e4a6"
CHAR_OUTLET_TEMP = "3b598245-3790-42d5-b909-ace8f0579877"
CHAR_OUTLET_RH = "c7493e3e-3b65-49b2-8414-d91ba989b08d"
CHAR_OUTLET_GPP = "9c78a424-a687-41d7-8fb9-7393085d46a8"
CHAR_PROCESS_TEMP = "819257c8-13ba-4ded-b83a-3481211bedf7"
CHAR_PROCESS_RH = "5bfabd43-1ae7-4739-b0c6-d54ad55f520f"
CHAR_AMPS = "67ba7a60-c553-4315-964c-f1fed6165648"
CHAR_STATES = "974bf77c-7842-4bcf-a31f-04fc3e7b98bc"
CHAR_RELAYS = "2a7daf52-bbf4-47ca-858c-8b350cb0245b"
CHAR_ICON_STATE = "d21ebf97-d647-4107-8e9f-155095fe3683"
CHAR_ICON_COUNTDOWN = "c5996ac2-626f-4cbb-bb26-3c7ed7a715f7"
CHAR_PURGE_COUNTDOWN = "0db1286e-c900-48f1-958a-9bbc2772a364"

CHAR_POWER_UNIT_TOGGLE = "ee0517ee-4629-11ea-b77f-2e728ce88125"
CHAR_PURGE_UNIT_TOGGLE = "ee051aaa-4629-11ea-b77f-2e728ce88125"
CHAR_HUMIDISTAT = "ee051bfe-4629-11ea-b77f-2e728ce88125"
CHAR_HUMIDISTAT_SETPOINT = "e1dc7dec-a381-4f56-a7af-ec647c7e2800"
CHAR_DESSICANT_SETPOINT = "8e6303b6-af25-4f03-aea3-91acece14966"

CHAR_JOB_DATA = "62e5a5c4-68eb-21af-504e-17d514ffb454"
CHAR_EVENT_DATA = "207cc77d-67c4-e0b1-184f-16f14f2678eb"
CHAR_WIFI_STATUS = "ef623a05-11d0-b1ae-9a4d-15c483f04b38"


class IconState(IntEnum):
    """Dehumidifier front-panel status icon."""

    UNKNOWN = -1
    NO_ICON = 0
    DRYING = 1
    COMPRESSOR_DELAY = 2
    DEFROST = 3
    DROPLETS = 4
    WAIT = 5


class HumidistatState(IntEnum):
    """Bits 3..5 of the States characteristic."""

    UNKNOWN = -1
    IDLE = 0
    WARMUP = 1
    RUNNING = 2
    COOLDOWN = 3
    COMPRESSOR_WAIT = 4


class BleAppState(IntEnum):
    """Bits 6..8 of the States characteristic."""

    UNKNOWN = -1
    INIT = 0
    IDLE = 1
    COMPRESSOR_WAIT = 2
    RUNNING = 3
    DEFROST_WAIT = 4


class PowerType(IntEnum):
    """Mains power configuration."""

    UNKNOWN = 0
    V115_60HZ = 1
    V230_50HZ = 2
    V110_50HZ = 3


class BleResponseType(IntEnum):
    """Response type byte in JobDataReport / EventReport."""

    UNKNOWN = -1
    NONE = 0
    JOB_REQUEST = 1
    JOB_LOG = 2
    BAD_TIMESTAMP = 3
    END_OF_LOG = 4
    EVENT_REQUEST = 5
    EVENT_LOG = 6


STANDARD_DEHU_MODELS: dict[int, str] = {
    0: "LGR 2800i",
    1: "LGR 3500i",
    2: "LGR 7000XLi",
    3: "Revolution",
    4: "CMC 200",
    5: "PHD200",
    6: "LGR145 XL",
    7: "Syclone XL",
    8: "LGR 6000Li",
    9: "LGR 6500XLi",
    11: "DrizAir 1800",
    12: "DrizAir 2200",
}

MODEL_CATALOG: dict[DeviceKind, dict[int, str]] = {
    DeviceKind.DEHU_SAMD51: STANDARD_DEHU_MODELS,
    DeviceKind.DEHU_RA6M4: STANDARD_DEHU_MODELS,
    DeviceKind.DEHU_WRAP: {0: "DrizAir 1400", 1: "LGR 5000Li"},
    DeviceKind.RTOS: {0: "DrizAir 1400", 1: "LGR5000Li", 2: "7500XL"},
    DeviceKind.HEPA: {0: "HEPA 700", 1: "AP 700"},
}


def resolve_model_name(device_kind: DeviceKind, model_index: int) -> str | None:
    """Resolve a 1-byte model index to a human-readable model name."""
    return MODEL_CATALOG.get(device_kind, {}).get(model_index)
