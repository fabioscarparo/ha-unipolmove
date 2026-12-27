"""DataUpdateCoordinator and data aggregation for the UnipolMove integration."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field, fields
from datetime import UTC, date, datetime, timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    UnipolMoveApiClient,
    UnipolMoveApiError,
    UnipolMoveAuthError,
    UnipolMoveConnectionError,
)
from .const import (
    CONF_CONTRACT_ID,
    CONF_INVOICE_LIMIT,
    CONF_MOVEMENT_INTERVAL,
    CONF_SCAN_INTERVAL,
    DEFAULT_INVOICE_LIMIT,
    DEFAULT_MOVEMENT_INTERVAL,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

# Increase it when the content of a saved snapshot changes: older ones are then ignored
_STORAGE_VERSION = 1

# Delay before repeating a failed or incomplete update, doubled every time. The maximum is
# for failed updates: incomplete ones slow down to the configured interval
_RETRY_INTERVAL = timedelta(seconds=30)
_MAX_RETRY_INTERVAL = timedelta(minutes=10)

_ITALIAN_MONTHS = {
    "gennaio": 1,
    "febbraio": 2,
    "marzo": 3,
    "aprile": 4,
    "maggio": 5,
    "giugno": 6,
    "luglio": 7,
    "agosto": 8,
    "settembre": 9,
    "ottobre": 10,
    "novembre": 11,
    "dicembre": 12,
}


def parse_euro(value: Any) -> float | None:
    """Parse Italian or standard numeric euro strings/numbers into a float."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace("€", "").replace("\xa0", "").strip()
    if not text or text == "-":
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def parse_date_any(value: Any) -> date | None:
    """Parse ISO (YYYY-MM-DD...) or Italian (DD/MM/YYYY) date strings."""
    if not value:
        return None
    raw = str(value).strip()
    if not raw or raw == "-":
        return None
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
        try:
            return date.fromisoformat(raw[:10])
        except ValueError:
            return None
    if len(raw) >= 10 and raw[2] == "/" and raw[5] == "/":
        try:
            day = int(raw[0:2])
            month = int(raw[3:5])
            year = int(raw[6:10])
            return date(year, month, day)
        except ValueError:
            return None
    if "T" in raw:
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
        except ValueError:
            return None
    return None


def normalize_contract_status(raw: str | None) -> str:
    """Normalize UnipolMove contract state to Home Assistant enum values."""
    if not raw:
        return "unknown"
    val = str(raw).strip().upper()
    if val in ("ATTIVO", "ATTIVATO", "ACTIVE"):
        return "active"
    if "ATTIVAZ" in val or val == "IN_ATTIVAZIONE":
        return "activating"
    if "SOSP" in val:
        return "suspended"
    if "CESS" in val or "CHIUS" in val or "RECED" in val:
        return "ceased"
    return "unknown"


def normalize_device_status(raw: str | None, *, shipping: bool = False) -> str:
    """Normalize OBU transponder state."""
    val = str(raw or "").strip().upper()
    if val in ("ATTIVO", "ATTIVATO", "ACTIVE"):
        return "active"
    if val in ("SOSPESO", "SUSPENDED"):
        return "suspended"
    if val in ("IN_SOSPENSIONE", "IN SOSPENSIONE"):
        return "suspending"
    if val in ("DA_VALIDARE", "DA VALIDARE"):
        return "to_validate"
    if val in ("DA ATTIVARE", "DA_ATTIVARE"):
        return "to_activate"
    if val in ("CESSATO", "CEASED"):
        return "ceased"
    if shipping:
        return "shipping"
    return "active" if not val else val.lower().replace(" ", "_")


def normalize_invoice_status(raw: str | None) -> str:
    """Normalize UnipolMove invoice payment status."""
    val = str(raw or "").strip().upper()
    if val in ("ADDEBITATO", "ADDEBITATA", "PAGATA", "PAID"):
        return "paid"
    if val in ("ERRORE_PAGAMENTO", "ERRORE PAGAMENTO", "PAYMENT_ERROR"):
        return "payment_error"
    if val in ("KO", "NON_PAGATA", "NON PAGATA", "INSOLUTO", "UNPAID"):
        return "unpaid"
    return "to_debit"


def normalize_movement_status(mov: dict[str, Any]) -> str:
    """Normalize movement billing/anomaly status matching the portal Hh() helper."""
    anomaly = str(mov.get("statoAnomalia") or "").strip().upper()
    if anomaly == "IN VERIFICA":
        return "under_review"
    if anomaly == "DA VERIFICARE":
        return "to_verify"
    stato = str(mov.get("statoSaldo") or "").strip().upper()
    mapping = {
        "ADDEBITATO": "billed",
        "DA ADDEBITARE": "to_bill",
        "ELIMINATO": "removed",
        "RIMBORSATO": "refunded",
        "DA RIMBORSARE": "to_refund",
        "DA VERIFICARE": "to_verify",
        "ERRORE": "error",
    }
    return mapping.get(stato, "to_bill" if not stato else stato.lower().replace(" ", "_"))


def classify_movement_category(mov: dict[str, Any]) -> str:
    """Classify a UnipolMove movement into toll, parking, area_c, ferry, cashback, or other."""
    tip = str(mov.get("tipologia") or "").strip().upper()
    desc = str(mov.get("descrizioneMovimento") or "").strip().upper()
    combined = f"{tip} {desc}"

    if "CASHBACK" in tip:
        return "cashback"
    if "AREA_C" in combined or "AREA C" in combined or "ZTL" in combined:
        return "area_c"
    if "FERRY" in combined or "TRAGHETT" in combined or "NAVE" in combined:
        return "ferry"
    if "PARCHEGG" in combined or "PARKING" in combined or "STRISCE BLU" in combined:
        return "parking"
    if tip in ("PA", "PEDAGGIO", "TRANSITO", "") or "PEDAGGIO" in desc or "AUTOSTRAD" in desc:
        return "toll"
    if mov.get("inizioTratta") or mov.get("fineTratta"):
        return "toll"
    return "other"


def format_movement_route(mov: dict[str, Any]) -> str:
    """Build a concise route or facility label matching the portal get_route() helper."""
    start = str(mov.get("inizioTratta") or "").strip()
    end = str(mov.get("fineTratta") or "").strip()
    if start and end:
        return f"{start} - {end}"
    if start:
        return start
    if end:
        return end
    for key in ("nomeRotta", "nomeStruttura", "descrizioneMovimento"):
        val = str(mov.get(key) or "").strip()
        if val:
            return val
    return "-"


