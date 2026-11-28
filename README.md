# home-assistant-dri-eaz

Home Assistant custom integration for **local Bluetooth Low Energy (BLE)** monitoring and control of Dri-Eaz / Legend Brands dehumidifiers. Works natively with Home Assistant's Bluetooth integration and ESPHome `bluetooth_proxy` (`active: true`) nodes.

## Setup & Prerequisites

Before adding your dehumidifier to Home Assistant, do a one-time setup with the official **Dri-Eaz Command Center Pro** mobile app:

1. **Update device firmware (required for ESPHome Bluetooth proxies)**:
   - Connect to the dehumidifier in the Command Center Pro app.
   - Put the unit into **standby** (powered off via the power button, still plugged into wall power) — firmware updates will not start while the unit is actively running.
   - Install the latest firmware update (verified with **10.2.0** on a `DehuRA6M4` Revolution). Older 9.x firmware (e.g., `9.2.3`) fails GATT discovery / MTU negotiation through ESPHome ESP-IDF Bluetooth proxies, whereas `10.2.0` connects reliably.
2. **Disconnect the mobile app**:
   - Dri-Eaz dehumidifiers only allow one BLE connection at a time and stop advertising while the phone app is connected.
   - Close the Command Center Pro app (if needed, toggle phone Bluetooth off/on briefly) so the unit resumes advertising.
3. **Add to Home Assistant**:
   - Install this repository via HACS (as a custom repository) or copy `custom_components/drieaz` into your Home Assistant `config/custom_components/` directory, then restart Home Assistant.
   - Your dehumidifier should appear automatically under **Settings → Devices & Services** (or add it manually via **Add Integration → Dri-Eaz**).
   - Once set up, all monitoring and control runs **100% locally over BLE** — no cloud account or Wi-Fi connection is required. The integration disconnects between polls so ESPHome proxy slots stay free and the mobile app can still connect when needed.

## Supported Devices

- **Standard / LGR Dehumidifiers** (`DehuRA6M4` & `DehuSAMD51`): Revolution, LGR 2800i, LGR 3500i, LGR 6000Li, LGR 6500XLi, LGR 7000XLi, DrizAir 1800/2200, etc.
- **Wrap / RTOS Dehumidifiers** (`DehuWrap` & `RTOS`): DrizAir 1400, LGR 5000Li, 7500XL

## Entities

- **Humidifier** (`dehumidifier`): On/off (state-guarded power toggle), target humidity (`25–80%`), current inlet humidity, operating mode (`Humidistat` / `Continuous`), and action (`Drying` / `Idle` / `Off`).
- **Sensors**: Inlet & exhaust temperature/humidity, inlet/outlet moisture ratio (`g/kg`), operating state, humidistat state, current (`A`), job/life/filter/coil hours, and purge countdown.
- **Binary Sensors**: Drying, defrosting, water removal/pump, compressor, blower, and blower high speed.
- **Buttons**: Purge pump (and Reset job hours, disabled by default).

## Protocol Reference

See [docs/ble-protocol.md](./docs/ble-protocol.md) for the local BLE GATT protocol specification.

## Development

```bash
script/bootstrap
script/test
script/lint
```
