"""UnipolMove: electronic toll monitoring, mobility expenses, invoices, calendar, and Lovelace card."""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType

from .const import (
    DOMAIN,
    PLATFORMS,
    SERVICE_DOWNLOAD_INVOICE_PDF,
    SERVICE_EXPORT_MOVEMENTS_EXCEL,
    SERVICE_EXPORT_MOVEMENTS_PDF,
    SERVICE_REFRESH,
)
from .coordinator import (
    UnipolMoveDataUpdateCoordinator,
    parse_date_any,
    snapshot_store,
)
from .lovelace_card import async_register_cards

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type UnipolMoveConfigEntry = ConfigEntry[UnipolMoveDataUpdateCoordinator]

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_-]+")

_REFRESH_SCHEMA = vol.Schema(
    {
        vol.Optional("device_id"): cv.string,
    }
)

_DOWNLOAD_INVOICE_SCHEMA = vol.Schema(
    {
        vol.Optional("device_id"): cv.string,
        vol.Optional("invoice_number"): cv.string,
        vol.Optional("output_path"): cv.string,
    }
)

_EXPORT_MOVEMENTS_SCHEMA = vol.Schema(
    {
        vol.Optional("device_id"): cv.string,
        vol.Optional("start_date"): cv.string,
        vol.Optional("end_date"): cv.string,
        vol.Optional("license_plate"): cv.string,
        vol.Optional("holder_name"): cv.string,
        vol.Optional("output_path"): cv.string,
    }
)


def _resolve_target_export_path(
    hass: HomeAssistant,
    default_stem: str,
    custom_path: str | None,
    *,
    allowed_suffixes: tuple[str, ...] = (".pdf",),
    default_ext: str = ".pdf",
) -> Path | None:
    """Resolve and validate a report destination path (runs inside executor).

    Defaults to `<media_dir>/unipolmove/<default_stem><default_ext>`, outside `www`
    (which Home Assistant serves at `/local/` without authentication).
    Custom paths are relative to the media folder when not absolute, must use an
    allowed extension, must never resolve inside `www`, and must be inside an
    allowlisted directory or configured media directory.
    """
    media_dirs = hass.config.media_dirs or {}
    media_root = Path(
        media_dirs.get("local")
        or next(iter(media_dirs.values()), None)
        or hass.config.path("media")
    )

    if custom_path:
        candidate = Path(custom_path)
        target = candidate if candidate.is_absolute() else media_root / candidate
    else:
        safe_stem = _SAFE_FILENAME_RE.sub("_", default_stem).strip("_") or "document"
        target = media_root / DOMAIN / f"{safe_stem}{default_ext}"

    try:
        resolved = target.resolve()
        www_dir = Path(hass.config.path("www")).resolve()
    except (OSError, RuntimeError):
        return None

    if resolved.suffix.lower() not in allowed_suffixes or resolved.is_relative_to(www_dir):
        return None

    allowed = hass.config.is_allowed_path(str(resolved))
    if not allowed:
        for allowed_dir in hass.config.allowlist_external_dirs:
            try:
                if resolved.is_relative_to(Path(allowed_dir).resolve()):
                    allowed = True
                    break
            except (OSError, RuntimeError):
                continue
        if not allowed:
            for mdir in media_dirs.values():
                try:
                    if resolved.is_relative_to(Path(mdir).resolve()):
                        allowed = True
                        break
                except (OSError, RuntimeError):
                    continue

    return resolved if allowed else None


def _resolve_target_pdf_path(
    hass: HomeAssistant,
    default_stem: str,
    custom_path: str | None,
) -> Path | None:
    """Resolve and validate a PDF destination path."""
    return _resolve_target_export_path(
        hass, default_stem, custom_path, allowed_suffixes=(".pdf",), default_ext=".pdf"
    )


