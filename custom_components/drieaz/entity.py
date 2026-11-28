"""Base entity class for Dri-Eaz."""

from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import DriEazCoordinator


class DriEazEntity(CoordinatorEntity[DriEazCoordinator]):
    """Base class for all Dri-Eaz entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DriEazCoordinator, key: str) -> None:
        """Initialize the Dri-Eaz entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_{key}"
        self._attr_device_info = coordinator.device_info
