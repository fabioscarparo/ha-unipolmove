<p align="center">
  <img src="https://raw.githubusercontent.com/fabioscarparo/ha-unipolmove/main/docs/images/icon.svg" alt="" width="80">
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/fabioscarparo/ha-unipolmove/main/docs/images/header-dark.svg">
    <img src="https://raw.githubusercontent.com/fabioscarparo/ha-unipolmove/main/docs/images/header-light.svg" alt="HA UnipolMove" width="270">
  </picture>
</p>

<p align="center">
  <strong>Integration and dashboard card for UnipolMove<br>
  toll balance, transits, OBU devices, and invoices.</strong>
</p>

<p align="center">
  <a href="https://github.com/fabioscarparo/ha-unipolmove/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/fabioscarparo/ha-unipolmove?label=Release&color=18BCF2"></a>
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=fabioscarparo&repository=ha-unipolmove&category=integration"><img alt="HACS Custom" src="https://img.shields.io/badge/HACS-Custom-41BDF5?logo=homeassistantcommunitystore&logoColor=fff"></a>
  <a href="https://www.home-assistant.io/"><img alt="Home Assistant 2025.10+" src="https://img.shields.io/badge/Home_Assistant-2025.10%2B-18BCF2?logo=homeassistant&logoColor=fff"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-333"></a>
</p>

- **Real-time unbilled balance**: total amount queued for your next debit,
  split across highway tolls, parking, Milan Area C, ferries, subscription fees,
  and administrative credit, along with your next scheduled debit date.
- **Monthly spend and transit history**: rolling 12-month spend, current month
  spend, monthly average, trip counters, latest toll route and amount, applied
  discounts, and per-device attribution across multiple vehicles.
- **Proactive alerts**: binary problem sensors for anomalous toll transits
  waiting for verification, unpaid or failed invoices, and expiring or expired
  payment cards.
- **Invoices, support tickets, and official exports**: full invoice history
  (supporting Private, FNC nested, and Business billing formats), open support
  ticket monitoring, OBU shipment tracking, plus read-only admin actions to
  download invoice PDFs or export movements as PDF or Excel spreadsheets.
- **Native Calendar platform**: upcoming debit dates and invoice dates shown
  directly in Home Assistant's Calendar.
- **Built-in Lovelace card (`custom:unipolmove-card`)**: served directly by the
  integration with content-hash cache busting, native Home Assistant light and
  dark tokens, an interactive stacked bar chart (Spend, Transits, Invoices),
  customizable badges and metric tiles, a visual `<ha-form>` editor, and a
  tabbed native `<dialog>` for Transits, Invoices, Devices, and Contract.
- **English and Italian**, following each user's Home Assistant language.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/fabioscarparo/ha-unipolmove/main/docs/images/wall-dark.svg">
  <img alt="UnipolMove Lovelace card showcase on a Home Assistant dashboard: monthly spend stacked chart with entity badges and vehicle filter pills, transits sheet with unbilled breakdown and vehicle filtering, compact 4-tile card, compact teal Pay-per-Use card, devices ring gauges sheet, unpaid invoice and anomaly alerts, monthly invoices chart, invoices history sheet, and vehicle-filtered transits chart with demo data" src="https://raw.githubusercontent.com/fabioscarparo/ha-unipolmove/main/docs/images/wall-light.svg">
</picture>

## Quick start

