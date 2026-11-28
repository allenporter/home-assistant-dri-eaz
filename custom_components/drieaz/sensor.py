"""Sensor platform for Dri-Eaz dehumidifiers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DriEazConfigEntry
from .ble import (
    BleAppState,
    DehumidifierState,
    HumidistatState,
    IconState,
    PowerType,
)
from .coordinator import DriEazCoordinator
from .entity import DriEazEntity

ICON_STATE_MAP: dict[IconState, str] = {
    IconState.NO_ICON: "no_icon",
    IconState.DRYING: "drying",
    IconState.COMPRESSOR_DELAY: "compressor_delay",
    IconState.DEFROST: "defrost",
    IconState.DROPLETS: "droplets",
    IconState.WAIT: "wait",
}

HUMIDISTAT_STATE_MAP: dict[HumidistatState, str] = {
    HumidistatState.IDLE: "idle",
    HumidistatState.WARMUP: "warmup",
    HumidistatState.RUNNING: "running",
    HumidistatState.COOLDOWN: "cooldown",
    HumidistatState.COMPRESSOR_WAIT: "compressor_wait",
}

BLE_APP_STATE_MAP: dict[BleAppState, str] = {
    BleAppState.INIT: "init",
    BleAppState.IDLE: "idle",
    BleAppState.COMPRESSOR_WAIT: "compressor_wait",
    BleAppState.RUNNING: "running",
    BleAppState.DEFROST_WAIT: "defrost_wait",
}

POWER_TYPE_MAP: dict[PowerType, str] = {
    PowerType.V115_60HZ: "115v_60hz",
    PowerType.V230_50HZ: "230v_50hz",
    PowerType.V110_50HZ: "110v_50hz",
}


@dataclass(frozen=True, kw_only=True)
class DriEazSensorEntityDescription(SensorEntityDescription):
    """Describes a Dri-Eaz sensor entity."""

    value_fn: Callable[[DehumidifierState], float | int | str | None] | None = None
    coordinator_value_fn: (
        Callable[[DriEazCoordinator], float | int | str | None] | None
    ) = None


SENSORS: tuple[DriEazSensorEntityDescription, ...] = (
    DriEazSensorEntityDescription(
        key="inlet_temperature",
        translation_key="inlet_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.inlet_temp_c,
    ),
    DriEazSensorEntityDescription(
        key="inlet_humidity",
        translation_key="inlet_humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.inlet_rh,
    ),
    DriEazSensorEntityDescription(
        key="process_temperature",
        translation_key="process_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.process_temp_c,
    ),
    DriEazSensorEntityDescription(
        key="process_humidity",
        translation_key="process_humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.process_rh,
    ),
    DriEazSensorEntityDescription(
        key="inlet_moisture",
        translation_key="inlet_moisture",
        native_unit_of_measurement="g/kg",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.inlet_gpp,
    ),
    DriEazSensorEntityDescription(
        key="outlet_moisture",
        translation_key="outlet_moisture",
        native_unit_of_measurement="g/kg",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.outlet_gpp,
    ),
    DriEazSensorEntityDescription(
        key="delta_moisture",
        translation_key="delta_moisture",
        native_unit_of_measurement="g/kg",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.delta_gpp,
    ),
    DriEazSensorEntityDescription(
        key="outlet_temperature",
        translation_key="outlet_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda s: s.outlet_temp_c,
    ),
    DriEazSensorEntityDescription(
        key="outlet_humidity",
        translation_key="outlet_humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda s: s.outlet_rh,
    ),
    DriEazSensorEntityDescription(
        key="amps",
        translation_key="amps",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.amps,
    ),
    DriEazSensorEntityDescription(
        key="icon_state",
        translation_key="icon_state",
        device_class=SensorDeviceClass.ENUM,
        options=list(ICON_STATE_MAP.values()),
        value_fn=lambda s: (
            ICON_STATE_MAP.get(s.icon_state) if s.icon_state is not None else None
        ),
    ),
    DriEazSensorEntityDescription(
        key="humidistat_state",
        translation_key="humidistat_state",
        device_class=SensorDeviceClass.ENUM,
        options=list(HUMIDISTAT_STATE_MAP.values()),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: (
            HUMIDISTAT_STATE_MAP.get(s.states.humidistat_state)
            if s.states is not None
            else None
        ),
    ),
    DriEazSensorEntityDescription(
        key="job_hours",
        translation_key="job_hours",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.job_hours,
    ),
    DriEazSensorEntityDescription(
        key="life_hours",
        translation_key="life_hours",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.life_hours,
    ),
    DriEazSensorEntityDescription(
        key="filter_clean_hours",
        translation_key="filter_clean_hours",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.filter_clean_hours,
    ),
    DriEazSensorEntityDescription(
        key="coil_clean_hours",
        translation_key="coil_clean_hours",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.coil_clean_hours,
    ),
    DriEazSensorEntityDescription(
        key="purge_countdown",
        translation_key="purge_countdown",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.purge_countdown,
    ),
    DriEazSensorEntityDescription(
        key="icon_countdown",
        translation_key="icon_countdown",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.icon_countdown,
    ),
    DriEazSensorEntityDescription(
        key="ble_app_state",
        translation_key="ble_app_state",
        device_class=SensorDeviceClass.ENUM,
        options=list(BLE_APP_STATE_MAP.values()),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: (
            BLE_APP_STATE_MAP.get(s.states.ble_app_state)
            if s.states is not None
            else None
        ),
    ),
    DriEazSensorEntityDescription(
        key="power_type",
        translation_key="power_type",
        device_class=SensorDeviceClass.ENUM,
        options=list(POWER_TYPE_MAP.values()),
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda s: (
            POWER_TYPE_MAP.get(s.power_type) if s.power_type is not None else None
        ),
    ),
    DriEazSensorEntityDescription(
        key="rssi",
        translation_key="rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        coordinator_value_fn=lambda c: (
            c.last_service_info.rssi if c.last_service_info is not None else None
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DriEazConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Dri-Eaz sensor entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        DriEazSensor(coordinator, description) for description in SENSORS
    )


class DriEazSensor(DriEazEntity, SensorEntity):
    """Sensor entity for a Dri-Eaz dehumidifier."""

    def __init__(
        self,
        coordinator: DriEazCoordinator,
        description: DriEazSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._description = description
        self._update_attrs()

    def _update_attrs(self) -> None:
        if self._description.coordinator_value_fn is not None:
            self._attr_native_value = self._description.coordinator_value_fn(
                self.coordinator
            )
            return
        self._attr_native_value = (
            self._description.value_fn(self.coordinator.data)
            if self.coordinator.data is not None
            and self._description.value_fn is not None
            else None
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self._update_attrs()
        super()._handle_coordinator_update()
