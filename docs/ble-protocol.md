# Dri-Eaz Local BLE GATT Protocol

Technical reference for local Bluetooth Low Energy (BLE) monitoring and control of Dri-Eaz / Legend Brands dehumidifiers.

---

## 1. Conventions

- **Byte order**: All multi-byte integers (`int16`, `uint16`, `int32`, `int64`) are **little-endian**.
- **Fixed-point sensors**: Temperature, relative humidity, and moisture ratio characteristics are signed 16-bit two's-complement integers scaled by `100.0`:
  `value = int16_le(bytes) / 100.0`
- **Single-central peripheral**: The device stops advertising while a BLE central (such as the vendor mobile app) is connected.
- **ESPHome `bluetooth_proxy` note**: On `DehuRA6M4` units (e.g., Revolution), firmware `10.2.0` or newer is recommended for reliable MTU negotiation and GATT discovery through ESPHome ESP-IDF proxies.

---

## 2. Primary BLE Service UUIDs & Model Catalog

Each dehumidifier family advertises one primary 128-bit GATT service UUID:

| Family       | Primary BLE Service UUID               | Models (by `modelIndex`)                                                                                                                                                                     |
| :----------- | :------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `DehuSAMD51` | `1efbd3de-eed9-4092-9afc-664d6507d6e1` | `0` LGR 2800i, `1` LGR 3500i, `2` LGR 7000XLi, `3` Revolution, `4` CMC 200, `5` PHD200, `6` LGR145 XL, `7` Syclone XL, `8` LGR 6000Li, `9` LGR 6500XLi, `11` DrizAir 1800, `12` DrizAir 2200 |
| `DehuRA6M4`  | `9a8a9363-635d-9ba2-3843-42039163d01d` | Same model table as `DehuSAMD51`                                                                                                                                                             |
| `DehuWrap`   | `64e33819-6435-471c-9f10-8e62edd66eac` | `0` DrizAir 1400, `1` LGR 5000Li                                                                                                                                                             |
| `RTOS`       | `b0ec3639-6d95-44fd-a0f3-083f127249bd` | `0` DrizAir 1400, `1` LGR5000Li, `2` 7500XL                                                                                                                                                  |

---

## 3. BLE Advertisement Manufacturer Data

- **Company ID**: `0x6789` (`26505`)
- **Payload lengths**: `6`, `9`, or `12` bytes

| Offset  | Size | Field                     | Encoding                                                                                                                                                                               |
| :-----: | :--: | :------------------------ | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `0..2`  | 3 B  | `serial_number`           | 3 bytes formatted as 6-character uppercase hex                                                                                                                                         |
|   `3`   | 1 B  | _(reserved)_              | Unused                                                                                                                                                                                 |
|   `4`   | 1 B  | `device_status`           | Bitfield (`0xA3` = unset/invalid):<br>• Bit `0` (`0x01`): `nonIdle` (`0` = standby, `1` = active)<br>• Bit `1` (`0x02`): `humidistatEnabled`<br>• Bit `2` (`0x04`): `omniSenseEnabled` |
|   `5`   | 1 B  | `model_index`             | 1-byte model index (scoped by family)                                                                                                                                                  |
| `6..8`  | 3 B  | `firmware_version`        | Optional (`len >= 9`): `major.minor.patch`                                                                                                                                             |
| `9..11` | 3 B  | `backup_firmware_version` | Optional (`len == 12`): `major.minor.patch`                                                                                                                                            |

---

## 4. Session Handshake (`Calibrate`)

After connecting, the dehumidifier requires a challenge-response handshake on `Calibrate` (`a7d004b3-1781-49e3-b8ce-ea482c20dfbd`, properties `read, write-without-response, notify`) before exposing live GATT reads/writes:

1. Enable notifications (`CCCD 0x2902`) on `Calibrate`.
2. Read `Calibrate` (returns 32 bytes: 16 challenge bytes + 16 zero-padding bytes).
3. Compute the 32-byte `SHA-256` digest of `challenge[:16] || shared_key` and write it back to `Calibrate` using **write-without-response** (`response=False`).
4. Wait for the 4-byte confirmation notification `07 08 09 0a`.

---

## 5. `DeviceInfo` Characteristic (48 Bytes)

UUID: `efe88407-d7e3-408b-9d8e-838ba98c2b6e` (`read`)

|  Offset  | Size | Field                   | Decoding                                                 |
| :------: | :--: | :---------------------- | :------------------------------------------------------- |
| `0..15`  | 16 B | `name`                  | NUL-padded ASCII string                                  |
|   `16`   | 1 B  | `model_index`           | 1-byte model index                                       |
| `17..19` | 3 B  | `serial_number`         | 3 bytes, reversed byte order, formatted as uppercase hex |
| `20..24` | 5 B  | _(reserved)_            | Unused                                                   |
| `25..30` | 6 B  | `ble_address`           | 6-byte BLE MAC address in little-endian (reversed) order |
| `31..34` | 4 B  | `hardware_version`      | `b[1].b[2].b[3]`                                         |
| `35..38` | 4 B  | `firmware_version`      | `b[1].b[2].b[3]`                                         |
| `39..41` | 3 B  | `winc_firmware_version` | `b[0].b[1].b[2]`                                         |
| `42..47` | 6 B  | _(reserved)_            | Unused                                                   |

---

## 6. Telemetry & State Characteristics

Telemetry characteristics are polled via GATT `read` (`Humidistat` and `HumidistatSetpoint` also support `notify`).

