"""Button platform for the UnipolMove integration."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import UnipolMoveConfigEntry
from .coordinator import UnipolMoveDataUpdateCoordinator
from .entity import UnipolMoveEntity

REFRESH_BUTTON_DESCRIPTION = ButtonEntityDescription(
    key="refresh_data",
    translation_key="refresh_data",
    icon="mdi:refresh",
)


class UnipolMoveRefreshButtonEntity(UnipolMoveEntity, ButtonEntity):
    """Button entity to trigger an immediate refresh from UnipolMove."""

    entity_description = REFRESH_BUTTON_DESCRIPTION

    def __init__(self, coordinator: UnipolMoveDataUpdateCoordinator) -> None:
        """Initialize the refresh button."""
        super().__init__(coordinator, "refresh_data")

    async def async_press(self) -> None:
        """Trigger an immediate coordinator data refresh."""
        await self.coordinator.async_request_refresh()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UnipolMoveConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up UnipolMove button entities from a config entry."""
    async_add_entities([UnipolMoveRefreshButtonEntity(entry.runtime_data)])
