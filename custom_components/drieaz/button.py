"""Button platform for Dri-Eaz dehumidifiers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DriEazConfigEntry
from .ble import DriEazClient
from .coordinator import DriEazCoordinator
from .entity import DriEazEntity


@dataclass(frozen=True, kw_only=True)
class DriEazButtonEntityDescription(ButtonEntityDescription):
    """Describes a Dri-Eaz button entity."""

    press_fn: Callable[[DriEazClient], Awaitable[None]]
    refresh_slow_counters: bool = False


async def _reset_job_hours_and_sync_clock(client: DriEazClient) -> None:
    """Reset job hours and sync RTC clock (matching Command Center Pro)."""
    await client.reset_job_hours()
    await client.write_time_data()


BUTTONS: tuple[DriEazButtonEntityDescription, ...] = (
    DriEazButtonEntityDescription(
        key="purge",
        translation_key="purge",
        press_fn=lambda client: client.toggle_purge(),
    ),
    DriEazButtonEntityDescription(
        key="reset_job_hours",
        translation_key="reset_job_hours",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        press_fn=_reset_job_hours_and_sync_clock,
        refresh_slow_counters=True,
    ),
    DriEazButtonEntityDescription(
        key="sync_clock",
        translation_key="sync_clock",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        press_fn=lambda client: client.write_time_data(),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DriEazConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Dri-Eaz button entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        DriEazButton(coordinator, description) for description in BUTTONS
    )


class DriEazButton(DriEazEntity, ButtonEntity):
    """Button entity for a Dri-Eaz dehumidifier."""

    def __init__(
        self,
        coordinator: DriEazCoordinator,
        description: DriEazButtonEntityDescription,
    ) -> None:
        """Initialize the button."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._description = description

    async def async_press(self) -> None:
        """Handle button press."""
        await self.coordinator.async_execute_command(
            self._description.press_fn,
            refresh_slow_counters=self._description.refresh_slow_counters,
        )
