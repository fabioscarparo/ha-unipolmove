"""Base entity for the UnipolMove integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PORTAL_URL
from .coordinator import UnipolMoveContractData, UnipolMoveDataUpdateCoordinator


class UnipolMoveEntity(CoordinatorEntity[UnipolMoveDataUpdateCoordinator]):
    """Base entity linked to a UnipolMove toll contract device."""

    _attr_has_entity_name = True
    # Optional API sections this entity cannot be trusted without
    _required_sections: tuple[str, ...] = ()

    def __init__(
        self,
        coordinator: UnipolMoveDataUpdateCoordinator,
        translation_key: str,
    ) -> None:
        """Initialize the UnipolMove entity."""
        super().__init__(coordinator)
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{coordinator.contract_id}_{translation_key}"

    @property
    def contract(self) -> UnipolMoveContractData | None:
        """Return the latest contract snapshot from the coordinator."""
        return self.coordinator.data

    @property
    def available(self) -> bool:
        """Return True if the coordinator succeeded and contract data exists."""
        return (
            super().available
            and self.contract is not None
            and not self._missing_sections
        )

    @property
    def _missing_sections(self) -> bool:
        """Return True if the last update failed to fetch data this entity needs."""
        data = self.contract
        return data is not None and any(
            section in data.unavailable_sections for section in self._required_sections
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return Home Assistant device metadata for this contract."""
        data = self.contract
        model = data.plan_name if data and data.plan_name else "Electronic Toll Contract"
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.contract_id)},
            manufacturer="UnipolMove",
            model=model,
            model_id="toll_contract",
            name=f"UnipolMove ({self.coordinator.contract_id})",
            configuration_url=PORTAL_URL,
        )