def mask_pan(pan: str | None) -> str | None:
    """Return a masked PAN keeping only the last 4 digits."""
    if not pan:
        return None
    clean = str(pan).strip()
    if len(clean) <= 4:
        return clean
    return f"**** {clean[-4:]}"


def sanitize_movement(mov: dict[str, Any]) -> dict[str, Any]:
    """Convert a raw UnipolMove movement into a clean, PII-free summary dict."""
    category = classify_movement_category(mov)
    tip = str(mov.get("tipologia") or "").strip().upper()
    if tip in ("CASHBACK", "CASHBACK_REFUND"):
        amount = parse_euro(mov.get("saldoAccredito"))
        original = amount
    else:
        amount = parse_euro(
            mov.get("saldo")
            if mov.get("saldo") is not None
            else mov.get("importoAddebitato")
        )
        original = parse_euro(mov.get("totaleNonScontato"))
        if amount is None:
            amount = original

    discount_amount = (
        round(max(0.0, original - amount), 2)
        if original is not None and amount is not None and original > amount
        else 0.0
    )

    if tip == "FERRY":
        primary_date = parse_date_any(mov.get("dataIngresso")) or parse_date_any(
            mov.get("dataUscita")
        )
    else:
        primary_date = parse_date_any(mov.get("dataUscita")) or parse_date_any(
            mov.get("dataIngresso")
        )

    entry_time = str(mov.get("oraIngresso") or "").strip()
    exit_time = str(mov.get("oraUscita") or "").strip()
    if entry_time and exit_time:
        time_str = f"{entry_time} - {exit_time}"
    else:
        time_str = exit_time or entry_time or None

    country = str(mov.get("codicePaese") or "ITA").strip().upper()
    discounts_raw = mov.get("sconti")
    discounts = (
        [str(s).strip() for s in discounts_raw if s]
        if isinstance(discounts_raw, list)
        else []
    )

    return {
        "date": primary_date.isoformat() if primary_date else None,
        "entry_date": (
            d.isoformat() if (d := parse_date_any(mov.get("dataIngresso"))) else None
        ),
        "exit_date": (
            d.isoformat() if (d := parse_date_any(mov.get("dataUscita"))) else None
        ),
        "time": time_str,
        "route": format_movement_route(mov),
        "entry_station": str(mov.get("inizioTratta") or "").strip() or None,
        "exit_station": str(mov.get("fineTratta") or "").strip() or None,
        "category": category,
        "description": str(mov.get("descrizioneMovimento") or mov.get("tipologia") or "").strip()
        or None,
        "amount": round(amount, 2) if amount is not None else 0.0,
        "original_amount": round(original, 2) if original is not None else None,
        "discount_amount": discount_amount,
        "discounts": discounts,
        "status": normalize_movement_status(mov),
        "anomaly_status": str(mov.get("statoAnomalia") or "").strip() or None,
        "license_plate": str(mov.get("targa") or "").strip() or None,
        "device_code": str(mov.get("dispositivo") or "").strip() or None,
        "country_code": country,
        "is_foreign": country != "ITA",
        "invoice_number": str(mov.get("numeroFattura") or "").strip() or None,
    }


def _extract_invoice_item(item: dict[str, Any], *, fallback_year: int | None = None, fallback_month: int | None = None) -> dict[str, Any] | None:
    """Normalize one invoice object from either FNC or legacy UnipolMove responses."""
    if not isinstance(item, dict):
        return None
    inv_num = str(
        item.get("invoiceNumber")
        or item.get("numeroFattura")
        or item.get("id")
        or ""
    ).strip()
    doc_id = str(item.get("idDocumento") or item.get("documentId") or "").strip() or None
    inv_date = parse_date_any(
        item.get("invoiceDate")
        or item.get("dataEmissione")
        or item.get("paymentCollectDocDate")
        or item.get("dataFattura")
    )
    if inv_date is None and fallback_year and fallback_month:
        inv_date = date(fallback_year, fallback_month, 1)

    amount = parse_euro(
        item.get("invoiceAmount")
        if item.get("invoiceAmount") is not None
        else item.get("importo")
    )
    refund = parse_euro(item.get("refundAmount"))
    raw_status = item.get("paymentStatus") or item.get("stato") or item.get("statoFattura")
    doc_type = str(item.get("tipologia") or "FATTURA").strip().upper()
    status = normalize_invoice_status(raw_status)
    # Credit notes with KO status are not unpaid bills on the UnipolMove portal
    if doc_type == "NOTA DI CREDITO" and str(raw_status or "").strip().upper() == "KO":
        status = "paid"

    if not inv_num and amount is None and inv_date is None:
        return None

    return {
        "invoice_number": inv_num or (doc_id or "Invoice"),
        "document_id": doc_id,
        "invoice_date": inv_date.isoformat() if inv_date else None,
        "amount": round(amount, 2) if amount is not None else 0.0,
        "refund_amount": round(refund, 2) if refund is not None else None,
        "status": status,
        "document_type": doc_type,
        "merchant_name": str(item.get("merchantName") or "UnipolMove").strip(),
        "country": str(item.get("paese") or "Italia").strip(),
        "pdf_ready": bool(doc_id),
    }


