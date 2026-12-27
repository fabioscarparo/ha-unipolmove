"""Sensor platform for the UnipolMove integration."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import UnipolMoveConfigEntry
from .const import CONTRACT_STATES, INVOICE_STATUSES
from .coordinator import UnipolMoveContractData, UnipolMoveDataUpdateCoordinator
from .entity import UnipolMoveEntity


@dataclass(frozen=True, kw_only=True)
class UnipolMoveSensorDescription(SensorEntityDescription):
    """Describe a UnipolMove sensor entity."""

    value_fn: Callable[[UnipolMoveContractData], Any]
    attrs_fn: Callable[[UnipolMoveContractData], dict[str, Any]] | None = None
    sections: tuple[str, ...] = ()


def _unbilled_total_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    return {
        "next_debit_date": data.next_debit_date.isoformat() if data.next_debit_date else None,
        "tolls_unbilled": data.unbilled_tolls,
        "mobility_unbilled": data.unbilled_mobility,
        "area_c_unbilled": data.unbilled_area_c,
        "parking_unbilled": data.unbilled_parking,
        "ferry_unbilled": data.unbilled_ferry,
        "subscription_fee": data.subscription_fee,
        "other_charges": data.other_charges,
        "administrative_credit": data.administrative_credit,
    }


def _unbilled_mobility_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    return {
        "area_c": data.unbilled_area_c,
        "parking": data.unbilled_parking,
        "ferry": data.unbilled_ferry,
    }


def _current_month_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    return {
        "transit_count": data.current_month_transits,
        "tolls": data.current_month_categories.get("toll", 0.0),
        "parking": data.current_month_categories.get("parking", 0.0),
        "area_c": data.current_month_categories.get("area_c", 0.0),
        "ferry": data.current_month_categories.get("ferry", 0.0),
        "other": data.current_month_categories.get("other", 0.0),
        "discounts_saved": data.current_month_discounts,
    }


def _yearly_spend_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    attrs: dict[str, Any] = {
        "average_monthly_spend": data.average_monthly_spend,
        "total_transits": data.yearly_transits,
        "tolls_spend": data.yearly_categories.get("toll", 0.0),
        "parking_spend": data.yearly_categories.get("parking", 0.0),
        "area_c_spend": data.yearly_categories.get("area_c", 0.0),
        "ferry_spend": data.yearly_categories.get("ferry", 0.0),
        "other_spend": data.yearly_categories.get("other", 0.0),
        "discounts_saved": data.yearly_discounts,
        "monthly_history": data.monthly_history,
    }
    if len(data.devices) > 1 or len(data.monthly_history_by_vehicle) > 1:
        attrs["monthly_history_by_vehicle"] = data.monthly_history_by_vehicle
    return attrs


def _yearly_transits_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    return {
        "tolls_count": data.yearly_counts.get("toll", 0),
        "parking_count": data.yearly_counts.get("parking", 0),
        "area_c_count": data.yearly_counts.get("area_c", 0),
        "ferry_count": data.yearly_counts.get("ferry", 0),
        "other_count": data.yearly_counts.get("other", 0),
        "foreign_count": data.yearly_foreign_transits,
    }


_MAX_RECENT_MOVEMENTS = 50
_MAX_RECENT_MOVEMENTS_BYTES = 10_000
_MAX_ANOMALIES_BYTES = 8_000
_MAX_INVOICES_BYTES = 10_000
_MAX_UNPAID_INVOICES_BYTES = 6_000
_MAX_TICKETS_BYTES = 4_000


def _compact_movement(mov: dict[str, Any]) -> dict[str, Any]:
    """Return a lean movement entry for list attributes to keep state payloads small."""
    item: dict[str, Any] = {
        "date": mov.get("date"),
        "route": mov.get("route"),
        "category": mov.get("category"),
        "amount": mov.get("amount"),
        "status": mov.get("status"),
    }
    if mov.get("time"):
        item["time"] = mov["time"]
    if mov.get("license_plate"):
        item["license_plate"] = mov["license_plate"]
    if mov.get("device_code"):
        item["device_code"] = mov["device_code"]
    if mov.get("discount_amount"):
        item["discount_amount"] = mov["discount_amount"]
    if mov.get("invoice_number"):
        item["invoice_number"] = mov["invoice_number"]
    if mov.get("anomaly_status"):
        item["anomaly_status"] = mov["anomaly_status"]
    return item


def _cap_items_by_bytes(items: list[dict[str, Any]], max_bytes: int) -> list[dict[str, Any]]:
    """Keep as many leading items as fit within a strict UTF-8 JSON byte budget."""
    kept: list[dict[str, Any]] = []
    used = 2  # JSON array brackets "[]"
    for item in items:
        encoded_len = len(
            json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        )
        extra = encoded_len + (1 if kept else 0)
        if kept and used + extra > max_bytes:
            break
        kept.append(item)
        used += extra
    return kept


def _last_movement_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    mov = data.latest_movement or {}
    compact_recent = [_compact_movement(m) for m in data.movements[:_MAX_RECENT_MOVEMENTS]]
    return {
        "date": mov.get("date"),
        "time": mov.get("time"),
        "route": mov.get("route"),
        "entry_station": mov.get("entry_station"),
        "exit_station": mov.get("exit_station"),
        "category": mov.get("category"),
        "description": mov.get("description"),
        "original_amount": mov.get("original_amount"),
        "discount_amount": mov.get("discount_amount"),
        "discounts": mov.get("discounts") or [],
        "status": mov.get("status"),
        "license_plate": mov.get("license_plate"),
        "device_code": mov.get("device_code"),
        "country_code": mov.get("country_code"),
        "is_foreign": mov.get("is_foreign"),
        "invoice_number": mov.get("invoice_number"),
        "recent_movements": _cap_items_by_bytes(
            compact_recent, _MAX_RECENT_MOVEMENTS_BYTES
        ),
    }


def _last_route_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    mov = data.latest_movement or {}
    return {
        "date": mov.get("date"),
        "time": mov.get("time"),
        "amount": mov.get("amount"),
        "license_plate": mov.get("license_plate"),
        "category": mov.get("category"),
        "status": mov.get("status"),
    }


def _anomalies_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    compact_anomalies = [_compact_movement(m) for m in data.anomalies[:25]]
    return {
        "anomalies": _cap_items_by_bytes(compact_anomalies, _MAX_ANOMALIES_BYTES),
    }


def _last_invoice_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    inv = data.latest_invoice or {}
    return {
        "invoice_number": inv.get("invoice_number"),
        "document_id": inv.get("document_id"),
        "invoice_date": inv.get("invoice_date"),
        "status": inv.get("status"),
        "document_type": inv.get("document_type"),
        "merchant_name": inv.get("merchant_name"),
        "country": inv.get("country"),
        "refund_amount": inv.get("refund_amount"),
        "pdf_ready": inv.get("pdf_ready"),
        "invoices_history": _cap_items_by_bytes(data.invoices[:36], _MAX_INVOICES_BYTES),
    }


def _unpaid_balance_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    return {
        "unpaid_count": len(data.unpaid_invoices),
        "payment_error_count": sum(
            1 for inv in data.unpaid_invoices if inv.get("status") == "payment_error"
        ),
        "card_unpaid": data.card_unpaid,
        "unpaid_invoices": _cap_items_by_bytes(
            data.unpaid_invoices[:20], _MAX_UNPAID_INVOICES_BYTES
        ),
    }


def _active_plan_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    return {
        "contract_id": data.contract_id,
        "contract_status": data.contract_status,
        "package_type": data.package_type,
        "package_price": data.package_price,
        "european_enabled": data.european_enabled,
        "mixed_use_active": data.mixed_use_active,
        "payment_method": data.payment_method,
        "card_brand": data.card_brand,
        "card_pan_masked": data.card_pan_masked,
        "card_expiry": data.card_expiry,
        "card_expiring": data.card_expiring,
        "card_expired": data.card_expired,
        "card_unpaid": data.card_unpaid,
        "active_devices_count": data.active_devices_count,
        "total_devices_count": len(data.devices),
        "devices": data.devices,
        "active_services": data.active_services,
        "open_support_tickets": data.open_tickets_count,
        "support_tickets": _cap_items_by_bytes(data.support_tickets[:10], 3_000),
        "unavailable_sections": data.unavailable_sections,
        "last_sync_utc": data.last_sync_utc,
    }


def _support_tickets_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    open_list = [t for t in data.support_tickets if t.get("is_open")]
    return {
        "total_tickets": len(data.support_tickets),
        "missing_docs_count": sum(
            1 for t in open_list if t.get("status") == "missing_docs"
        ),
        "open_tickets": _cap_items_by_bytes(open_list[:15], _MAX_TICKETS_BYTES),
        "recent_tickets": _cap_items_by_bytes(
            data.support_tickets[:20], _MAX_TICKETS_BYTES
        ),
    }


def _active_devices_attrs(data: UnipolMoveContractData) -> dict[str, Any]:
    return {
        "total_devices": len(data.devices),
        "license_plates": [
            d["license_plate"] for d in data.devices if d.get("license_plate")
        ],
        "devices": data.devices,
    }


SENSOR_DESCRIPTIONS: tuple[UnipolMoveSensorDescription, ...] = (
    # --- Current Accrued Balance ---
    UnipolMoveSensorDescription(
        key="unbilled_total",
        translation_key="unbilled_total",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        icon="mdi:cash-clock",
        value_fn=lambda d: d.unbilled_total,
        sections=("costs",),
        attrs_fn=_unbilled_total_attrs,
    ),
    UnipolMoveSensorDescription(
        key="unbilled_tolls",
        translation_key="unbilled_tolls",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        icon="mdi:highway",
        value_fn=lambda d: d.unbilled_tolls,
        sections=("costs",),
    ),
    UnipolMoveSensorDescription(
        key="unbilled_mobility",
        translation_key="unbilled_mobility",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        icon="mdi:parking",
        value_fn=lambda d: d.unbilled_mobility,
        sections=("costs",),
        attrs_fn=_unbilled_mobility_attrs,
    ),
    UnipolMoveSensorDescription(
        key="subscription_fee",
        translation_key="subscription_fee",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        icon="mdi:calendar-month-outline",
        value_fn=lambda d: d.subscription_fee,
    ),
    UnipolMoveSensorDescription(
        key="administrative_credit",
        translation_key="administrative_credit",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:wallet-outline",
        value_fn=lambda d: d.administrative_credit,
    ),
    UnipolMoveSensorDescription(
        key="next_debit_date",
        translation_key="next_debit_date",
        device_class=SensorDeviceClass.DATE,
        icon="mdi:calendar-clock",
        value_fn=lambda d: d.next_debit_date,
    ),
    # --- Spend & Transit History ---
    UnipolMoveSensorDescription(
        key="current_month_spend",
        translation_key="current_month_spend",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        icon="mdi:currency-eur",
        value_fn=lambda d: d.current_month_spend,
        sections=("movements",),
        attrs_fn=_current_month_attrs,
    ),
    UnipolMoveSensorDescription(
        key="yearly_spend",
        translation_key="yearly_spend",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        icon="mdi:chart-bar",
        value_fn=lambda d: d.yearly_spend,
        sections=("movements",),
        attrs_fn=_yearly_spend_attrs,
    ),
    UnipolMoveSensorDescription(
        key="average_monthly_spend",
        translation_key="average_monthly_spend",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        icon="mdi:chart-line",
        value_fn=lambda d: d.average_monthly_spend,
        sections=("movements",),
    ),
    UnipolMoveSensorDescription(
        key="monthly_transits",
        translation_key="monthly_transits",
        state_class=SensorStateClass.TOTAL,
        icon="mdi:counter",
        value_fn=lambda d: d.current_month_transits,
        sections=("movements",),
    ),
    UnipolMoveSensorDescription(
        key="yearly_transits",
        translation_key="yearly_transits",
        state_class=SensorStateClass.TOTAL,
        icon="mdi:map-marker-distance",
        value_fn=lambda d: d.yearly_transits,
        sections=("movements",),
        attrs_fn=_yearly_transits_attrs,
    ),
    UnipolMoveSensorDescription(
        key="last_movement_amount",
        translation_key="last_movement_amount",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        icon="mdi:road-variant",
        value_fn=lambda d: d.latest_movement.get("amount") if d.latest_movement else None,
        sections=("movements",),
        attrs_fn=_last_movement_attrs,
    ),
    UnipolMoveSensorDescription(
        key="last_movement_route",
        translation_key="last_movement_route",
        icon="mdi:sign-direction",
        value_fn=lambda d: d.latest_movement.get("route") if d.latest_movement else None,
        sections=("movements",),
        attrs_fn=_last_route_attrs,
    ),
    UnipolMoveSensorDescription(
        key="last_movement_date",
        translation_key="last_movement_date",
        device_class=SensorDeviceClass.DATE,
        icon="mdi:calendar-today",
        value_fn=lambda d: d.latest_movement.get("date") if d.latest_movement else None,
        sections=("movements",),
    ),
    UnipolMoveSensorDescription(
        key="anomaly_movements_count",
        translation_key="anomaly_movements_count",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:alert-outline",
        value_fn=lambda d: len(d.anomalies),
        sections=("anomalies",),
        attrs_fn=_anomalies_attrs,
    ),
    # --- Invoices ---
    UnipolMoveSensorDescription(
        key="last_invoice_amount",
        translation_key="last_invoice_amount",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        icon="mdi:receipt-text-outline",
        value_fn=lambda d: d.latest_invoice.get("amount") if d.latest_invoice else None,
        sections=("invoices",),
        attrs_fn=_last_invoice_attrs,
    ),
    UnipolMoveSensorDescription(
        key="last_invoice_status",
        translation_key="last_invoice_status",
        device_class=SensorDeviceClass.ENUM,
        options=INVOICE_STATUSES,
        icon="mdi:receipt-text-check",
        value_fn=lambda d: d.latest_invoice.get("status") if d.latest_invoice else None,
        sections=("invoices",),
    ),
    UnipolMoveSensorDescription(
        key="unpaid_balance",
        translation_key="unpaid_balance",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="€",
        suggested_display_precision=2,
        icon="mdi:cash-remove",
        value_fn=lambda d: d.unpaid_balance,
        sections=("invoices",),
        attrs_fn=_unpaid_balance_attrs,
    ),
    UnipolMoveSensorDescription(
        key="invoice_count",
        translation_key="invoice_count",
        state_class=SensorStateClass.TOTAL,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:file-document-multiple-outline",
        value_fn=lambda d: len(d.invoices),
        sections=("invoices",),
    ),
    # --- Contract & Devices ---
    UnipolMoveSensorDescription(
        key="contract_status",
        translation_key="contract_status",
        device_class=SensorDeviceClass.ENUM,
        options=CONTRACT_STATES,
        icon="mdi:check-decagram-outline",
        value_fn=lambda d: d.contract_status,
    ),
    UnipolMoveSensorDescription(
        key="active_plan",
        translation_key="active_plan",
        icon="mdi:file-certificate-outline",
        value_fn=lambda d: d.plan_name,
        attrs_fn=_active_plan_attrs,
    ),
    UnipolMoveSensorDescription(
        key="active_devices",
        translation_key="active_devices",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:car-multiple",
        value_fn=lambda d: d.active_devices_count,
        attrs_fn=_active_devices_attrs,
    ),
    UnipolMoveSensorDescription(
        key="open_support_tickets",
        translation_key="open_support_tickets",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:lifebuoy",
        value_fn=lambda d: d.open_tickets_count,
        sections=("tickets",),
        attrs_fn=_support_tickets_attrs,
    ),
)


class UnipolMoveSensorEntity(UnipolMoveEntity, SensorEntity):
    """Representation of a UnipolMove sensor."""

    entity_description: UnipolMoveSensorDescription
    _unrecorded_attributes = frozenset(
        {
            "recent_movements",
            "anomalies",
            "invoices_history",
            "unpaid_invoices",
            "monthly_history",
            "monthly_history_by_vehicle",
            "devices",
            "active_services",
            "support_tickets",
            "open_tickets",
            "recent_tickets",
        }
    )

    def __init__(
        self,
        coordinator: UnipolMoveDataUpdateCoordinator,
        description: UnipolMoveSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.translation_key or description.key)
        self.entity_description = description
        self._required_sections = description.sections

    @property
    def native_value(self) -> Any:
        """Return the current sensor state."""
        data = self.contract
        if data is None:
            return None
        val = self.entity_description.value_fn(data)
        if self.entity_description.device_class == SensorDeviceClass.DATE and isinstance(val, str):
            try:
                return date.fromisoformat(val[:10])
            except ValueError:
                return None
        return val

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return rich attributes for automations and the Lovelace card."""
        if not self.entity_description.attrs_fn:
            return None
        data = self.contract
        if data is None:
            return None
        return self.entity_description.attrs_fn(data)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UnipolMoveConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up UnipolMove sensor entities from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        UnipolMoveSensorEntity(coordinator, desc) for desc in SENSOR_DESCRIPTIONS
    )