1. [Install](#installation) the integration with HACS and restart Home Assistant.
2. [Set it up](#setup) with your `unipolmove.it` email and password.
3. Add the **UnipolMove** card to any dashboard from the card picker.

## Installation

### Requirements

- Home Assistant 2025.10 or later
- An active [UnipolMove](https://www.unipolmove.it/) account

### Install with HACS (recommended)

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=fabioscarparo&repository=ha-unipolmove&category=integration)

1. Open **HACS -> ⋮ -> Custom repositories**, add
   `https://github.com/fabioscarparo/ha-unipolmove` with category
   **Integration** (or click the button above).
2. Search for **UnipolMove**, select **Download**, and restart Home Assistant.

### Manual installation

Copy `custom_components/unipolmove/` into the `custom_components/` directory of
your Home Assistant configuration, then restart Home Assistant.

## Setup

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=unipolmove)

1. Add **UnipolMove** with the button above, or go to **Settings -> Devices &
   services -> Add integration** and search for **UnipolMove**.
2. Enter the email and password of your **UnipolMove** portal account.
3. Your active contract is discovered automatically. If multiple contracts are
   linked to your account, pick the one to integrate (you can repeat setup to
   add additional contracts). If automatic discovery finds none, a fallback step
   lets you enter your contract ID directly.

Each UnipolMove contract becomes a Home Assistant device.

### Authentication

Gateway headers are fetched dynamically from UnipolMove's public
`/app/config/environment.json`. Session cookies (`MRHSession` and
`LastMRH_Session`) stay in memory inside a dedicated per-entry cookie jar. When
a session expires, the integration signs in again automatically; if your
password changes, Home Assistant prompts you to re-authenticate.

### Options

From **Settings -> Devices & services -> UnipolMove -> Configure** you can adjust:

- **Update interval** (1 to 24 hours, default 3 hours)
- **Movements history window** (Last month, Last 6 months, or Last 12 months; default Last 12 months)
- **Maximum invoices to fetch** (6 to 36, default 24)

## Entities

### Current Balance & Accrued Charges

| Entity | Description |
|---|---|
| **Unbilled total** | Total accrued balance queued for the next debit (€), with category and fee breakdown attributes |
| **Unbilled tolls** | Accrued highway toll charges not yet billed (€) |
| **Unbilled mobility services** | Accrued Area C, parking, and ferry charges not yet billed (€) |
| **Subscription fee** | Current cycle plan and device fees (€) |
| **Administrative credit** (diagnostic) | Available administrative or cashback credit (€) |
| **Next debit date** | Scheduled date of the upcoming SEPA or card debit |

### Spend & Transit Analytics

| Entity | Description |
|---|---|
| **Current month spend** | Total spend recorded in the current calendar month (€), split by category |
| **12-month spend** | Rolling 12-month spend (€), including monthly history by category for charts |
| **Average monthly spend** | Average monthly spend across active months in the last 12 months (€) |
| **Monthly transits** | Number of toll and mobility transits in the current calendar month |
| **12-month transits** | Rolling 12-month transit count, split by tolls, parking, Area C, ferries, and foreign trips |
| **Last transit amount** | Cost of the latest recorded transit (€), with full route, discount, plate, and recent transits list |
| **Last transit route** | Entry and exit stations or facility name of the latest transit |
| **Last transit date** | Date of the latest recorded transit |
| **Anomalous transits** | Number of transits flagged for verification (such as a missing entry tollbooth) |

### Invoices, Contract, Binary Sensors, Calendar & Controls

| Entity | Description |
|---|---|
| **Last invoice amount** | Latest invoice total (€), with issuer, status, PDF availability, and invoice history |
| **Last invoice status** | `paid`, `to_debit`, `unpaid`, or `payment_error` |
| **Unpaid balance** | Total open or failed invoice amount (€) |
| **Invoices issued** (diagnostic) | Number of invoices fetched |
| **Contract status** | `active`, `activating`, `suspended`, `ceased`, or `unknown` |
| **Active plan** | Commercial plan name with full device roster, license plates, payment method, and active conventions |
| **Active devices** | Number of active OBU transponders linked to the contract (with shipment tracking for pending deliveries) |
| **Open support tickets** | Number of open customer support tickets or toll dispute reports linked to the contract |
| **Anomalous transits** (`binary_sensor`) | Problem alert when one or more transits need verification |
| **Unpaid invoices** (`binary_sensor`) | Problem alert when an invoice or payment card has an open payment issue |
| **Payment card expiring** (`binary_sensor`) | Problem alert when the registered payment card is expiring soon or expired |
| **European toll coverage** (`binary_sensor`, diagnostic) | Indicates whether European toll coverage is enabled |
| **Direct debit (SDD)** (`binary_sensor`, diagnostic) | Indicates whether SEPA Direct Debit is active |
| **Calendar** (`calendar`) | Scheduled debit dates and invoice dates |
| **Refresh data** (`button`) | Triggers an immediate refresh from UnipolMove |

## Actions

| Action | Description |
|---|---|
| `unipolmove.refresh` | Immediately refreshes contract, balance, movements, devices, and invoices |
| `unipolmove.download_invoice_pdf` | Downloads an official invoice PDF into the media folder (default: `media/unipolmove/invoice_<number>.pdf`), outside `www`. Custom `output_path` must be a `.pdf` inside the media folder or `allowlist_external_dirs`; `www` is refused |
| `unipolmove.export_movements_pdf` | Generates and saves an official UnipolMove PDF expense report for a date range (optionally filtered by license plate) into `media/unipolmove/movements_<start>_<end>.pdf`, outside `www` |
| `unipolmove.export_movements_excel` | Generates and saves an official UnipolMove Excel spreadsheet (`.xlsx`/`.xls`) for a date range (optionally filtered by license plate) into `media/unipolmove/movements_<start>_<end>.xlsx`, outside `www` |

All integration endpoints are strictly read-only against your UnipolMove
account, and all actions are restricted to administrators. Automations and
scripts continue to work normally.

## Lovelace card

The **UnipolMove** card (`custom:unipolmove-card`) registers automatically with
no manual Lovelace resource needed. Open **Edit dashboard -> Add card** and
search for **UnipolMove**.

- Built entirely on Home Assistant design tokens so it adapts seamlessly to
  light mode, dark mode, custom themes, sections grids, and mobile screens.
- Features a native tile header, semantic alerts (unpaid invoices, anomalous
  transits, and dismissible expiring card warnings), optional scrollable entity
  badges, an interactive framed bar chart with `6M`, `12M`, and `Year` views
  across **Spend** (stacked by Tolls, Parking, and Area C / Ferry), **Transits**,
  and **Invoices**, per-vehicle filtering on multi-vehicle contracts (synced
  between the chart and the **Transits** sheet), configurable quick metric tiles,
  and a 4-item bottom bar opening a tabbed native `<dialog>` (desktop modal,
  mobile bottom sheet) for **Transits**, **Invoices**, **Devices**, and
  **Contract**.
- Includes a visual `<ha-form>` editor with a UnipolMove device selector,
  custom title, subtitle, icon, accent color, default tab, compact toggle,
  entity badge picker, and per-tile toggles.

<details>
<summary>YAML configuration example</summary>

```yaml
type: custom:unipolmove-card
device_id: <device id>       # optional: auto-picks the first UnipolMove contract if omitted
title: Highway Toll          # optional
subtitle: Family Vehicles    # optional (defaults to active plan and license plates)
icon: mdi:highway            # optional
color: blue                  # optional HA UI color token
default_tab: spend           # optional: spend | transits | invoices
vehicle: AB123CD             # optional: pre-filter chart and transits to one license plate
compact: false               # optional (default false)
hide_card_alert: false       # optional: hide payment card expiry alert (default false)
badges: []                   # optional: list of UnipolMove sensor/binary_sensor entity IDs
info_cards:                  # optional: unbilled, last_movement, month_spend, yearly_spend
  - unbilled
  - last_movement
```

</details>

### Frontend cache

Right after installing or updating, hard-reload your browser (**Ctrl+Shift+R**,
or **Cmd+Shift+R** on macOS) or clear the Home Assistant companion app frontend
cache if the card does not show up immediately.

## Updates

The integration polls the UnipolMove API every **3 hours** by default
(configurable between 1 and 24 hours). If the portal does not answer, it tries
again after 30 seconds and then at increasing intervals, up to 10 minutes. If
only some sections are missing, the related entities become unavailable and the
others keep working.

The last contract data, including movements and license plates, is saved in Home
Assistant's private `.storage` folder. After a restart, entities show it right
away while fresh data is fetched in the background. The saved data is deleted
when you remove the integration.

## Troubleshooting

### Sign-in errors

| Message | What to do |
|---|---|
| **Invalid email or password** | Verify your credentials on [unipolmove.it](https://www.unipolmove.it/app/login). |
| **The password is correct but expired or temporary** | Change it on [unipolmove.it](https://www.unipolmove.it/app/login), then enter the new one. |
| **The portal answered with an error unrelated to the password** | The portal is probably down or under maintenance. Try again later. |
| **Unable to reach the UnipolMove portal** | Check Home Assistant's internet connection and try again. |
| **The specified contract ID could not be loaded** | Check your contract code (such as `P000000000`) in the UnipolMove portal profile. |
| **Unexpected error** | The portal may have changed. Open an issue with diagnostics attached. |

### Reporting a problem

Open an [issue](https://github.com/fabioscarparo/ha-unipolmove/issues)
with the error details and your **diagnostics** file (**Settings -> Devices &
services -> UnipolMove -> ⋮ -> Download diagnostics**). Diagnostics
automatically redacts credentials, emails, names, and payment details, and
consistently anonymizes contract IDs, OBU serials, license plates, invoice
numbers, and document IDs.

## Languages

Entity names, setup, options, calendar events, actions, card strings, and
errors follow each user's Home Assistant language (**English** and **Italian**).

## Contributing

Architecture details, local account verification instructions, and test
commands are documented in [CONTRIBUTING.md](CONTRIBUTING.md).

## Disclaimer

This is an unofficial integration and is not affiliated with, endorsed by, or
supported by UnipolMove or UnipolTech S.p.A.

## License

MIT, see [LICENSE](LICENSE).
