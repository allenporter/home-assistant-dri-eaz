"""Binary sensor platform for Dri-Eaz dehumidifiers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DriEazConfigEntry
from .ble import DehumidifierState
from .coordinator import DriEazCoordinator
from .entity import DriEazEntity


@dataclass(frozen=True, kw_only=True)
class DriEazBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describes a Dri-Eaz binary sensor entity."""

    is_on_fn: Callable[[DehumidifierState], bool | None]


BINARY_SENSORS: tuple[DriEazBinarySensorEntityDescription, ...] = (
    DriEazBinarySensorEntityDescription(
        key="drying",
        translation_key="drying",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda s: s.states.unit_drying if s.states is not None else None,
    ),
    DriEazBinarySensorEntityDescription(
        key="defrost",
        translation_key="defrost",
        device_class=BinarySensorDeviceClass.COLD,
        is_on_fn=lambda s: s.states.defrost if s.states is not None else None,
    ),
    DriEazBinarySensorEntityDescription(
        key="water_removal",
        translation_key="water_removal",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda s: (
            (s.states.water_removal if s.states is not None else False)
            or (s.relays.pump if s.relays is not None else False)
            if (s.states is not None or s.relays is not None)
            else None
        ),
    ),
    DriEazBinarySensorEntityDescription(
        key="compressor",
        translation_key="compressor",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda s: s.relays.compressor if s.relays is not None else None,
    ),
    DriEazBinarySensorEntityDescription(
        key="blower",
        translation_key="blower",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda s: (
            s.relays.blower or s.relays.blower_high if s.relays is not None else None
        ),
    ),
    DriEazBinarySensorEntityDescription(
        key="blower_high",
        translation_key="blower_high",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda s: s.relays.blower_high if s.relays is not None else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DriEazConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Dri-Eaz binary sensor entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        DriEazBinarySensor(coordinator, description) for description in BINARY_SENSORS
    )


class DriEazBinarySensor(DriEazEntity, BinarySensorEntity):
    """Binary sensor entity for a Dri-Eaz dehumidifier."""

    def __init__(
        self,
        coordinator: DriEazCoordinator,
        description: DriEazBinarySensorEntityDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._description = description
        self._update_attrs()

    def _update_attrs(self) -> None:
        self._attr_is_on = (
            self._description.is_on_fn(self.coordinator.data)
            if self.coordinator.data is not None
            else None
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self._update_attrs()
        super()._handle_coordinator_update()
