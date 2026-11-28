"""Humidifier platform for Dri-Eaz dehumidifiers."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from homeassistant.components.humidifier import (
    HumidifierAction,
    HumidifierDeviceClass,
    HumidifierEntity,
    HumidifierEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DriEazConfigEntry
from .ble import DriEazClient
from .const import (
    MAX_HUMIDITY,
    MIN_HUMIDITY,
    MODE_CONTINUOUS,
    MODE_HUMIDISTAT,
)
from .coordinator import DriEazCoordinator
from .entity import DriEazEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DriEazConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Dri-Eaz dehumidifier entity."""
    async_add_entities([DriEazHumidifier(entry.runtime_data)])


class DriEazHumidifier(DriEazEntity, HumidifierEntity):
    """Representation of a Dri-Eaz dehumidifier."""

    _attr_device_class = HumidifierDeviceClass.DEHUMIDIFIER
    _attr_supported_features = HumidifierEntityFeature.MODES
    _attr_min_humidity = MIN_HUMIDITY
    _attr_max_humidity = MAX_HUMIDITY
    _attr_name = None
    _attr_translation_key = "dehumidifier"

    def __init__(self, coordinator: DriEazCoordinator) -> None:
        """Initialize the dehumidifier entity."""
        super().__init__(coordinator, "dehumidifier")
        self._attr_available_modes = [MODE_HUMIDISTAT, MODE_CONTINUOUS]
        self._update_attrs()

    def _update_attrs(self) -> None:
        state = self.coordinator.data
        if state is None:
            self._attr_is_on = None
            self._attr_action = None
            self._attr_current_humidity = None
            self._attr_target_humidity = None
            self._attr_mode = None
            return

        self._attr_is_on = state.is_running
        if not state.is_running:
            self._attr_action = HumidifierAction.OFF
        elif state.is_drying:
            self._attr_action = HumidifierAction.DRYING
        else:
            self._attr_action = HumidifierAction.IDLE

        self._attr_current_humidity = (
            round(state.inlet_rh) if state.inlet_rh is not None else None
        )
        self._attr_target_humidity = state.humidistat_setpoint
        if state.humidistat_enabled is None:
            self._attr_mode = None
        else:
            self._attr_mode = (
                MODE_HUMIDISTAT if state.humidistat_enabled else MODE_CONTINUOUS
            )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self._update_attrs()
        super()._handle_coordinator_update()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the dehumidifier on (state-guarded against toggle inversion)."""

        async def _cmd(client: DriEazClient) -> bool:
            current = await client.read_power_state()
            if current.is_busy:
                raise HomeAssistantError(
                    "Dehumidifier is mid-transition; try again shortly"
                )
            if not current.is_running:
                await client.toggle_power()
                return True
            return False

        await self.coordinator.async_execute_command(_cmd)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the dehumidifier off (state-guarded against toggle inversion)."""

        async def _cmd(client: DriEazClient) -> bool:
            current = await client.read_power_state()
            if current.is_busy:
                raise HomeAssistantError(
                    "Dehumidifier is mid-transition; try again shortly"
                )
            if current.is_running:
                await client.toggle_power()
                return True
            return False

        await self.coordinator.async_execute_command(_cmd)

    async def async_set_humidity(self, humidity: int) -> None:
        """Set the target relative humidity percentage."""
        clamped = max(MIN_HUMIDITY, min(MAX_HUMIDITY, humidity))

        async def _cmd(client: DriEazClient) -> None:
            await client.set_humidistat_setpoint(clamped)

        await self.coordinator.async_execute_command(
            _cmd,
            optimistic_update=lambda s: replace(s, humidistat_setpoint=clamped),
        )

    async def async_set_mode(self, mode: str) -> None:
        """Switch between humidistat and continuous drying modes."""
        valid_modes = (MODE_HUMIDISTAT, MODE_CONTINUOUS)
        if mode not in valid_modes:
            raise ServiceValidationError(
                f"Invalid mode '{mode}'; expected one of {list(valid_modes)}"
            )
        enable_humidistat = mode == MODE_HUMIDISTAT

        async def _cmd(client: DriEazClient) -> None:
            await client.set_humidistat(enable_humidistat)

        await self.coordinator.async_execute_command(
            _cmd,
            optimistic_update=lambda s: replace(
                s, humidistat_enabled=enable_humidistat
            ),
        )