| Name             | UUID                                   | Props         | Encoding / Notes                                                                |
| :--------------- | :------------------------------------- | :------------ | :------------------------------------------------------------------------------ |
| `InletTemp`      | `87fba8e7-b134-4218-817c-60861c2b73c2` | `read`        | `int16_le / 100.0` (°C)                                                         |
| `InletRH`        | `af0e9cd0-c46b-4d09-b26e-8b226b363dec` | `read`        | `int16_le / 100.0` (%)                                                          |
| `InletGPP`       | `1e267c26-1d96-421a-bc87-0f0b8c49e4a6` | `read`        | `int16_le / 100.0` (g/kg moisture ratio)                                        |
| `OutletTemp`     | `3b598245-3790-42d5-b909-ace8f0579877` | `read`        | `int16_le / 100.0` (°C; `0.00` if unused on model)                              |
| `OutletRH`       | `c7493e3e-3b65-49b2-8414-d91ba989b08d` | `read`        | `int16_le / 100.0` (%; `0.00` if unused on model)                               |
| `OutletGPP`      | `9c78a424-a687-41d7-8fb9-7393085d46a8` | `read`        | `int16_le / 100.0` (g/kg moisture ratio)                                        |
| `ProcessTemp`    | `819257c8-13ba-4ded-b83a-3481211bedf7` | `read`        | `int16_le / 100.0` (°C, exhaust air)                                            |
| `ProcessRH`      | `5bfabd43-1ae7-4739-b0c6-d54ad55f520f` | `read`        | `int16_le / 100.0` (%, exhaust air)                                             |
| `Amps`           | `67ba7a60-c553-4315-964c-f1fed6165648` | `read`        | `int16_le / 100.0` (A)                                                          |
| `JobHours`       | `f61f9763-db15-4f0f-a7fe-d0ce7eda582a` | `read, write` | `int16_le` (hours); write `[0x00]` to reset                                     |
| `LifeHours`      | `ac8e31c2-f4f8-49b5-946f-bf6ce944962f` | `read`        | `int16_le` (hours)                                                              |
| `FilterClean`    | `a938a7e5-4824-4a74-8d99-a5cfad4296d4` | `read`        | `int16_le` (service counter, hours)                                             |
| `CoilClean`      | `7c73e69f-eeb6-4f9c-8ae4-0ad7659c6652` | `read`        | `int16_le` (service counter, hours)                                             |
| `States`         | `974bf77c-7842-4bcf-a31f-04fc3e7b98bc` | `read`        | `uint16_le` bitfield (see §7)                                                   |
| `Relays`         | `2a7daf52-bbf4-47ca-858c-8b350cb0245b` | `read`        | `uint8` bitfield (see §7)                                                       |
| `IconState`      | `d21ebf97-d647-4107-8e9f-155095fe3683` | `read`        | `uint8`: `0=NoIcon, 1=Drying, 2=CompressorDelay, 3=Defrost, 4=Droplets, 5=Wait` |
| `IconCountdown`  | `c5996ac2-626f-4cbb-bb26-3c7ed7a715f7` | `read`        | `int16_le` (seconds)                                                            |
| `PurgeCountdown` | `0db1286e-c900-48f1-958a-9bbc2772a364` | `read`        | `int16_le` (seconds)                                                            |

---

## 7. Bitfield Layouts (`States` & `Relays`)

### `States` (`uint16_le`)

|  Bits  |   Mask   | Field              | Values                                                       |
| :----: | :------: | :----------------- | :----------------------------------------------------------- |
|  `0`   | `0x0001` | `unit_drying`      | `0 = standby`, `1 = running/drying`                          |
|  `1`   | `0x0002` | `defrost`          | `0 = false`, `1 = true`                                      |
|  `2`   | `0x0004` | `water_removal`    | `0 = false`, `1 = true`                                      |
| `3..5` | `0x0038` | `humidistat_state` | `0=Idle, 1=Warmup, 2=Running, 3=Cooldown, 4=CompressorWait`  |
| `6..8` | `0x01C0` | `ble_app_state`    | `0=Init, 1=Idle, 2=CompressorWait, 3=Running, 4=DefrostWait` |

### `Relays` (`uint8`)

| Bit |  Mask  | Field         | Description                       |
| :-: | :----: | :------------ | :-------------------------------- |
| `0` | `0x01` | `blower_high` | Blower high-speed relay energized |
| `1` | `0x02` | `blower`      | Blower relay energized            |
| `2` | `0x04` | `pump`        | Condensate pump relay energized   |
| `3` | `0x08` | `compressor`  | Compressor relay energized        |

---

## 8. Control Commands

All control commands use GATT write with response (`response=True`):

| Name                 | UUID                                   | Write Payload       | Behavior                                                                               |
| :------------------- | :------------------------------------- | :------------------ | :------------------------------------------------------------------------------------- |
| `PowerUnitToggle`    | `ee0517ee-4629-11ea-b77f-2e728ce88125` | `[0x03]`            | Toggles unit power between standby and running (shutdown may take ~8–15 s to complete) |
| `PurgeUnitToggle`    | `ee051aaa-4629-11ea-b77f-2e728ce88125` | `[0x03]`            | Starts/toggles condensate pump purge                                                   |
| `Humidistat`         | `ee051bfe-4629-11ea-b77f-2e728ce88125` | `[0x00]` / `[0x01]` | `0x00` = continuous mode, `0x01` = humidistat mode                                     |
| `HumidistatSetpoint` | `e1dc7dec-a381-4f56-a7af-ec647c7e2800` | `[rh_percent]`      | Target relative humidity (`uint8`, % RH)                                               |
| `JobHours`           | `f61f9763-db15-4f0f-a7fe-d0ce7eda582a` | `[0x00]`            | Resets job hours counter to `0`                                                        |