def _write_bytes_to_path(target_path: Path, content: bytes) -> None:
    """Write binary PDF data to disk (called inside executor)."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(content)


def _loaded_coordinators(hass: HomeAssistant) -> list[UnipolMoveDataUpdateCoordinator]:
    """Return all currently loaded UnipolMove coordinators."""
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if isinstance(getattr(entry, "runtime_data", None), UnipolMoveDataUpdateCoordinator)
    ]


def _resolve_coordinator(
    hass: HomeAssistant,
    coordinators: list[UnipolMoveDataUpdateCoordinator],
    device_id: str | None,
) -> UnipolMoveDataUpdateCoordinator:
    """Resolve a coordinator from an optional Home Assistant device ID."""
    if not coordinators:
        raise ServiceValidationError("No active UnipolMove integration entry found.")

    if device_id:
        device = dr.async_get(hass).async_get(device_id)
        if device is not None:
            for domain, ident in device.identifiers:
                if domain == DOMAIN:
                    for coord in coordinators:
                        if coord.contract_id == str(ident):
                            return coord
        raise ServiceValidationError(f"UnipolMove device '{device_id}' was not found.")

    return coordinators[0]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the Lovelace card and register admin-only UnipolMove actions."""
    await async_register_cards(hass)

    async def handle_refresh(call: ServiceCall) -> ServiceResponse:
        coordinators = _loaded_coordinators(hass)
        if not coordinators:
            raise ServiceValidationError("No active UnipolMove integration entry found.")
        device_id = call.data.get("device_id")
        targets = (
            [_resolve_coordinator(hass, coordinators, device_id)]
            if device_id
            else coordinators
        )
        for coord in targets:
            await coord.async_request_refresh()
        return {"refreshed": len(targets)} if call.return_response else None

    async def handle_download_invoice_pdf(call: ServiceCall) -> ServiceResponse:
        coordinators = _loaded_coordinators(hass)
        coord = _resolve_coordinator(hass, coordinators, call.data.get("device_id"))
        if not coord.data:
            raise ServiceValidationError("No UnipolMove contract data available yet.")

        inv_number = (call.data.get("invoice_number") or "").strip() or None
        custom_path = (call.data.get("output_path") or "").strip() or None

        target_inv: dict[str, Any] | None = None
        if inv_number:
            target_inv = next(
                (inv for inv in coord.data.invoices if inv.get("invoice_number") == inv_number),
                None,
            )
        else:
            target_inv = next(
                (inv for inv in coord.data.invoices if inv.get("document_id")),
                coord.data.latest_invoice,
            )

        if not target_inv or not target_inv.get("document_id"):
            raise ServiceValidationError(
                "Requested invoice PDF is not available for download yet."
            )

        resolved_num = str(target_inv.get("invoice_number") or "invoice")
        target_path = await hass.async_add_executor_job(
            _resolve_target_pdf_path, hass, f"invoice_{resolved_num}", custom_path
        )
        if target_path is None:
            raise ServiceValidationError(
                "Invalid PDF destination path. Path must be a .pdf inside the media folder "
                "or allowlist_external_dirs, and never inside www."
            )

        try:
            pdf_bytes = await coord.api.async_download_invoice_pdf(
                coord.contract_id, str(target_inv["document_id"])
            )
        except Exception as err:  # noqa: BLE001
            raise HomeAssistantError(
                f"Failed to download UnipolMove invoice PDF: {err}"
            ) from err

        await hass.async_add_executor_job(_write_bytes_to_path, target_path, pdf_bytes)
        _LOGGER.info("Saved UnipolMove invoice PDF %s to %s", resolved_num, target_path)
        result = {
            "invoice_number": resolved_num,
            "path": str(target_path),
            "size": len(pdf_bytes),
        }
        return result if call.return_response else None

    def _select_movements_for_export(
        coord: UnipolMoveDataUpdateCoordinator,
        call: ServiceCall,
    ) -> tuple[list[dict[str, Any]], date, date]:
        today = date.today()
        end_d = parse_date_any(call.data.get("end_date")) or today
        start_d = parse_date_any(call.data.get("start_date")) or (end_d - timedelta(days=30))
        if start_d > end_d:
            raise ServiceValidationError("start_date must be earlier than or equal to end_date.")

        plate_filter = (call.data.get("license_plate") or "").strip().upper() or None
        selected: list[dict[str, Any]] = []
        for raw_mov in coord.data.raw_movements:
            mov_d = parse_date_any(raw_mov.get("dataUscita")) or parse_date_any(
                raw_mov.get("dataIngresso")
            )
            if mov_d is None or not (start_d <= mov_d <= end_d):
                continue
            if plate_filter:
                mov_plate = str(raw_mov.get("targa") or "").strip().upper()
                if mov_plate != plate_filter:
                    continue
            selected.append(raw_mov)

        if not selected:
            raise ServiceValidationError(
                f"No UnipolMove movements found between {start_d.isoformat()} and {end_d.isoformat()}."
            )
        return selected, start_d, end_d

    async def handle_export_movements_pdf(call: ServiceCall) -> ServiceResponse:
        coordinators = _loaded_coordinators(hass)
        coord = _resolve_coordinator(hass, coordinators, call.data.get("device_id"))
        if not coord.data:
            raise ServiceValidationError("No UnipolMove contract data available yet.")

        selected, start_d, end_d = _select_movements_for_export(coord, call)
        custom_path = (call.data.get("output_path") or "").strip() or None
        default_stem = f"movements_{start_d.isoformat()}_{end_d.isoformat()}"
        target_path = await hass.async_add_executor_job(
            _resolve_target_pdf_path, hass, default_stem, custom_path
        )
        if target_path is None:
            raise ServiceValidationError(
                "Invalid PDF destination path. Path must be a .pdf inside the media folder "
                "or allowlist_external_dirs, and never inside www."
            )

        holder = (call.data.get("holder_name") or "").strip() or coord.data.holder_name
        try:
            pdf_bytes = await coord.api.async_generate_movements_pdf(
                coord.contract_id, selected, holder
            )
        except Exception as err:  # noqa: BLE001
            raise HomeAssistantError(
                f"Failed to export UnipolMove movements PDF: {err}"
            ) from err

        await hass.async_add_executor_job(_write_bytes_to_path, target_path, pdf_bytes)
        _LOGGER.info("Saved UnipolMove movements PDF (%d items) to %s", len(selected), target_path)
        result = {
            "count": len(selected),
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "path": str(target_path),
            "size": len(pdf_bytes),
        }
        return result if call.return_response else None

    async def handle_export_movements_excel(call: ServiceCall) -> ServiceResponse:
        coordinators = _loaded_coordinators(hass)
        coord = _resolve_coordinator(hass, coordinators, call.data.get("device_id"))
        if not coord.data:
            raise ServiceValidationError("No UnipolMove contract data available yet.")

        selected, start_d, end_d = _select_movements_for_export(coord, call)
        custom_path = (call.data.get("output_path") or "").strip() or None
        default_stem = f"movements_{start_d.isoformat()}_{end_d.isoformat()}"
        holder = (call.data.get("holder_name") or "").strip() or coord.data.holder_name

        # Validate custom path before calling the portal so invalid paths fail fast
        if custom_path:
            precheck = await hass.async_add_executor_job(
                lambda: _resolve_target_export_path(
                    hass,
                    default_stem,
                    custom_path,
                    allowed_suffixes=(".xlsx", ".xls"),
                    default_ext=".xlsx",
                )
            )
            if precheck is None:
                raise ServiceValidationError(
                    "Invalid Excel destination path. Path must end with .xlsx or .xls inside "
                    "the media folder or allowlist_external_dirs, and never inside www."
                )

        try:
            excel_bytes = await coord.api.async_generate_movements_excel(
                coord.contract_id, selected, holder
            )
        except Exception as err:  # noqa: BLE001
            raise HomeAssistantError(
                f"Failed to export UnipolMove movements Excel: {err}"
            ) from err

        detected_ext = ".xlsx" if excel_bytes.startswith(b"PK\x03\x04") else ".xls"
        target_path = await hass.async_add_executor_job(
            lambda: _resolve_target_export_path(
                hass,
                default_stem,
                custom_path,
                allowed_suffixes=(".xlsx", ".xls"),
                default_ext=detected_ext,
            )
        )
        if target_path is None:
            raise ServiceValidationError(
                "Invalid Excel destination path. Path must end with .xlsx or .xls inside "
                "the media folder or allowlist_external_dirs, and never inside www."
            )

        await hass.async_add_executor_job(_write_bytes_to_path, target_path, excel_bytes)
        _LOGGER.info(
            "Saved UnipolMove movements Excel (%d items) to %s", len(selected), target_path
        )
        result = {
            "count": len(selected),
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "path": str(target_path),
            "size": len(excel_bytes),
        }
        return result if call.return_response else None

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_REFRESH,
        handle_refresh,
        schema=_REFRESH_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_DOWNLOAD_INVOICE_PDF,
        handle_download_invoice_pdf,
        schema=_DOWNLOAD_INVOICE_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_EXPORT_MOVEMENTS_PDF,
        handle_export_movements_pdf,
        schema=_EXPORT_MOVEMENTS_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_EXPORT_MOVEMENTS_EXCEL,
        handle_export_movements_excel,
        schema=_EXPORT_MOVEMENTS_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def _async_update_listener(hass: HomeAssistant, entry: UnipolMoveConfigEntry) -> None:
    """Reload entry when integration options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: UnipolMoveConfigEntry) -> bool:
    """Set up UnipolMove from a config entry."""
    await async_register_cards(hass)

    coordinator = UnipolMoveDataUpdateCoordinator(hass, entry)
    restored = await coordinator.async_restore_snapshot()
    if not restored:
        try:
            await coordinator.async_config_entry_first_refresh()
        except Exception:
            await coordinator.async_close()
            raise

    entry.runtime_data = coordinator
    entry.async_on_unload(coordinator.async_close)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if restored:
        entry.async_create_background_task(
            hass, coordinator.async_refresh_restored(), f"{DOMAIN}_refresh_restored"
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: UnipolMoveConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: UnipolMoveConfigEntry) -> None:
    """Delete the saved contract snapshot together with its config entry."""
    await snapshot_store(hass, entry.entry_id).async_remove()
