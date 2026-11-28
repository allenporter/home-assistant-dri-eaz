# home-assistant-dri-eaz

Home Assistant custom integration for **local Bluetooth Low Energy (BLE)** monitoring and control of Dri-Eaz / Legend Brands dehumidifiers. Works natively with Home Assistant's Bluetooth integration and ESPHome `bluetooth_proxy` (`active: true`) nodes.

## Supported Devices

- **Standard / LGR Dehumidifiers** (`DehuRA6M4` & `DehuSAMD51`): Revolution, LGR 2800i, LGR 3500i, LGR 6000Li, LGR 6500XLi, LGR 7000XLi, DrizAir 1800/2200, etc.
- **Wrap / RTOS Dehumidifiers** (`DehuWrap` & `RTOS`): DrizAir 1400, LGR 5000Li, 7500XL

> **Firmware note**: On `DehuRA6M4` units (such as the Revolution), firmware **10.2.0+** is recommended for reliable GATT discovery over ESPHome Bluetooth proxies.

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
