# Contributing

How the UnipolMove integration works internally, how to test sign-in against a
real account, and how to run the test suite. For installation and usage, see
the [README](README.md).

## Architecture

```text
UnipolMove Public Gateway Config (/app/config/environment.json)
        ↓ dynamic x-ibm-client-id / x-ibm-client-secret routing
UnipolMove Portal Login (/login -> MRHSession + LastMRH_Session cookies)
        ↓ dedicated per-entry aiohttp cookie jar
Contracts, Details, Profile, Aggregate Costs, Movements, Anomalies & Invoices (api.py)
        ↓ pure-Python normalization & monthly aggregation
Coordinator (coordinator.py)
        ├── Sensors, Binary Sensors, Button, Calendar
        ├── Anonymized Diagnostics (diagnostics.py)
        ├── Admin-Only PDF Actions (__init__.py)
        └── Built-in Lovelace Card (lovelace_card.py -> frontend/unipolmove-card.js)
```

### Login and Session Lifecycle

Before authenticating, `UnipolMoveApiClient` fetches
`https://www.unipolmove.it/app/config/environment.json` once to read the current
IBM API Connect headers (`headers_us`, `headers_ut_prv`, and
`headers_ut_prv_mobility_service`) and channel value (`WEB`).

Authentication submits credentials via `POST /login`
(`application/x-www-form-urlencoded`) and captures the `MRHSession` and
`LastMRH_Session` cookies in memory inside a dedicated per-entry cookie jar.
When an API call reports an expired session (HTTP 401, HTTP 403 with code
`403003` or with no specific code, or an F5 APM redirect to `/my.policy` or
`/app/login`), the client re-authenticates once under an `asyncio.Lock` and
retries the request.

The portal answers HTTP 403 for many reasons, told apart by the code in the
body. Only a login refused because of the credentials (`403001` wrong, `403002`
expired password) raises `UnipolMoveAuthError`, triggering Home Assistant's
native re-authentication flow. Everything else is an `UnipolMoveApiError`: the
update is repeated later.

### Startup

Every successful update saves the contract snapshot with Home Assistant's `Store`
(`.storage/unipolmove.<entry_id>`). At setup the coordinator restores it, so the
platforms load without waiting for the portal, and a background task fetches
fresh data. Setup waits for the portal only when there is no usable snapshot.
Increase `_STORAGE_VERSION` in `coordinator.py` when the content of the snapshot
changes, so the ones saved by older versions are ignored.

### Portal Outages

`GET` requests answered with HTTP 502, 503, or 504 are repeated twice before the
error is reported. When an update fails, the coordinator shortens its
`update_interval` to 30 seconds, doubles it at every further failure up to 10
minutes, and restores the configured interval after the first success. A
rejected password is never retried: it starts the re-authentication flow.

Only the contract details and profile are essential. Any other section that
fails, movements included, is listed in `unavailable_sections`: the entities
that need it become unavailable, and the update is repeated with the same delays
up to the configured interval.

### Read-Only Portal Endpoints Used

- `GET /api/us/prv/tpd/telepedaggio-us/vendita/v3/catalogo/widget` (contract discovery)
- `GET /api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}` (accrued balance, next debit date, latest invoice summary)
- `GET /api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/profilo` (contract state, active plan, OBU devices, payment method type)
- `GET /api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v1/contratti/{contract_id}/costiAggregati` (unbilled charges split by tolls, Area C, parking, and ferries)
- `GET /api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v7/contratti/{contract_id}/movimenti` (paginated movements, with `v6` fallback on 404)
- `GET /api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v7/contratti/{contract_id}/movimentiAnomali` (anomalous transits awaiting verification, with `v6` fallback on 404)
- `GET /api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v3/web/contratti/{contract_id}/servizi` (active mobility services and toll conventions, with `v4` and Business `servizi/business` fallbacks)
- `GET /api/us/prv/tpd/telepedaggio-us/post-vendita/v3/contratti/{contract_id}/fatture` (invoice history, supporting Private, FNC nested, and Business `v2/fatture-business` fallbacks)
- `GET /api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/segnalazioni` (customer support tickets, with Business `v2` fallback)
- `GET /api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/dispositivi/{encrypted_code}/tracking` (shipment tracking for pending or in-transit OBU devices)
- `GET /api/us/prv/tpd/telepedaggio-us/post-vendita/v1/cartaDiCredito/listaCarte`, `carteConInsoluti`, and `carteScaduteOInScadenza` (payment card metadata and alerts)
- `GET /api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/fatture/id/{doc_id}` (invoice PDF download action)
- `POST /api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/movimenti/stampa` (movements expense report PDF action)
- `POST /api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/movimenti/esporta` (movements Excel export action)

## Checking Against a Real Account

```bash
python3 -m venv .venv
.venv/bin/pip install aiohttp
.venv/bin/python scripts/verify_access.py
```

The script prompts for your UnipolMove email and password, signs in like the
integration, and prints discovered contracts, devices, accrued charges, recent
movements, anomalies, active services, and card alerts. Pass `--save` to write
raw JSON responses to `verify_<contract_id>.json` for debugging (contains
personal data; never commit or share it).

## Development and Tests

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt ruff
.venv/bin/python -m pytest
.venv/bin/ruff check custom_components tests scripts
```

Standard-library tests also run with zero extra dependencies:

```bash
python3 -m unittest discover -s tests -v
```
