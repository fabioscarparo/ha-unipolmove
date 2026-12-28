# Changelog

## 1.0.8

- Recognize the maintenance page of the UnipolMove portal at sign-in. It was still reported as an invalid email or password, and Home Assistant asked for the credentials again.

## 1.0.7

- Ask to sign in again only when the UnipolMove portal really refuses the email or password. Until now any HTTP 401 or 403, even from a single section during a portal outage, was reported as invalid credentials.
- Tell an expired or temporary password, to be changed on the UnipolMove website, apart from a wrong one, and show portal errors as such in the sign-in form. The reason given by the portal is written to the log.

## 1.0.6

- Keep working when only the movements service of the UnipolMove portal is down: balances, invoices, contract, and devices stay up to date, and only the spend, transit, and last movement sensors become unavailable. Until now a failing movements request blocked the whole integration, setup included.
- Keep the saved contract snapshot across integration updates, so the first start after an update no longer depends on the portal answering.
- Repeat an incomplete update after 30 seconds, then at increasing intervals up to the configured one, instead of leaving the missing sections unavailable until the next scheduled update.
- `scripts/verify_access.py`: when the movements request fails, try narrower queries and show which ones the portal answers.

## 1.0.5

- Ride out brief UnipolMove portal outages: requests answered with HTTP 502, 503, or 504 are repeated twice within the same update, after 1 and 3 seconds, instead of failing the whole update at the first error.
- When an update still fails, try again after 30 seconds and then at increasing intervals (up to 10 minutes) until the portal answers. Previously this happened only at startup, and a failed scheduled update left the entities unavailable until the next one, 3 hours later by default.
- Include the failing endpoint in the log when the portal answers with a server error.

## 1.0.4

- Start immediately after a Home Assistant restart or an integration reload: entities are restored from the last contract snapshot, saved in `.storage`, while fresh data is fetched in the background instead of blocking setup on the UnipolMove portal. If the portal cannot be reached at startup, the integration retries after 30 seconds and then at increasing intervals (up to 10 minutes) rather than waiting for the next scheduled update.
- Shorten the first data fetch after signing in by loading the gateway configuration and logging in at the same time, and by requesting the contract details together with the other sections when the session was just opened.
- Delete the saved snapshot when the integration entry is removed.

## 1.0.3

- Use `session.detach()` instead of `await session.close()` on custom Home Assistant `aiohttp` sessions in `config_flow.py` (thanks @mg-koios-cmd in #2) and `coordinator.py`, eliminating Home Assistant log warnings (`closes the Home Assistant aiohttp session` and `Unclosed client session`) during setup, reload, and unload.

## 1.0.2

- Deduplicate session renewal across concurrent requests when portal cookies expire, and check the contract endpoint before fanning out parallel calls so a changed password triggers only a single login attempt instead of risking an account lockout (thanks @mg-koios-cmd in #1).
- Mark only the affected entities `unavailable` when optional portal endpoints (costs, anomalies, invoices, card alerts, or support tickets) return errors instead of reporting misleading zero balances or clearing active problem alerts; preserve already-detected problem alerts, display a partial-data warning banner in the Lovelace card, and report failed sections in `scripts/verify_access.py` (thanks @mg-koios-cmd in #1).

## 1.0.1

- Significantly reduce integration startup and refresh time by running contract, aggregate cost, movement, anomaly, invoice, service, card, and support ticket requests concurrently with `asyncio.gather` instead of sequentially.
- Fetch multi-page movement histories concurrently (bounded to 4 parallel requests after page 1) and run split 6-month fallback queries in parallel while preserving exact chronological order.
- Stop triggering redundant `POST /login` re-authentication loops when optional or account-type-specific endpoints return HTTP 403, skip credit-card alert requests on IBAN/SDD-only accounts, recognize top-level FNC invoice payloads (`fattureFNCAnnoList`) without falling through to business fallbacks, and apply a tighter 15-second timeout to optional endpoints.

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
