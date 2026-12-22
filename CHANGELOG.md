# Changelog

## 1.0.0

Initial release of the UnipolMove Home Assistant integration and bundled Lovelace card.

### Integration
- Automatic F5 APM authentication and contract discovery for Private (`PF`) and Business (`PG`) UnipolMove accounts, with manual contract ID fallback and multi-contract support.
- Strictly read-only portal API client covering unbilled balances, full 12-month paginated movement history (tolls, parking, Milan Area C, ferries, and discounts), anomalies, invoices (Private, FNC nested, and Business formats), OBU devices and shipment tracking, active conventions, saved payment card metadata, and support tickets.
- 30 native entities per contract: 23 sensors, 5 binary problem and diagnostic sensors, a manual refresh button, and a Calendar entity for scheduled debits and invoice dates.
- Recorder-friendly sensor attributes using `_unrecorded_attributes` and strict JSON byte budgets to prevent 16 KB Recorder warnings and database bloat.
- Read-only admin actions to refresh contract data, download official invoice PDFs, and export movements as PDF or Excel spreadsheets.
- Full English and Italian UI translations, anonymized diagnostics export, and bundled Home Assistant brand icons.

### Lovelace Card (`custom:unipolmove-card`)
- Automatically registered by the integration with content-hash cache busting and a visual `<ha-form>` editor.
- Interactive framed bar chart (`6M`, `12M`, and `Year`) across **Spend** (stacked by Tolls, Parking, and Area C / Ferry), **Transits**, and **Invoices**, with per-vehicle filtering on multi-vehicle contracts and optional `vehicle` pre-filtering.
- Customizable entity badges, quick metric tiles, compact mode, proactive alert banners, and a tabbed native `<dialog>` for **Transits**, **Invoices**, **Devices**, and **Contract**.
