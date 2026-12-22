"""Calendar platform for UnipolMove: scheduled debit dates and invoice dates."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import UnipolMoveConfigEntry
from .coordinator import UnipolMoveDataUpdateCoordinator, parse_date_any
from .entity import UnipolMoveEntity


class UnipolMoveCalendarEntity(UnipolMoveEntity, CalendarEntity):
    """Calendar exposing scheduled UnipolMove debits and invoice dates."""

    def __init__(self, coordinator: UnipolMoveDataUpdateCoordinator) -> None:
        """Initialize the calendar entity."""
        super().__init__(coordinator, "calendar")

    def _build_events(self) -> list[CalendarEvent]:
        data = self.contract
        if data is None:
            return []

        lang = (self.hass.config.language or "en").lower()
        is_it = lang.startswith("it")

        events: list[CalendarEvent] = []
        seen: set[tuple[str, date]] = set()

        # Upcoming scheduled debit
        if data.next_debit_date is not None:
            amt = f"{data.unbilled_total:.2f} €"
            if "costs" in data.unavailable_sections:
                summary = "Addebito UnipolMove" if is_it else "UnipolMove debit"
                desc = (
                    f"Contratto {data.contract_id}: importo non disponibile"
                    if is_it
                    else f"Contract {data.contract_id}: amount unavailable"
                )
            elif is_it:
                summary = f"Addebito UnipolMove {amt}"
                desc = (
                    f"Contratto {data.contract_id}: pedaggi {data.unbilled_tolls:.2f} €, "
                    f"servizi {data.unbilled_mobility:.2f} €, canoni {data.subscription_fee:.2f} €"
                )
            else:
                summary = f"UnipolMove debit {amt}"
                desc = (
                    f"Contract {data.contract_id}: tolls {data.unbilled_tolls:.2f} €, "
                    f"mobility {data.unbilled_mobility:.2f} €, fees {data.subscription_fee:.2f} €"
                )
            seen.add(("debit", data.next_debit_date))
            events.append(
                CalendarEvent(
                    start=data.next_debit_date,
                    end=data.next_debit_date + timedelta(days=1),
                    summary=summary,
                    description=desc,
                )
            )

        # Unpaid or recent/upcoming invoices
        today = dt_util.now().date()
        for inv in data.invoices[:24]:
            inv_date = parse_date_any(inv.get("invoice_date"))
            if inv_date is None:
                continue
            status = str(inv.get("status") or "")
            if status == "paid" and inv_date < today - timedelta(days=365):
                continue
            inv_num = str(inv.get("invoice_number") or "")
            key = (f"inv_{inv_num}", inv_date)
            if key in seen:
                continue
            seen.add(key)
            amt_txt = f"{float(inv.get('amount') or 0.0):.2f} €"
            merchant = str(inv.get("merchant_name") or "UnipolMove")
            if is_it:
                prefix = (
                    "Fattura UnipolMove non pagata"
                    if status in ("unpaid", "payment_error")
                    else "Fattura UnipolMove"
                )
                summary = f"{prefix} {amt_txt}"
                desc = f"Fattura {inv_num} ({merchant})"
            else:
                prefix = (
                    "UnipolMove unpaid invoice"
                    if status in ("unpaid", "payment_error")
                    else "UnipolMove invoice"
                )
                summary = f"{prefix} {amt_txt}"
                desc = f"Invoice {inv_num} ({merchant})"

            events.append(
                CalendarEvent(
                    start=inv_date,
                    end=inv_date + timedelta(days=1),
                    summary=summary,
                    description=desc,
                )
            )

        events.sort(key=lambda ev: (ev.start, ev.end, ev.summary))
        return events

    @property
    def event(self) -> CalendarEvent | None:
        """Return the next upcoming calendar event."""
        today = dt_util.now().date()
        for ev in self._build_events():
            if isinstance(ev.end, date) and ev.end > today:
                return ev
        return None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return calendar events within the requested date range."""
        req_start = dt_util.as_local(start_date).date()
        req_end = dt_util.as_local(end_date).date()
        return [
            ev
            for ev in self._build_events()
            if isinstance(ev.start, date)
            and isinstance(ev.end, date)
            and ev.start <= req_end
            and ev.end > req_start
        ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UnipolMoveConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up UnipolMove calendar entities from a config entry."""
    async_add_entities([UnipolMoveCalendarEntity(entry.runtime_data)])