def normalize_invoices(
    raw_invoices: dict[str, Any] | list[Any],
    ultima_fattura: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Flatten FNC hierarchical or legacy flat invoice payloads, newest first."""
    collected: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str | None]] = set()

    def _add(entry: dict[str, Any] | None) -> None:
        if not entry:
            return
        key = (str(entry["invoice_number"]), entry.get("invoice_date"))
        if key in seen_keys:
            return
        seen_keys.add(key)
        collected.append(entry)

    items_root: list[Any]
    if isinstance(raw_invoices, list):
        items_root = raw_invoices
    elif isinstance(raw_invoices, dict):
        items_root = list(
            raw_invoices.get("listaFatture")
            or raw_invoices.get("fatture")
            or raw_invoices.get("invoices")
            or []
        )
    else:
        items_root = []

    for node in items_root:
        if not isinstance(node, dict):
            continue
        # FNC hierarchical year -> month -> invoices + recapDoc
        if isinstance(node.get("fattureFNCAnnoList"), list):
            try:
                year_val = int(node.get("anno")) if node.get("anno") else None
            except (TypeError, ValueError):
                year_val = None
            for month_entry in node["fattureFNCAnnoList"]:
                if not isinstance(month_entry, dict):
                    continue
                month_name = str(month_entry.get("mese") or "").strip().lower()
                month_val = _ITALIAN_MONTHS.get(month_name)
                fnc_month = month_entry.get("fattureFNCMese") or {}
                if not isinstance(fnc_month, dict):
                    continue
                for inv in fnc_month.get("invoices") or []:
                    _add(
                        _extract_invoice_item(
                            inv, fallback_year=year_val, fallback_month=month_val
                        )
                    )
                recap = fnc_month.get("recapDoc")
                if isinstance(recap, dict):
                    for inv in recap.get("invoiceList") or []:
                        _add(
                            _extract_invoice_item(
                                inv, fallback_year=year_val, fallback_month=month_val
                            )
                        )
                    for doc in recap.get("paymentCollectDocList") or []:
                        if isinstance(doc, dict):
                            for sub in doc.get("invoiceList") or []:
                                _add(
                                    _extract_invoice_item(
                                        sub, fallback_year=year_val, fallback_month=month_val
                                    )
                                )
        else:
            _add(_extract_invoice_item(node))

    if not collected and isinstance(ultima_fattura, dict) and ultima_fattura:
        _add(_extract_invoice_item(ultima_fattura))

    collected.sort(
        key=lambda inv: (inv.get("invoice_date") or "", str(inv.get("invoice_number") or "")),
        reverse=True,
    )
    return collected


def _check_card_expiring(expiry_str: str | None, ref_today: date) -> tuple[bool, bool]:
    """Return (is_expiring_soon, is_expired) from MM/YY or MM/YYYY card expiry string."""
    if not expiry_str or "/" not in str(expiry_str):
        return False, False
    parts = str(expiry_str).strip().split("/")
    if len(parts) != 2:
        return False, False
    try:
        month = int(parts[0])
        year = int(parts[1])
        if year < 100:
            year += 2000
        if not (1 <= month <= 12):
            return False, False
    except ValueError:
        return False, False

    if year < ref_today.year or (year == ref_today.year and month < ref_today.month):
        return True, True
    months_ahead = (year - ref_today.year) * 12 + (month - ref_today.month)
    return months_ahead <= 1, False


def normalize_ticket_status(raw: str | None) -> tuple[str, bool]:
    """Normalize a UnipolMove support ticket state into (status, is_open)."""
    val = str(raw or "").strip().upper()
    mapping: dict[str, tuple[str, bool]] = {
        "APERTO": ("open", True),
        "IN_LAVORAZIONE": ("in_progress", True),
        "IN LAVORAZIONE": ("in_progress", True),
        "DOCUMENTAZIONE_MANCANTE": ("missing_docs", True),
        "DOCUMENTAZIONE MANCANTE": ("missing_docs", True),
        "MODIFICA": ("pending_update", True),
        "CHIUSO_ESITO_POSITIVO": ("closed_resolved", False),
        "CHIUSO_ESITO_NEGATIVO": ("closed_rejected", False),
        "CHIUSO": ("closed", False),
        "SCADUTO": ("expired", False),
    }
    if val in mapping:
        return mapping[val]
    if "CHIUS" in val or "SCAD" in val:
        return ("closed", False)
    return ("open" if val else "unknown", bool(val))


def sanitize_ticket(ticket: dict[str, Any]) -> dict[str, Any]:
    """Convert a raw support ticket into a clean, PII-free summary dict."""
    status, is_open = normalize_ticket_status(ticket.get("stato"))
    t_date = parse_date_any(ticket.get("dataSegnalazione") or ticket.get("dataApertura"))
    return {
        "ticket_number": str(
            ticket.get("numTicket") or ticket.get("idSegnalazione") or ""
        ).strip()
        or None,
        "status": status,
        "is_open": is_open,
        "reason": str(
            ticket.get("motivazione") or ticket.get("oggettoRichiesta") or ""
        ).strip()
        or None,
        "date": t_date.isoformat() if t_date else None,
        "device_code": str(ticket.get("codiceDispositivo") or "").strip() or None,
        "license_plate": str(ticket.get("targa") or "").strip().upper() or None,
    }


def sanitize_tracking_steps(raw_steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize OBU shipment tracking steps from stepTracciamento."""
    steps: list[dict[str, Any]] = []
    for step in raw_steps:
        if not isinstance(step, dict):
            continue
        label = str(
            step.get("descrizione")
            or step.get("titolo")
            or step.get("stato")
            or ""
        ).strip()
        if not label:
            continue
        step_date = parse_date_any(step.get("data") or step.get("dataEvento"))
        steps.append(
            {
                "label": label,
                "date": step_date.isoformat() if step_date else None,
                "completed": bool(step.get("completato") or step.get("attivo") or step_date),
            }
        )
    return steps


_PLAN_CTA_PREFIX_RE = re.compile(
    r"^(?:scopri\s+(?:l['’]offerta|il\s+piano|la\s+promo(?:zione)?)|offerta)\s+",
    re.IGNORECASE,
)

_PLAN_CANONICAL_NAMES = {
    "base": "UnipolMove Base",
    "family": "UnipolMove Family",
    "pay per use": "UnipolMove Pay per Use",
    "payperuse": "UnipolMove Pay per Use",
    "europeo": "UnipolMove Europeo",
    "business": "UnipolMove Business",
}


def normalize_plan_name(
    config_title: Any,
    offer_name: Any,
    package_type: str | None,
) -> str:
    """Clean marketing CMS prefixes (such as 'Scopri l'offerta BASE') into a plan title."""
    for raw in (config_title, offer_name):
        text = str(raw or "").strip()
        if not text:
            continue
        cleaned = _PLAN_CTA_PREFIX_RE.sub("", text).strip()
        if not cleaned:
            continue
        key = " ".join(cleaned.lower().split())
        if key in _PLAN_CANONICAL_NAMES:
            return _PLAN_CANONICAL_NAMES[key]
        if cleaned.isupper():
            cleaned = cleaned.title()
        if not cleaned.lower().startswith("unipolmove"):
            return f"UnipolMove {cleaned}"
        return cleaned
    if package_type:
        key = " ".join(package_type.lower().split())
        if key in _PLAN_CANONICAL_NAMES:
            return _PLAN_CANONICAL_NAMES[key]
        return f"UnipolMove {package_type}"
    return "UnipolMove"


def build_contract_data(
    contract_id: str,
    details: dict[str, Any],
    profile: dict[str, Any],
    aggregate_costs: dict[str, Any],
    raw_movements: list[dict[str, Any]],
    raw_anomalies: list[dict[str, Any]],
    raw_invoices: dict[str, Any] | list[Any],
    raw_services: list[dict[str, Any]],
    unpaid_cards: list[dict[str, Any]],
    expired_cards: list[dict[str, Any]],
    *,
    raw_tickets: list[dict[str, Any]] | None = None,
    payment_cards: list[dict[str, Any]] | None = None,
    device_tracking: dict[str, list[dict[str, Any]]] | None = None,
    unavailable_sections: set[str] | None = None,
    today: date | None = None,
) -> UnipolMoveContractData:
    """Aggregate all UnipolMove API responses into a structured snapshot."""
    ref_today = today or datetime.now(UTC).date()

    # 1. Offer & contract metadata
    offer_sel = profile.get("offertaSelezionata") if isinstance(profile.get("offertaSelezionata"), dict) else {}
    offer_cfg = profile.get("configurazioneOfferta") if isinstance(profile.get("configurazioneOfferta"), dict) else {}
    package_type = str(offer_sel.get("tipoPacchetto") or "").strip() or None
    plan_title = normalize_plan_name(
        offer_cfg.get("titolo"),
        offer_sel.get("nomeOfferta"),
        package_type,
    )
    european_enabled = bool(package_type and "europe" in package_type.lower())
    mixed_use_active = bool(
        details.get("usoPromiscuoAttivo") or offer_sel.get("usoPromiscuoAttivo")
    )
    contract_status = normalize_contract_status(
        profile.get("statoContratto") or details.get("statoContratto")
    )
    package_price = parse_euro(offer_sel.get("prezzoPacchetto"))

    # Map extra service IDs to friendly titles from offertaSelezionata.serviziAggiuntivi
    service_titles: dict[str, str] = {}
    for srv in offer_sel.get("serviziAggiuntivi") or []:
        if isinstance(srv, dict) and srv.get("id") and srv.get("titolo"):
            service_titles[str(srv["id"])] = str(srv["titolo"]).strip()

    # 2. Payment method (redacting IBAN and PAN, keeping only method type & expiry)
    customer = profile.get("datiCliente") if isinstance(profile.get("datiCliente"), dict) else {}
    biz_customer = (
        profile.get("datiClienteBusiness")
        if isinstance(profile.get("datiClienteBusiness"), dict)
        else {}
    )
    holder_name = (
        str(biz_customer.get("denominazione") or "").strip()
        or f"{customer.get('nome') or ''} {customer.get('cognome') or ''}".strip()
        or "UnipolMove"
    )
    credit_card = customer.get("cartaDiCredito") if isinstance(customer.get("cartaDiCredito"), dict) else {}
    card_token = str(credit_card.get("tokenCarta") or "").strip()
    card_expiry = str(credit_card.get("dataScadenza") or "").strip() or None
    card_brand = str(credit_card.get("circuito") or credit_card.get("brand") or "").strip() or None
    card_pan_masked = mask_pan(
        credit_card.get("panMascherato")
        or credit_card.get("numeroCarta")
        or credit_card.get("pan")
    )
    if payment_cards:
        matched_card = next(
            (c for c in payment_cards if card_token and str(c.get("tokenCarta") or "").strip() == card_token),
            payment_cards[0] if len(payment_cards) == 1 else None,
        )
        if isinstance(matched_card, dict):
            if not card_brand:
                card_brand = (
                    str(matched_card.get("circuito") or matched_card.get("brand") or "").strip()
                    or None
                )
            if not card_pan_masked:
                card_pan_masked = mask_pan(
                    matched_card.get("panMascherato")
                    or matched_card.get("numeroCarta")
                    or matched_card.get("pan")
                )
            if not card_expiry:
                card_expiry = str(matched_card.get("dataScadenza") or "").strip() or None
    has_iban = bool(
        customer.get("pagamentoIban")
        or biz_customer.get("pagamentoIbanAziendale")
        or str(customer.get("metodoDiPagamento") or "").upper() in ("IBAN", "SDD", "SEPA")
    )
    payment_method = "credit_card" if (credit_card and not has_iban) else ("sdd" if has_iban else "unknown")

    card_unpaid = bool(
        card_token and any(c.get("tokenCarta") == card_token for c in unpaid_cards)
    ) or (bool(unpaid_cards) and payment_method == "credit_card")
    card_expiring_api = bool(
        card_token and any(c.get("tokenCarta") == card_token for c in expired_cards)
    )
    card_expiring_date, card_expired = _check_card_expiring(card_expiry, ref_today)
    card_expiring = card_expiring_api or card_expiring_date

    # 3. Unbilled accrued charges (costiAggregati + saldoDaAddebitare)
    tolls_unbilled = round(parse_euro(aggregate_costs.get("importoScontatoTransiti")) or 0.0, 2)
    area_c_unbilled = round(parse_euro(aggregate_costs.get("importoScontatoAreaC")) or 0.0, 2)
    parking_unbilled = round(parse_euro(aggregate_costs.get("importoScontatoParcheggi")) or 0.0, 2)
    parking_book_unbilled = round(
        parse_euro(aggregate_costs.get("importoScontatoPrenotazioneParcheggi")) or 0.0, 2
    )
    ferry_unbilled = round(parse_euro(aggregate_costs.get("importoScontatoTraghetti")) or 0.0, 2)
    mobility_unbilled = round(
        area_c_unbilled + parking_unbilled + parking_book_unbilled + ferry_unbilled, 2
    )
    movements_unbilled = round(tolls_unbilled + mobility_unbilled, 2)

    saldo_block = (
        details.get("saldoDaAddebitarePrivato")
        if mixed_use_active and isinstance(details.get("saldoDaAddebitarePrivato"), dict)
        else details.get("saldoDaAddebitare")
    )
    if not isinstance(saldo_block, dict):
        saldo_block = {}

    subscription_fee = round(
        (parse_euro(saldo_block.get("saldoAbbonamento")) or 0.0)
        + (parse_euro(saldo_block.get("canoneDispositivoPrincipale")) or 0.0)
        + (parse_euro(saldo_block.get("canoneDispositivoAggiuntivo")) or 0.0),
        2,
    )
    other_charges = round(
        (parse_euro(saldo_block.get("altreSpese")) or 0.0)
        + (parse_euro(saldo_block.get("costoAttivazione")) or 0.0)
        + (parse_euro(saldo_block.get("costoSpedizione")) or 0.0),
        2,
    )
    # Match portal updateCostNew(): sum subscription + other fees + aggregate movements
    computed_total = round(subscription_fee + other_charges + movements_unbilled, 2)
    reported_total = parse_euro(saldo_block.get("importoTotale"))
    unbilled_total = (
        computed_total
        if computed_total > 0 or reported_total is None
        else round(reported_total, 2)
    )

    next_debit_date = parse_date_any(saldo_block.get("dataAddebito"))
    admin_credit = round(
        parse_euro(
            details.get("creditoAmministrativoPrivato")
            if mixed_use_active and details.get("creditoAmministrativoPrivato") is not None
            else details.get("creditoAmministrativo")
        )
        or 0.0,
        2,
    )

    # 4. Movements normalization, monthly buckets, and per-device/vehicle attribution
    raw_devices = profile.get("dispositivi") or details.get("dispositivi") or []
    code_to_plate: dict[str, str] = {}
    for dev in raw_devices:
        if not isinstance(dev, dict):
            continue
        d_code = str(dev.get("codiceDispositivo") or "").strip()
        d_plate = str(dev.get("targa1") or dev.get("targa") or "").strip().upper()
        if d_code and d_plate:
            code_to_plate[d_code] = d_plate

    movements = [sanitize_movement(m) for m in raw_movements]
    movements.sort(
        key=lambda m: (m.get("date") or "", m.get("time") or ""),
        reverse=True,
    )

    # Anomalies waiting for user verification
    anomalies_raw_norm = [sanitize_movement(m) for m in raw_anomalies]
    anomalies = [
        m
        for m in anomalies_raw_norm
        if (m.get("anomaly_status") or "").upper() == "DA VERIFICARE"
        or m.get("status") == "to_verify"
    ]
    if not anomalies:
        anomalies = [m for m in movements if m.get("status") == "to_verify"]

    cutoff_12m = ref_today - timedelta(days=366)
    cur_ym = (ref_today.year, ref_today.month)

    month_spend = 0.0
    month_transits = 0
    month_cats: dict[str, float] = {"toll": 0.0, "parking": 0.0, "area_c": 0.0, "ferry": 0.0, "other": 0.0}
    month_discounts = 0.0

    yearly_spend = 0.0
    yearly_transits = 0
    yearly_cats: dict[str, float] = {"toll": 0.0, "parking": 0.0, "area_c": 0.0, "ferry": 0.0, "other": 0.0}
    yearly_counts: dict[str, int] = {"toll": 0, "parking": 0, "area_c": 0, "ferry": 0, "other": 0}
    yearly_foreign = 0
    yearly_discounts = 0.0

    # Monthly buckets keyed by (year, month), both contract-wide and per vehicle
    monthly_buckets: dict[tuple[int, int], dict[str, Any]] = {}
    vehicle_monthly_buckets: dict[str, dict[tuple[int, int], dict[str, Any]]] = {}
    device_spend: dict[str, float] = {}
    device_transits: dict[str, int] = {}

    def _new_month_bucket(yr: int, mo: int) -> dict[str, Any]:
        return {
            "year": yr,
            "month_num": mo,
            "toll": 0.0,
            "parking": 0.0,
            "area_c": 0.0,
            "ferry": 0.0,
            "other": 0.0,
            "total": 0.0,
            "transits": 0,
        }

    for mov in movements:
        d = parse_date_any(mov.get("date"))
        cat = mov["category"]
        amt = float(mov["amount"])
        if cat == "cashback":
            amt = -abs(amt)
        disc = float(mov.get("discount_amount") or 0.0)
        bucket_cat = cat if cat in month_cats else "other"

        raw_plate = str(mov.get("license_plate") or "").strip().upper()
        raw_code = str(mov.get("device_code") or "").strip()
        vehicle_key = raw_plate or code_to_plate.get(raw_code, "") or raw_code

        if d is not None:
            ym = (d.year, d.month)
            if ym not in monthly_buckets:
                monthly_buckets[ym] = _new_month_bucket(d.year, d.month)
            b = monthly_buckets[ym]
            if cat != "cashback":
                b[bucket_cat] = round(b[bucket_cat] + amt, 2)
                b["transits"] += 1
            b["total"] = round(b["total"] + amt, 2)

            if vehicle_key:
                v_map = vehicle_monthly_buckets.setdefault(vehicle_key, {})
                if ym not in v_map:
                    v_map[ym] = _new_month_bucket(d.year, d.month)
                vb = v_map[ym]
                if cat != "cashback":
                    vb[bucket_cat] = round(vb[bucket_cat] + amt, 2)
                    vb["transits"] += 1
                vb["total"] = round(vb["total"] + amt, 2)

            if ym == cur_ym:
                month_spend = round(month_spend + amt, 2)
                month_discounts = round(month_discounts + disc, 2)
                if cat != "cashback":
                    month_transits += 1
                    month_cats[bucket_cat] = round(month_cats[bucket_cat] + amt, 2)

            if d >= cutoff_12m:
                yearly_spend = round(yearly_spend + amt, 2)
                yearly_discounts = round(yearly_discounts + disc, 2)
                if cat != "cashback":
                    yearly_transits += 1
                    yearly_cats[bucket_cat] = round(yearly_cats[bucket_cat] + amt, 2)
                    yearly_counts[bucket_cat] += 1
                if mov.get("is_foreign"):
                    yearly_foreign += 1

                if vehicle_key:
                    device_spend[vehicle_key] = round(device_spend.get(vehicle_key, 0.0) + amt, 2)
                    if cat != "cashback":
                        device_transits[vehicle_key] = device_transits.get(vehicle_key, 0) + 1

    # Build chronological 12-month history (always filling trailing 12 months if we have data)
    monthly_history: list[dict[str, Any]] = []
    month_span: list[tuple[int, int]] = []
    if monthly_buckets:
        sorted_yms = sorted(monthly_buckets.keys())
        start_yr = ref_today.year
        start_mo = ref_today.month - 11
        while start_mo <= 0:
            start_mo += 12
            start_yr -= 1
        earliest = min(sorted_yms[0], (start_yr, start_mo))
        latest = max(sorted_yms[-1], cur_ym)
        y_cur, m_cur = earliest
        while (y_cur, m_cur) <= latest:
            month_span.append((y_cur, m_cur))
            m_cur += 1
            if m_cur > 12:
                m_cur = 1
                y_cur += 1
        month_span = month_span[-24:]
        monthly_history = [
            monthly_buckets.get(ym, _new_month_bucket(ym[0], ym[1]))
            for ym in month_span
        ]

    # Build per-vehicle monthly history (top 6 vehicles by 12m spend, last 12 months to stay well under HA 16 KB attribute limit)
    monthly_history_by_vehicle: dict[str, list[dict[str, Any]]] = {}
    if month_span and vehicle_monthly_buckets:
        vehicle_span = month_span[-12:]
        ranked_vehicles = sorted(
            vehicle_monthly_buckets.keys(),
            key=lambda vk: (device_spend.get(vk, 0.0), vk),
            reverse=True,
        )[:6]
        for vk in ranked_vehicles:
            v_map = vehicle_monthly_buckets[vk]
            monthly_history_by_vehicle[vk] = [
                v_map.get(ym, _new_month_bucket(ym[0], ym[1]))
                for ym in vehicle_span
            ]

    active_months_12m = sum(
        1
        for (yr, mo), bucket in monthly_buckets.items()
        if date(yr, mo, 1) >= date(cutoff_12m.year, cutoff_12m.month, 1)
        and (bucket["transits"] > 0 or bucket["total"] > 0)
    )
    average_monthly_spend = (
        round(yearly_spend / max(1, active_months_12m), 2)
        if active_months_12m > 0
        else 0.0
    )

    # 5. Devices (OBUs / transponders) & active services
    services_by_device: dict[str, list[str]] = {}
    active_services_summary: list[dict[str, Any]] = []
    for srv in raw_services:
        srv_type = str(srv.get("tipoServizio") or srv.get("nomeConvenzione") or "").strip()
        srv_state = str(srv.get("stato") or "").strip().upper()
        if not srv_type:
            continue
        is_active = srv_state in ("ATTIVO", "ACTIVE", "ATTIVATO", "")
        if is_active:
            active_services_summary.append(
                {
                    "service": srv_type,
                    "status": "active",
                    "plate": str(srv.get("targa") or "").strip() or None,
                    "device_code": str(srv.get("codiceOBU") or srv.get("codiceDispositivo") or "").strip()
                    or None,
                    "start_date": str(srv.get("dataInizio") or "").strip() or None,
                    "end_date": str(srv.get("dataFine") or "").strip() or None,
                }
            )
            key = str(srv.get("codiceOBU") or srv.get("codiceDispositivo") or srv.get("targa") or "")
            if key:
                services_by_device.setdefault(key, []).append(srv_type)

    devices: list[dict[str, Any]] = []
    for idx, dev in enumerate(raw_devices):
        if not isinstance(dev, dict):
            continue
        code = str(dev.get("codiceDispositivo") or "").strip()
        plate = str(dev.get("targa1") or dev.get("targa") or "").strip().upper() or None
        dev_name = (
            str(dev.get("nome") or "").strip()
            or (f"Vehicle {idx + 1}" if idx > 0 else "Primary Device")
        )
        vehicle_raw = str(dev.get("tipoVeicolo1") or dev.get("tipoVeicolo") or "AUTO").strip().upper()
        vehicle_type = "motorcycle" if "MOTO" in vehicle_raw else "car"
        status = normalize_device_status(
            dev.get("stato"), shipping=bool(dev.get("spedizioneInCorso"))
        )
        extra_srv_labels = []
        for s_item in dev.get("serviziAggiuntivi") or []:
            if isinstance(s_item, dict):
                sid = str(s_item.get("id") or "")
                label = service_titles.get(sid) or str(s_item.get("titolo") or "").strip()
                if label:
                    extra_srv_labels.append(label)

        convs = sorted(
            set(
                services_by_device.get(code, [])
                + (services_by_device.get(plate, []) if plate else [])
            )
        )
        v_key = plate or code
        spend_val = device_spend.get(v_key, 0.0) if v_key else 0.0
        transits_val = device_transits.get(v_key, 0) if v_key else 0
        tracking_steps = sanitize_tracking_steps(
            (device_tracking or {}).get(code, [])
        )
        latest_tracking = next(
            (s["label"] for s in reversed(tracking_steps) if s.get("completed")),
            tracking_steps[-1]["label"] if tracking_steps else None,
        )
        devices.append(
            {
                "name": dev_name,
                "code": code or None,
                "pan_masked": mask_pan(dev.get("pan")),
                "license_plate": plate,
                "vehicle_type": vehicle_type,
                "status": status,
                "device_type": str(dev.get("tipoDispositivo") or "OBU").strip(),
                "shipping_in_progress": bool(dev.get("spedizioneInCorso")),
                "shipment_status": latest_tracking,
                "shipment_tracking": tracking_steps,
                "extra_services": extra_srv_labels,
                "active_conventions": convs,
                "yearly_spend": round(spend_val, 2),
                "yearly_transits": transits_val,
            }
        )

    # 6. Support tickets normalization
    support_tickets = [
        sanitize_ticket(t)
        for t in (raw_tickets or [])
        if isinstance(t, dict)
    ]
    support_tickets.sort(
        key=lambda t: (t.get("is_open", False), t.get("date") or ""),
        reverse=True,
    )
    open_tickets_count = sum(1 for t in support_tickets if t.get("is_open"))

    # 7. Invoices normalization & open balance
    ultima = (
        details.get("ultimaFatturaPrivata")
        if mixed_use_active and isinstance(details.get("ultimaFatturaPrivata"), dict)
        else details.get("ultimaFattura")
    )
    invoices = normalize_invoices(raw_invoices, ultima if isinstance(ultima, dict) else None)
    latest_invoice = invoices[0] if invoices else None
    unpaid_invoices = [
        inv for inv in invoices if inv["status"] in ("unpaid", "payment_error")
    ]
    unpaid_balance = round(sum(float(inv["amount"]) for inv in unpaid_invoices), 2)

    return UnipolMoveContractData(
        contract_id=contract_id,
        holder_name=holder_name,
        contract_status=contract_status,
        plan_name=plan_title,
        package_type=package_type,
        package_price=package_price,
        european_enabled=european_enabled,
        mixed_use_active=mixed_use_active,
        payment_method=payment_method,
        card_brand=card_brand,
        card_pan_masked=card_pan_masked,
        card_expiry=card_expiry,
        card_expiring=card_expiring,
        card_expired=card_expired,
        card_unpaid=card_unpaid,
        unbilled_total=unbilled_total,
        unbilled_tolls=tolls_unbilled,
        unbilled_mobility=mobility_unbilled,
        unbilled_area_c=area_c_unbilled,
        unbilled_parking=round(parking_unbilled + parking_book_unbilled, 2),
        unbilled_ferry=ferry_unbilled,
        subscription_fee=subscription_fee,
        other_charges=other_charges,
        administrative_credit=admin_credit,
        next_debit_date=next_debit_date,
        current_month_spend=month_spend,
        current_month_transits=month_transits,
        current_month_categories=month_cats,
        current_month_discounts=month_discounts,
        yearly_spend=yearly_spend,
        average_monthly_spend=average_monthly_spend,
        yearly_transits=yearly_transits,
        yearly_categories=yearly_cats,
        yearly_counts=yearly_counts,
        yearly_foreign_transits=yearly_foreign,
        yearly_discounts=yearly_discounts,
        monthly_history=monthly_history,
        monthly_history_by_vehicle=monthly_history_by_vehicle,
        movements=movements,
        latest_movement=movements[0] if movements else None,
        anomalies=anomalies,
        devices=devices,
        active_devices_count=sum(1 for d in devices if d["status"] == "active"),
        active_services=active_services_summary,
        invoices=invoices,
        latest_invoice=latest_invoice,
        unpaid_invoices=unpaid_invoices,
        unpaid_balance=unpaid_balance,
        support_tickets=support_tickets,
        open_tickets_count=open_tickets_count,
        raw_movements=raw_movements,
        unavailable_sections=sorted(unavailable_sections or ()),
        last_sync_utc=datetime.now(UTC).isoformat(),
    )


@dataclass
class UnipolMoveContractData:
    """Aggregated data snapshot for a single UnipolMove contract."""

    contract_id: str
    holder_name: str
    contract_status: str
    plan_name: str
    package_type: str | None
    package_price: float | None
    european_enabled: bool
    mixed_use_active: bool
    payment_method: str
    card_expiry: str | None
    card_expiring: bool
    card_expired: bool
    card_unpaid: bool
    unbilled_total: float
    unbilled_tolls: float
    unbilled_mobility: float
    unbilled_area_c: float
    unbilled_parking: float
    unbilled_ferry: float
    subscription_fee: float
    other_charges: float
    administrative_credit: float
    next_debit_date: date | None
    current_month_spend: float
    current_month_transits: int
    current_month_categories: dict[str, float]
    current_month_discounts: float
    yearly_spend: float
    average_monthly_spend: float
    yearly_transits: int
    yearly_categories: dict[str, float]
    yearly_counts: dict[str, int]
    yearly_foreign_transits: int
    yearly_discounts: float
    monthly_history: list[dict[str, Any]]
    movements: list[dict[str, Any]]
    latest_movement: dict[str, Any] | None
    anomalies: list[dict[str, Any]]
    devices: list[dict[str, Any]]
    active_devices_count: int
    active_services: list[dict[str, Any]]
    invoices: list[dict[str, Any]]
    latest_invoice: dict[str, Any] | None
    unpaid_invoices: list[dict[str, Any]]
    unpaid_balance: float
    card_brand: str | None = None
    card_pan_masked: str | None = None
    support_tickets: list[dict[str, Any]] = field(default_factory=list)
    open_tickets_count: int = 0
    monthly_history_by_vehicle: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    raw_movements: list[dict[str, Any]] = field(default_factory=list, repr=False)
    unavailable_sections: list[str] = field(default_factory=list)
    last_sync_utc: str = ""

    def as_stored(self) -> dict[str, Any]:
        """Return the snapshot as JSON-serializable data."""
        stored = {f.name: getattr(self, f.name) for f in fields(self)}
        if self.next_debit_date is not None:
            stored["next_debit_date"] = self.next_debit_date.isoformat()
        return stored

    @classmethod
    def from_stored(cls, stored: dict[str, Any]) -> UnipolMoveContractData:
        """Rebuild a snapshot from the data returned by `as_stored`."""
        return cls(
            **{**stored, "next_debit_date": parse_date_any(stored["next_debit_date"])}
        )


def snapshot_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the store keeping the last contract snapshot of a config entry."""
    return Store(
        hass,
        _STORAGE_VERSION,
        f"{DOMAIN}.{entry_id}",
        private=True,
        atomic_writes=True,
    )


class UnipolMoveDataUpdateCoordinator(DataUpdateCoordinator[UnipolMoveContractData]):
    """Coordinator managing UnipolMove API polling for one contract."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the UnipolMove coordinator."""
        scan_hours = int(
            entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_HOURS)
        )
        self.contract_id: str = str(entry.data[CONF_CONTRACT_ID])
        self._unavailable_sections: set[str] = set()
        self._poll_interval = timedelta(hours=max(1, scan_hours))
        self._retry_interval: timedelta | None = None
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.contract_id}",
            update_interval=self._poll_interval,
            config_entry=entry,
        )
        self.movement_interval: str = str(
            entry.options.get(CONF_MOVEMENT_INTERVAL, DEFAULT_MOVEMENT_INTERVAL)
        )
        self.invoice_limit: int = int(
            entry.options.get(CONF_INVOICE_LIMIT, DEFAULT_INVOICE_LIMIT)
        )
        # Dedicated cookie jar per config entry prevents cross-account cookie leaks
        self._session = async_create_clientsession(
            hass, auto_cleanup=False, cookie_jar=aiohttp.CookieJar()
        )
        self.api = UnipolMoveApiClient(
            username=entry.data[CONF_USERNAME],
            password=entry.data[CONF_PASSWORD],
            session=self._session,
            language=hass.config.language or "en-US",
        )
        self._store = snapshot_store(hass, entry.entry_id)

    async def async_restore_snapshot(self) -> bool:
        """Load the last saved snapshot, so setup does not have to wait for the portal."""
        try:
            stored = await self._store.async_load()
            if not stored:
                return False
            self.data = UnipolMoveContractData.from_stored(stored["snapshot"])
        except (
            HomeAssistantError,
            KeyError,
            NotImplementedError,  # saved with an older _STORAGE_VERSION
            TypeError,
            ValueError,
        ) as err:
            _LOGGER.debug("Ignoring the saved snapshot of %s: %s", self.contract_id, err)
            return False
        return True

    async def async_close(self) -> None:
        """Detach the per-entry HTTP client session on unload."""
        if not self._session.closed:
            self._session.detach()

    async def _async_update_data(self) -> UnipolMoveContractData:
        """Fetch a new snapshot, repeating soon a failed or incomplete update."""
        try:
            snapshot = await self._async_fetch_snapshot()
        except UpdateFailed:
            self._retry_soon(_MAX_RETRY_INTERVAL)
            raise
        if snapshot.unavailable_sections:
            self._retry_soon(self._poll_interval)
        else:
            self._retry_interval = None
            self.update_interval = self._poll_interval
        await self._store.async_save({"snapshot": snapshot.as_stored()})
        return snapshot

    def _retry_soon(self, maximum: timedelta) -> None:
        """Bring the next update forward, waiting longer every time up to the maximum."""
        delay = self._retry_interval * 2 if self._retry_interval else _RETRY_INTERVAL
        self._retry_interval = self.update_interval = min(delay, maximum)

    async def _async_fetch_snapshot(self) -> UnipolMoveContractData:
        """Fetch latest contract, movement, invoice, and alert data concurrently."""
        started = time.monotonic()
        self.api.failed_sections.clear()
        try:
            # Check a session left from the last poll on the contract alone: if it expired (or
            # the password changed), it is renewed (or rejected) once, before fanning out.
            # A session opened just now is known to be good and needs no extra round trip
            checked_details: dict[str, Any] | None = None
            if not await self.api.async_open_session():
                checked_details = await self.api.async_get_contract_details(
                    self.contract_id
                )

            async def _fetch_details() -> dict[str, Any]:
                if checked_details is not None:
                    return checked_details
                return await self.api.async_get_contract_details(self.contract_id)

            async def _fetch_movements() -> tuple[list[dict[str, Any]], dict[str, Any]]:
                try:
                    return await self.api.async_get_all_movements(
                        self.contract_id, interval=self.movement_interval
                    )
                except UnipolMoveAuthError:
                    raise
                except UnipolMoveApiError as err:
                    _LOGGER.debug("Movements unavailable for %s: %s", self.contract_id, err)
                    self.api.failed_sections.add("movements")
                    # Keep the known ones, so they are not lost from the saved snapshot
                    return self.data.raw_movements if self.data else [], {}

            async def _fetch_profile_branch() -> tuple[
                dict[str, Any],
                dict[str, Any],
                list[dict[str, Any]],
                list[dict[str, Any]],
                list[dict[str, Any]],
                list[dict[str, Any]],
                dict[str, list[dict[str, Any]]],
            ]:
                details_res, profile_res = await asyncio.gather(
                    _fetch_details(),
                    self.api.async_get_contract_profile(self.contract_id),
                )
                raw_devices = (
                    profile_res.get("dispositivi")
                    or details_res.get("dispositivi")
                    or []
                )
                plates = [
                    str(d.get("targa1") or "").strip()
                    for d in raw_devices
                    if isinstance(d, dict) and d.get("targa1")
                ]
                customer = (
                    profile_res.get("datiCliente")
                    if isinstance(profile_res.get("datiCliente"), dict)
                    else {}
                )
                biz_customer = (
                    profile_res.get("datiClienteBusiness")
                    if isinstance(profile_res.get("datiClienteBusiness"), dict)
                    else {}
                )
                has_iban = bool(
                    customer.get("pagamentoIban")
                    or biz_customer.get("pagamentoIbanAziendale")
                )
                has_card = bool(customer.get("cartaDiCredito")) or not has_iban

                async def _no_card_alerts() -> tuple[
                    list[dict[str, Any]], list[dict[str, Any]]
                ]:
                    return [], []

                async def _no_cards() -> list[dict[str, Any]]:
                    return []

                tracking_targets: list[tuple[str, str]] = []
                for dev in raw_devices:
                    if not isinstance(dev, dict):
                        continue
                    code = str(dev.get("codiceDispositivo") or "").strip()
                    enc = str(dev.get("encryptedCodiceDispositivo") or "").strip()
                    dev_status = normalize_device_status(
                        dev.get("stato"), shipping=bool(dev.get("spedizioneInCorso"))
                    )
                    if code and enc and (
                        dev.get("spedizioneInCorso")
                        or dev_status in ("shipping", "to_activate", "to_validate")
                    ):
                        tracking_targets.append((code, enc))

                async def _fetch_tracking() -> dict[str, list[dict[str, Any]]]:
                    if not tracking_targets:
                        return {}
                    steps_list = await asyncio.gather(
                        *(
                            self.api.async_get_device_tracking(self.contract_id, enc)
                            for _, enc in tracking_targets
                        )
                    )
                    return {
                        code: steps
                        for (code, _), steps in zip(
                            tracking_targets, steps_list, strict=True
                        )
                        if steps
                    }

                (
                    services_res,
                    (unpaid_res, expired_res),
                    cards_res,
                    tracking_res,
                ) = await asyncio.gather(
                    self.api.async_get_activated_services(
                        self.contract_id, plates=plates
                    ),
                    self.api.async_get_card_alerts() if has_card else _no_card_alerts(),
                    self.api.async_get_payment_cards() if has_card else _no_cards(),
                    _fetch_tracking(),
                )
                return (
                    details_res,
                    profile_res,
                    services_res,
                    unpaid_res,
                    expired_res,
                    cards_res,
                    tracking_res,
                )

            (
                (
                    details,
                    profile,
                    raw_services,
                    unpaid_cards,
                    expired_cards,
                    payment_cards,
                    device_tracking,
                ),
                agg_costs,
                (raw_movements, fallback_agg),
                raw_anomalies,
                raw_invoices,
                raw_tickets,
            ) = await asyncio.gather(
                _fetch_profile_branch(),
                self.api.async_get_aggregate_costs(self.contract_id),
                _fetch_movements(),
                self.api.async_get_anomaly_movements(self.contract_id),
                self.api.async_get_invoices(
                    self.contract_id, limit=self.invoice_limit
                ),
                self.api.async_get_support_tickets(self.contract_id),
            )
            if not agg_costs and fallback_agg:
                agg_costs = fallback_agg
                self.api.failed_sections.discard("costs")
        except UnipolMoveAuthError as err:
            raise ConfigEntryAuthFailed(
                f"UnipolMove authentication failed: {err}"
            ) from err
        except (UnipolMoveConnectionError, UnipolMoveApiError) as err:
            raise UpdateFailed(
                f"Error communicating with UnipolMove API: {err}"
            ) from err

        unavailable = set(self.api.failed_sections)
        if unavailable != self._unavailable_sections:
            if unavailable:
                _LOGGER.warning(
                    "UnipolMove did not return some data for %s, the related entities are "
                    "unavailable until the next successful update: %s",
                    self.contract_id,
                    ", ".join(sorted(unavailable)),
                )
            else:
                _LOGGER.info("UnipolMove data for %s is complete again", self.contract_id)
            self._unavailable_sections = unavailable

        snapshot = build_contract_data(
            self.contract_id,
            details,
            profile,
            agg_costs,
            raw_movements,
            raw_anomalies,
            raw_invoices,
            raw_services,
            unpaid_cards,
            expired_cards,
            raw_tickets=raw_tickets,
            payment_cards=payment_cards,
            device_tracking=device_tracking,
            unavailable_sections=unavailable,
        )
        _LOGGER.debug(
            "UnipolMove update for %s completed in %.2fs (%d movements, %d invoices)",
            self.contract_id,
            time.monotonic() - started,
            len(snapshot.movements),
            len(snapshot.invoices),
        )
        return snapshot
