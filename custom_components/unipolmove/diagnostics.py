"""Diagnostics for UnipolMove bug reports.

Safe to attach to a public GitHub issue: credentials, emails, names, addresses,
fiscal codes, and IBANs are redacted; contract IDs, OBU serials, license
plates, invoice numbers, and document IDs are consistently anonymized as
CONTRACT_1, DEVICE_1, PLATE_1, INVOICE_1, DOC_1...
"""

from __future__ import annotations

import re
from dataclasses import asdict
from datetime import date
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import CONF_CONTRACT_ID, DOMAIN

TO_REDACT = {
    CONF_USERNAME,
    CONF_PASSWORD,
    "email",
    "holder_name",
    "codiceFiscale",
    "partitaIva",
    "iban",
    "pan",
    "tokenCarta",
    "encryptedCodiceDispositivo",
    "cellulare",
    "phone",
    "address",
    "raw_movements",
}


def _add_replacement(replacements: dict[str, str], code: Any, label: str) -> None:
    if not code:
        return
    text = str(code).strip()
    if not text or len(text) < 3:
        return
    replacements.setdefault(text, label)
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    if slug and slug != text and len(slug) >= 3:
        replacements.setdefault(slug, label.lower())


def _serialize(value: Any) -> Any:
    """Convert dates and nested structures into JSON-safe values."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _serialize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serialize(v) for v in value]
    return value


def _anonymize(value: Any, pairs: list[tuple[str, str]]) -> Any:
    """Replace sensitive identifiers in both keys and string values, longest first."""
    if isinstance(value, dict):
        return {_anonymize(k, pairs): _anonymize(v, pairs) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_anonymize(v, pairs) for v in value]
    if isinstance(value, str):
        for secret, placeholder in pairs:
            value = value.replace(secret, placeholder)
    return value


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return anonymized diagnostics for a UnipolMove config entry."""
    integration = await async_get_integration(hass, DOMAIN)
    coordinator = getattr(entry, "runtime_data", None)

    diagnostics: dict[str, Any] = {
        "integration_version": str(integration.version),
        "home_assistant_version": HA_VERSION,
        "language": hass.config.language,
        "time_zone": hass.config.time_zone,
        "entry": {
            "state": entry.state.value,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
    }

    replacements: dict[str, str] = {}
    if username := entry.data.get(CONF_USERNAME):
        _add_replacement(replacements, username, "EMAIL")
    if contract_id := entry.data.get(CONF_CONTRACT_ID):
        _add_replacement(replacements, contract_id, "CONTRACT_1")

    if coordinator is not None and coordinator.data is not None:
        data = coordinator.data
        _add_replacement(replacements, data.contract_id, "CONTRACT_1")
        if data.holder_name and data.holder_name != "UnipolMove":
            _add_replacement(replacements, data.holder_name, "HOLDER_1")

        for idx, dev in enumerate(data.devices, start=1):
            _add_replacement(replacements, dev.get("code"), f"DEVICE_{idx}")
            _add_replacement(replacements, dev.get("license_plate"), f"PLATE_{idx}")

        plate_counter = len(data.devices) + 1
        dev_counter = len(data.devices) + 1
        for mov in data.movements:
            if (plate := mov.get("license_plate")) and str(plate) not in replacements:
                _add_replacement(replacements, plate, f"PLATE_{plate_counter}")
                plate_counter += 1
            if (dcode := mov.get("device_code")) and str(dcode) not in replacements:
                _add_replacement(replacements, dcode, f"DEVICE_{dev_counter}")
                dev_counter += 1

        for veh_key in data.monthly_history_by_vehicle:
            if veh_key and str(veh_key) not in replacements:
                _add_replacement(replacements, veh_key, f"PLATE_{plate_counter}")
                plate_counter += 1

        inv_counter = 1
        doc_counter = 1
        for inv in data.invoices:
            if (num := inv.get("invoice_number")) and str(num) not in replacements:
                _add_replacement(replacements, num, f"INVOICE_{inv_counter}")
                inv_counter += 1
            if (did := inv.get("document_id")) and str(did) not in replacements:
                _add_replacement(replacements, did, f"DOC_{doc_counter}")
                doc_counter += 1

        ticket_counter = 1
        for ticket in data.support_tickets:
            if (tnum := ticket.get("ticket_number")) and str(tnum) not in replacements:
                _add_replacement(replacements, tnum, f"TICKET_{ticket_counter}")
                ticket_counter += 1
            if (plate := ticket.get("license_plate")) and str(plate) not in replacements:
                _add_replacement(replacements, plate, f"PLATE_{plate_counter}")
                plate_counter += 1
            if (dcode := ticket.get("device_code")) and str(dcode) not in replacements:
                _add_replacement(replacements, dcode, f"DEVICE_{dev_counter}")
                dev_counter += 1

        snapshot = asdict(data)
        snapshot.pop("raw_movements", None)
        snapshot = async_redact_data(snapshot, TO_REDACT)
        diagnostics["coordinator"] = {
            "last_update_success": coordinator.last_update_success,
            "update_interval": str(coordinator.update_interval),
            "data": _serialize(snapshot),
        }

    pairs = sorted(replacements.items(), key=lambda item: len(item[0]), reverse=True)
    return _anonymize(diagnostics, pairs)
