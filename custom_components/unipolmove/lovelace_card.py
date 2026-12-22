"""Lovelace card served directly by the UnipolMove integration.

The JS module in frontend/ is exposed as a static path and added to every
dashboard as an extra module so it appears in the card picker with no manual
resource configuration.

Files are served with cache_headers=True and a content-derived SHA-256 ?v=
query parameter, so browsers cache aggressively and pick up updates at once.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from homeassistant.core import HomeAssistant

from .const import DOMAIN, FRONTEND_CARD_FILENAME, FRONTEND_URL_BASE

_LOGGER = logging.getLogger(__name__)

CARD_FILE_PATH = Path(__file__).parent / "frontend" / FRONTEND_CARD_FILENAME
STATIC_URL = f"{FRONTEND_URL_BASE}/{FRONTEND_CARD_FILENAME}"
CARDS: tuple[str, ...] = (FRONTEND_CARD_FILENAME,)

_REGISTERED_KEY = f"{DOMAIN}_card_registered"


def file_fingerprint(path: Path = CARD_FILE_PATH) -> str:
    """Return the first 12 hex characters of the file's SHA-256 digest."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def card_paths() -> list[tuple[str, Path]]:
    """Return (static_url, file_path) for every card served by this integration."""
    folder = CARD_FILE_PATH.parent
    return [(f"{FRONTEND_URL_BASE}/{name}", folder / name) for name in CARDS]


async def async_register_cards(hass: HomeAssistant) -> None:
    """Register all bundled Lovelace cards once per Home Assistant start.

    Without http or frontend (tests, headless installs) this is a safe no-op
    so card registration never blocks integration setup.
    """
    if hass.data.get(_REGISTERED_KEY):
        return
    if hass.http is None or "frontend" not in hass.config.components:
        _LOGGER.debug("http/frontend unavailable: skipping Lovelace card registration")
        return

    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    static_configs: list[StaticPathConfig] = []
    versioned_urls: list[str] = []

    for url, path in card_paths():
        try:
            digest = await hass.async_add_executor_job(file_fingerprint, path)
        except OSError as err:
            _LOGGER.warning("Could not read Lovelace card file (%s): %s", path, err)
            continue
        static_configs.append(StaticPathConfig(url, str(path), cache_headers=True))
        versioned_urls.append(f"{url}?v={digest}")

    if not static_configs:
        return

    await hass.http.async_register_static_paths(static_configs)
    for versioned_url in versioned_urls:
        add_extra_js_url(hass, versioned_url)

    hass.data[_REGISTERED_KEY] = True
    _LOGGER.debug("Registered UnipolMove Lovelace cards: %s", ", ".join(versioned_urls))
