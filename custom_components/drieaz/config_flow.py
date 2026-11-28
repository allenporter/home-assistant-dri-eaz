"""Config flow for the Dri-Eaz integration."""

from __future__ import annotations

from typing import Any

import probatio
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .ble import (
    DEHUMIDIFIER_SERVICE_UUIDS,
    MANUFACTURER_ID,
    DeviceKind,
    identify_device_kind,
    parse_manufacturer_data,
)
from .const import (
    CONF_DEVICE_KIND,
    CONF_MODEL_NAME,
    CONF_SCAN_INTERVAL,
    CONF_SERIAL_NUMBER,
    DEFAULT_SCAN_INTERVAL_SECONDS,
    DOMAIN,
    MAX_SCAN_INTERVAL_SECONDS,
    MIN_SCAN_INTERVAL_SECONDS,
)


def _is_drieaz_dehumidifier(info: BluetoothServiceInfoBleak) -> bool:
    """Return True if the advertisement matches a Dri-Eaz dehumidifier."""
    uuids = {u.lower() for u in info.service_uuids}
    return any(u in uuids for u in DEHUMIDIFIER_SERVICE_UUIDS)


def _extract_metadata(
    info: BluetoothServiceInfoBleak,
) -> tuple[DeviceKind, str | None, str | None]:
    """Extract (device_kind, model_name, serial_number) from an advertisement."""
    device_kind = identify_device_kind(info.service_uuids)
    model_name: str | None = None
    serial_number: str | None = None
    mfr = info.manufacturer_data.get(MANUFACTURER_ID)
    if mfr:
        try:
            adv = parse_manufacturer_data(mfr, device_kind)
            model_name = adv.model_name
            serial_number = adv.serial_number
        except ValueError:
            pass
    return device_kind, model_name, serial_number


def _format_title(
    model_name: str | None, serial_number: str | None, address: str
) -> str:
    label = model_name or "Dehumidifier"
    suffix = serial_number or address
    return f"Dri-Eaz {label} ({suffix})"


class DriEazConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Dri-Eaz."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        """Return the options flow handler."""
        return DriEazOptionsFlow()

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovery_info: BluetoothServiceInfoBleak | None = None
        self._discovered_devices: dict[str, BluetoothServiceInfoBleak] = {}

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a Bluetooth discovery."""
        await self.async_set_unique_id(format_mac(discovery_info.address))
        self._abort_if_unique_id_configured()
        self._discovery_info = discovery_info

        _, model_name, serial_number = _extract_metadata(discovery_info)
        title = _format_title(model_name, serial_number, discovery_info.address)
        self.context["title_placeholders"] = {"name": title}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm Bluetooth discovery."""
        assert self._discovery_info is not None
        device_kind, model_name, serial_number = _extract_metadata(self._discovery_info)
        title = _format_title(model_name, serial_number, self._discovery_info.address)

        if user_input is not None:
            return self.async_create_entry(
                title=title,
                data={
                    CONF_ADDRESS: self._discovery_info.address,
                    CONF_DEVICE_KIND: str(device_kind),
                    CONF_MODEL_NAME: model_name,
                    CONF_SERIAL_NUMBER: serial_number,
                },
            )

        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": title},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the user step to pick a discovered Dri-Eaz device."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(format_mac(address), raise_on_progress=False)
            self._abort_if_unique_id_configured()
            info = self._discovered_devices[address]
            device_kind, model_name, serial_number = _extract_metadata(info)
            title = _format_title(model_name, serial_number, address)
            return self.async_create_entry(
                title=title,
                data={
                    CONF_ADDRESS: address,
                    CONF_DEVICE_KIND: str(device_kind),
                    CONF_MODEL_NAME: model_name,
                    CONF_SERIAL_NUMBER: serial_number,
                },
            )

        current_addresses = self._async_current_ids()
        for info in async_discovered_service_info(self.hass, connectable=True):
            address = info.address
            if format_mac(address) in current_addresses:
                continue
            if address in self._discovered_devices:
                continue
            if _is_drieaz_dehumidifier(info):
                self._discovered_devices[address] = info

        if not self._discovered_devices:
            return self.async_abort(reason="no_devices_found")

        titles = {
            address: _format_title(*_extract_metadata(info)[1:], address)
            for address, info in self._discovered_devices.items()
        }
        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {probatio.Required(CONF_ADDRESS): probatio.In(titles)}
            ),
        )


class DriEazOptionsFlow(OptionsFlowWithReload):
    """Handle Dri-Eaz options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage Dri-Eaz polling options."""
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL])}
            )

        current_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_SECONDS
        )
        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_SCAN_INTERVAL,
                        default=current_interval,
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL_SECONDS,
                            max=MAX_SCAN_INTERVAL_SECONDS,
                            step=1,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="s",
                        )
                    ),
                }
            ),
        )
