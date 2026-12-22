"""Binary sensor platform for the UnipolMove integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import UnipolMoveConfigEntry
from .coordinator import UnipolMoveContractData, UnipolMoveDataUpdateCoordinator
from .entity import UnipolMoveEntity


@dataclass(frozen=True, kw_only=True)
class UnipolMoveBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a UnipolMove binary sensor entity."""

    is_on_fn: Callable[[UnipolMoveContractData], bool | None]
    sections: tuple[str, ...] = ()


BINARY_SENSOR_DESCRIPTIONS: tuple[UnipolMoveBinarySensorDescription, ...] = (
    UnipolMoveBinarySensorDescription(
        key="anomaly_movements",
        translation_key="anomaly_movements",
        device_class=BinarySensorDeviceClass.PROBLEM,
        icon="mdi:alert-outline",
        is_on_fn=lambda d: len(d.anomalies) > 0,
        sections=("anomalies",),
    ),
    UnipolMoveBinarySensorDescription(
        key="unpaid_invoices",
        translation_key="unpaid_invoices",
        device_class=BinarySensorDeviceClass.PROBLEM,
        icon="mdi:receipt-text-clock-outline",
        is_on_fn=lambda d: len(d.unpaid_invoices) > 0 or d.card_unpaid,
        sections=("invoices", "card_alerts"),
    ),
    UnipolMoveBinarySensorDescription(
        key="payment_card_expiring",
        translation_key="payment_card_expiring",
        device_class=BinarySensorDeviceClass.PROBLEM,
        icon="mdi:credit-card-clock-outline",
        is_on_fn=lambda d: d.card_expiring,
        sections=("card_alerts",),
    ),
    UnipolMoveBinarySensorDescription(
        key="european_toll",
        translation_key="european_toll",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:earth",
        is_on_fn=lambda d: d.european_enabled,
    ),
    UnipolMoveBinarySensorDescription(
        key="direct_debit_active",
        translation_key="direct_debit_active",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:bank-check",
        is_on_fn=lambda d: d.payment_method == "sdd",
    ),
)


class UnipolMoveBinarySensorEntity(UnipolMoveEntity, BinarySensorEntity):
    """Representation of a UnipolMove binary sensor."""

    entity_description: UnipolMoveBinarySensorDescription

    def __init__(
        self,
        coordinator: UnipolMoveDataUpdateCoordinator,
        description: UnipolMoveBinarySensorDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, description.translation_key or description.key)
        self.entity_description = description
        self._required_sections = description.sections

    @property
    def _missing_sections(self) -> bool:
        """Keep a problem already found; only "no problem" needs complete data."""
        return super()._missing_sections and not self.is_on

    @property
    def is_on(self) -> bool | None:
        """Return True when the binary sensor condition holds."""
        data = self.contract
        if data is None:
            return None
        return self.entity_description.is_on_fn(data)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UnipolMoveConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up UnipolMove binary sensors from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        UnipolMoveBinarySensorEntity(coordinator, desc)
        for desc in BINARY_SENSOR_DESCRIPTIONS
    )
