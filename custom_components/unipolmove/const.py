"""Constants for the UnipolMove Home Assistant integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "unipolmove"
VERSION = "1.0.0"

BASE_URL = "https://www.unipolmove.it"
PORTAL_URL = "https://www.unipolmove.it/app/post-vendita/homepage"
ENVIRONMENT_CONFIG_PATH = "/app/config/environment.json"
LOGIN_PATH = "/login"

# Frontend card serving
FRONTEND_URL_BASE = f"/{DOMAIN}_static"
FRONTEND_CARD_FILENAME = "unipolmove-card.js"
FRONTEND_CARD_URL = f"{FRONTEND_URL_BASE}/{FRONTEND_CARD_FILENAME}"

# Configuration keys
CONF_CONTRACT_ID = "contract_id"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_MOVEMENT_INTERVAL = "movement_interval"
CONF_INVOICE_LIMIT = "invoice_limit"

# Defaults
DEFAULT_SCAN_INTERVAL_HOURS = 3
MIN_SCAN_INTERVAL_HOURS = 1
MAX_SCAN_INTERVAL_HOURS = 24
DEFAULT_SCAN_INTERVAL = timedelta(hours=DEFAULT_SCAN_INTERVAL_HOURS)
DEFAULT_MOVEMENT_INTERVAL = "ultimo_anno"
DEFAULT_INVOICE_LIMIT = 24
MIN_INVOICE_LIMIT = 6
MAX_INVOICE_LIMIT = 36

# Valid movement fetch intervals (mapped to uppercase UnipolMove API values)
MOVEMENT_INTERVALS = [
    "ultimo_mese",
    "ultimi_6_mesi",
    "ultimo_anno",
]

# Known normalized contract states
CONTRACT_STATES = [
    "active",
    "activating",
    "suspended",
    "ceased",
    "unknown",
]

# Known normalized invoice statuses
INVOICE_STATUSES = [
    "paid",
    "to_debit",
    "unpaid",
    "payment_error",
]

# Known normalized movement categories
MOVEMENT_CATEGORIES = [
    "toll",
    "parking",
    "area_c",
    "ferry",
    "cashback",
    "other",
]

# Services
SERVICE_REFRESH = "refresh"
SERVICE_DOWNLOAD_INVOICE_PDF = "download_invoice_pdf"
SERVICE_EXPORT_MOVEMENTS_PDF = "export_movements_pdf"
SERVICE_EXPORT_MOVEMENTS_EXCEL = "export_movements_excel"

# Platforms
PLATFORMS = ["sensor", "binary_sensor", "button", "calendar"]
