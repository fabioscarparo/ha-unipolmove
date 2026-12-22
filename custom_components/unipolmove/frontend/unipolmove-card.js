/*
 * UnipolMove Card for Home Assistant Lovelace
 *
 * Served directly by the UnipolMove integration (see lovelace_card.py): no manual
 * Lovelace resource configuration required.
 *
 * Architecture & visual language:
 *   - Compact, fixed-rhythm dashboard card face built on Home Assistant tokens:
 *       1. Tile header (36px tinted icon, 14px title, 12px plan/plate status)
 *       2. Actionable alerts (12% semantic tint with inline sheet actions)
 *       3. Optional scrollable bordered status chips (32px HA badges)
 *       4. Framed mobility stage (12% tinted canvas with floating header pills,
 *          stacked CIE LAB-shaded bar chart for Spend / Transits / Invoices,
 *          and proportional category split bar)
 *       5. Native 42px segmented switcher (Spend / Transits / Invoices)
 *       6. Configurable 2x2 soft-tinted 58px quick metric tiles
 *       7. 4-item bottom icon menu opening tabbed native <dialog> sheets
 *   - Tabbed native <dialog> (580px desktop modal / 85dvh mobile bottom sheet)
 *     for Transits (unbilled breakdown + category filters + expandable trips),
 *     Invoices (12-month summary + expandable bills), Devices (per-OBU SVG ring
 *     gauges, plates, and conventions), and Contract (plan, billing, and services).
 *
 * Plain web component in one file, zero dependencies.
 */
(() => {
"use strict";

const VERSION = "1.0.1";
const CARD_TAG = "unipolmove-card";
const EDITOR_TAG = "unipolmove-card-editor";
const INTEGRATION_DOMAIN = "unipolmove";
const URL_SETUP = "/_my_redirect/config_flow_start?domain=unipolmove";
const URL_INTEGRATION = "/config/integrations/integration/unipolmove";
const CARD_DISMISS_STORAGE_KEY = "unipolmove_card_dismissed_expiry";

const ALL_INFO_CARDS = ["unbilled", "last_movement", "month_spend", "yearly_spend"];
const DEFAULT_INFO_CARDS = ["unbilled", "last_movement"];
const SPEND_CATS = ["toll", "parking", "other_mob"];

const HA_COLORS = new Set([
  "primary",
  "accent",
  "red",
  "pink",
  "purple",
  "deep-purple",
  "indigo",
  "blue",
  "light-blue",
  "cyan",
  "teal",
  "green",
  "light-green",
  "lime",
  "yellow",
  "amber",
  "orange",
  "deep-orange",
  "brown",
  "light-grey",
  "grey",
  "dark-grey",
  "blue-grey",
  "black",
  "white",
  "disabled",
]);

const KEY_ICONS = {
  unbilled_total: "mdi:cash-clock",
  unbilled_tolls: "mdi:highway",
  unbilled_mobility: "mdi:parking",
  subscription_fee: "mdi:calendar-month-outline",
  administrative_credit: "mdi:wallet-outline",
  next_debit_date: "mdi:calendar-clock",
  current_month_spend: "mdi:currency-eur",
  yearly_spend: "mdi:chart-bar",
  average_monthly_spend: "mdi:chart-line",
  monthly_transits: "mdi:counter",
  yearly_transits: "mdi:map-marker-distance",
  last_movement_amount: "mdi:road-variant",
  last_movement_route: "mdi:sign-direction",
  last_movement_date: "mdi:calendar-today",
  anomaly_movements_count: "mdi:alert-outline",
  last_invoice_amount: "mdi:receipt-text-outline",
  last_invoice_status: "mdi:receipt-text",
  unpaid_balance: "mdi:cash-remove",
  invoice_count: "mdi:file-document-multiple-outline",
  contract_status: "mdi:check-decagram-outline",
  active_plan: "mdi:file-certificate-outline",
  active_devices: "mdi:car-multiple",
  open_support_tickets: "mdi:lifebuoy",
  anomaly_movements: "mdi:alert-outline",
  unpaid_invoices: "mdi:receipt-text-clock-outline",
  payment_card_expiring: "mdi:credit-card-clock-outline",
  european_toll: "mdi:earth",
  direct_debit_active: "mdi:bank-check",
};

const KNOWN_KEYS = [
  "unbilled_total",
  "unbilled_tolls",
  "unbilled_mobility",
  "subscription_fee",
  "administrative_credit",
  "next_debit_date",
  "current_month_spend",
  "yearly_spend",
  "average_monthly_spend",
  "monthly_transits",
  "yearly_transits",
  "last_movement_amount",
  "last_movement_route",
  "last_movement_date",
  "anomaly_movements_count",
  "last_invoice_amount",
  "last_invoice_status",
  "unpaid_balance",
  "invoice_count",
  "contract_status",
  "active_plan",
  "active_devices",
  "open_support_tickets",
  "anomaly_movements",
  "unpaid_invoices",
  "payment_card_expiring",
  "european_toll",
  "direct_debit_active",
  "refresh_data",
  "calendar",
];

const SHEETS = [
  { id: "transits", icon: "mdi:highway", key: "sheet_transits" },
  { id: "invoices", icon: "mdi:receipt-text-outline", key: "sheet_invoices" },
  { id: "devices", icon: "mdi:car-multiple", key: "sheet_devices" },
  { id: "contract", icon: "mdi:file-certificate-outline", key: "sheet_contract" },
];

// ---------------------------------------------------------------------------
// Translations (English default, Italian localized)
// ---------------------------------------------------------------------------
const STRINGS = {
  en: {
    card_name: "UnipolMove",
    card_description: "Electronic toll balance, transit history, monthly spend, OBU devices, and invoices.",
    setup_title: "Configure UnipolMove Card",
    setup_hint: "Set up the UnipolMove integration or choose a contract in the card editor.",
    setup_action: "Set up",
    ask_admin: "Ask an administrator to configure the integration.",
    unavailable: "Unavailable",
    offline_title: "Contract unavailable",
    offline_text: "Check the UnipolMove integration connection or sign in again.",
    waiting_title: "Waiting for UnipolMove data",
    waiting_text: "Contract data appears right after the first integration update.",
    waiting_short: "Waiting for data",
    open_integration: "Open integration",
    mode_spend: "Spend",
    mode_transits: "Transits",
    mode_invoices: "Invoices",
    sheet_transits: "Transits",
    sheet_invoices: "Invoices",
    sheet_devices: "Devices",
    sheet_contract: "Contract",
    quick_unbilled: "To be debited",
    quick_last_movement: "Last transit",
    quick_month_spend: "This month",
    quick_yearly_spend: "12-month spend",
    avg_short: "avg/mo",
    debit_short: "Debit",
    trips_short: "trips",
    trip_singular: "trip",
    status_active: "Active",
    status_activating: "Activating",
    status_suspended: "Suspended",
    status_ceased: "Ceased",
    status_unknown: "Unknown",
    inv_paid: "Paid",
    inv_to_debit: "Scheduled",
    inv_unpaid: "Unpaid",
    inv_payment_error: "Payment error",
    mov_billed: "Billed",
    mov_to_bill: "Unbilled",
    mov_to_verify: "Verify",
    mov_under_review: "In review",
    mov_refunded: "Refunded",
    mov_error: "Error",
    cat_toll: "Tolls",
    cat_parking: "Parking",
    cat_area_c: "Area C",
    cat_ferry: "Ferry",
    cat_other_mob: "Area C & Ferry",
    cat_cashback: "Cashback",
    cat_other: "Other",
    filter_all: "All",
    filter_all_vehicles: "All vehicles",
    vehicle_filter_label: "Filter by vehicle",
    filter_anomalies: "Anomalies",
    alert_unpaid: "Unpaid invoice or payment issue",
    alert_anomalies: "Anomalous transits to verify",
    alert_card_expiring: "Payment card expiring soon",
    alert_card_expired: "Payment card expired",
    alert_view: "View",
    alert_partial: "Some UnipolMove data is unavailable",
    alert_partial_text: "The portal did not return everything at the last update.",
    alert_review: "Review",
    alert_details: "Details",
    alert_dismiss: "Dismiss alert",
    expiry_label: "Expires",
    chart_label_spend: "Monthly spend by mobility category",
    chart_label_transits: "Monthly toll and mobility transits",
    chart_label_invoices: "Monthly invoice amounts",
    chart_empty: "No history available yet for the selected period.",
    range_6m: "6M",
    range_12m: "12M",
    range_year: "Year",
    prev_year: "Previous year",
    next_year: "Next year",
    clear_selection: "Show full period",
    total_label: "Total",
    transits_label: "Transits",
    avg_trip_label: "Avg per trip",
    invoice_label: "Invoice",
    group_unbilled: "Unbilled balance breakdown",
    group_recent_transits: "Recent transits",
    group_invoices_summary: "Billing summary",
    group_invoices_history: "Invoice history",
    group_devices_roster: "Transponders & vehicles",
    group_contract_plan: "Plan & coverage",
    group_contract_billing: "Payment & billing",
    group_contract_services: "Active services & conventions",
    group_contract_tickets: "Support tickets",
    summary_yearly_spend: "12-month spend",
    summary_avg_month: "Monthly average",
    summary_open_balance: "Open balance",
    summary_devices_active: "{active} of {total} active devices",
    summary_europe_on: "Italy & Europe coverage enabled",
    summary_europe_off: "Italy coverage",
    summary_plan_active: "Contract active",
    summary_plan_issue: "Attention required",
    row_tolls_unbilled: "Highway tolls",
    row_parking_unbilled: "Parking",
    row_area_c_unbilled: "Area C",
    row_ferry_unbilled: "Ferries",
    row_subscription_fee: "Subscription & device fees",
    row_other_charges: "Other charges",
    row_admin_credit: "Administrative credit",
    row_total_unbilled: "Total to be debited",
    row_route: "Route / facility",
    row_datetime: "Date & time",
    row_plate: "License plate",
    row_device: "Device serial",
    row_category: "Category",
    row_status: "Status",
    row_discount: "Discount applied",
    row_invoice_ref: "Invoice number",
    row_merchant: "Issuer",
    row_country: "Country",
    row_doc_type: "Document type",
    row_pdf_status: "PDF status",
    pdf_available: "Available",
    pdf_processing: "Processing",
    device_car: "Car",
    device_motorcycle: "Motorcycle",
    device_status_active: "Active",
    device_status_suspended: "Suspended",
    device_status_shipping: "Shipping",
    device_status_to_validate: "To validate",
    device_status_to_activate: "To activate",
    device_status_ceased: "Ceased",
    device_pan: "PAN",
    device_services: "Extra services",
    device_conventions: "Conventions",
    device_tracking: "Shipment",
    contract_id_label: "Contract ID",
    contract_plan_label: "Active plan",
    contract_package_label: "Package type",
    contract_price_label: "Monthly fee",
    contract_europe_label: "European toll",
    contract_mixed_label: "Mixed business/private use",
    contract_payment_label: "Payment method",
    contract_card_expiry_label: "Card expiry",
    contract_next_debit_label: "Next scheduled debit",
    contract_credit_label: "Administrative credit",
    contract_tickets_label: "Open support tickets",
    ticket_status_open: "Open",
    ticket_status_in_progress: "In progress",
    ticket_status_missing_docs: "Docs required",
    ticket_status_pending_update: "Pending update",
    ticket_status_closed_resolved: "Resolved",
    ticket_status_closed_rejected: "Closed",
    ticket_status_closed: "Closed",
    ticket_status_expired: "Expired",
    pay_sdd: "SEPA Direct Debit (SDD)",
    pay_credit_card: "Credit / debit card",
    pay_unknown: "Not specified",
    yes_label: "Yes",
    no_label: "No",
    chip_on: "Active",
    chip_off: "Off",
    no_transits: "No transits match this filter.",
    no_invoices: "No invoices available yet.",
    no_devices: "No devices registered on this contract.",
    no_services: "No active conventions reported.",
    close: "Close",
    editor_device: "UnipolMove Contract",
    editor_title: "Custom name (optional)",
    editor_subtitle: "Custom subtitle (optional)",
    editor_icon: "Icon",
    editor_color: "Accent color",
    editor_default_tab: "Initial chart view",
    editor_vehicle: "Default vehicle (plate, optional)",
    editor_compact: "Compact mode",
    editor_hide_card_alert: "Hide payment card expiry alert",
    editor_badges_section: "Top badges",
    editor_info_cards_section: "Info cards below chart",
  },
  it: {
    card_name: "UnipolMove",
    card_description: "Saldo telepedaggio, storico transiti, spesa mensile, dispositivi OBU e fatture.",
    setup_title: "Configura la card UnipolMove",
    setup_hint: "Configura l'integrazione UnipolMove o scegli il contratto nell'editor della card.",
    setup_action: "Configura",
    ask_admin: "Chiedi a un amministratore di configurare l'integrazione.",
    unavailable: "Non disponibile",
    offline_title: "Contratto non disponibile",
    offline_text: "Controlla la connessione dell'integrazione UnipolMove o riautentica l'account.",
    waiting_title: "In attesa dei dati UnipolMove",
    waiting_text: "I dati del contratto compaiono subito dopo il primo aggiornamento.",
    waiting_short: "In attesa di dati",
    open_integration: "Apri integrazione",
    mode_spend: "Spesa",
    mode_transits: "Transiti",
    mode_invoices: "Fatture",
    sheet_transits: "Transiti",
    sheet_invoices: "Fatture",
    sheet_devices: "Dispositivi",
    sheet_contract: "Contratto",
    quick_unbilled: "Da addebitare",
    quick_last_movement: "Ultimo transito",
    quick_month_spend: "Questo mese",
    quick_yearly_spend: "Spesa 12 mesi",
    avg_short: "media/m",
    debit_short: "Addebito",
    trips_short: "transiti",
    trip_singular: "transito",
    status_active: "Attivo",
    status_activating: "In attivazione",
    status_suspended: "Sospeso",
    status_ceased: "Cessato",
    status_unknown: "Sconosciuto",
    inv_paid: "Pagata",
    inv_to_debit: "Da addebitare",
    inv_unpaid: "Non pagata",
    inv_payment_error: "Errore pagamento",
    mov_billed: "Fatturato",
    mov_to_bill: "Da fatturare",
    mov_to_verify: "Da verificare",
    mov_under_review: "In verifica",
    mov_refunded: "Rimborsato",
    mov_error: "Errore",
    cat_toll: "Pedaggi",
    cat_parking: "Parcheggi",
    cat_area_c: "Area C",
    cat_ferry: "Traghetti",
    cat_other_mob: "Area C e Traghetti",
    cat_cashback: "Cashback",
    cat_other: "Altro",
    filter_all: "Tutti",
    filter_all_vehicles: "Tutti i veicoli",
    vehicle_filter_label: "Filtra per veicolo",
    filter_anomalies: "Anomalie",
    alert_unpaid: "Fattura non pagata o errore addebito",
    alert_anomalies: "Transiti anomali da verificare",
    alert_card_expiring: "Carta di pagamento in scadenza",
    alert_card_expired: "Carta di pagamento scaduta",
    alert_view: "Vedi",
    alert_partial: "Alcuni dati UnipolMove non sono disponibili",
    alert_partial_text: "All'ultimo aggiornamento il portale non ha restituito tutto.",
    alert_review: "Verifica",
    alert_details: "Dettagli",
    alert_dismiss: "Ignora avviso",
    expiry_label: "Scadenza",
    chart_label_spend: "Spesa mensile per categoria",
    chart_label_transits: "Transiti mensili di telepedaggio e mobilità",
    chart_label_invoices: "Importi mensili fatture",
    chart_empty: "Nessuno storico disponibile per il periodo selezionato.",
    range_6m: "6M",
    range_12m: "12M",
    range_year: "Anno",
    prev_year: "Anno precedente",
    next_year: "Anno successivo",
    clear_selection: "Torna al periodo",
    total_label: "Totale",
    transits_label: "Transiti",
    avg_trip_label: "Media transito",
    invoice_label: "Fattura",
    group_unbilled: "Dettaglio importi da addebitare",
    group_recent_transits: "Transiti recenti",
    group_invoices_summary: "Riepilogo fatture",
    group_invoices_history: "Storico fatture",
    group_devices_roster: "Dispositivi e targhe",
    group_contract_plan: "Piano e copertura",
    group_contract_billing: "Pagamento e fatturazione",
    group_contract_services: "Servizi e convenzioni attive",
    group_contract_tickets: "Segnalazioni di assistenza",
    summary_yearly_spend: "Spesa 12 mesi",
    summary_avg_month: "Media mensile",
    summary_open_balance: "Saldo insoluto",
    summary_devices_active: "{active} di {total} dispositivi attivi",
    summary_europe_on: "Copertura Italia ed Europa attiva",
    summary_europe_off: "Copertura Italia",
    summary_plan_active: "Contratto attivo",
    summary_plan_issue: "Richiede attenzione",
    row_tolls_unbilled: "Pedaggi autostradali",
    row_parking_unbilled: "Parcheggi",
    row_area_c_unbilled: "Area C",
    row_ferry_unbilled: "Traghetti",
    row_subscription_fee: "Canone e dispositivi",
    row_other_charges: "Altre spese",
    row_admin_credit: "Credito amministrativo",
    row_total_unbilled: "Totale da addebitare",
    row_route: "Tratta / struttura",
    row_datetime: "Data e ora",
    row_plate: "Targa",
    row_device: "Seriale dispositivo",
    row_category: "Categoria",
    row_status: "Stato",
    row_discount: "Sconto applicato",
    row_invoice_ref: "Numero fattura",
    row_merchant: "Emittente",
    row_country: "Paese",
    row_doc_type: "Tipo documento",
    row_pdf_status: "Stato PDF",
    pdf_available: "Disponibile",
    pdf_processing: "In elaborazione",
    device_car: "Auto",
    device_motorcycle: "Moto",
    device_status_active: "Attivo",
    device_status_suspended: "Sospeso",
    device_status_shipping: "In spedizione",
    device_status_to_validate: "Da validare",
    device_status_to_activate: "Da attivare",
    device_status_ceased: "Cessato",
    device_pan: "PAN",
    device_services: "Servizi aggiuntivi",
    device_conventions: "Convenzioni",
    device_tracking: "Spedizione",
    contract_id_label: "Codice contratto",
    contract_plan_label: "Piano attivo",
    contract_package_label: "Tipologia pacchetto",
    contract_price_label: "Canone mensile",
    contract_europe_label: "Telepedaggio europeo",
    contract_mixed_label: "Uso promiscuo",
    contract_payment_label: "Metodo di pagamento",
    contract_card_expiry_label: "Scadenza carta",
    contract_next_debit_label: "Prossimo addebito",
    contract_credit_label: "Credito amministrativo",
    contract_tickets_label: "Segnalazioni aperte",
    ticket_status_open: "Aperta",
    ticket_status_in_progress: "In lavorazione",
    ticket_status_missing_docs: "Documenti mancanti",
    ticket_status_pending_update: "In modifica",
    ticket_status_closed_resolved: "Chiusa",
    ticket_status_closed_rejected: "Chiusa",
    ticket_status_closed: "Chiusa",
    ticket_status_expired: "Scaduta",
    pay_sdd: "Addebito diretto SEPA (SDD)",
    pay_credit_card: "Carta di credito / debito",
    pay_unknown: "Non specificato",
    yes_label: "Sì",
    no_label: "No",
    chip_on: "Attivo",
    chip_off: "Off",
    no_transits: "Nessun transito per questo filtro.",
    no_invoices: "Nessuna fattura disponibile.",
    no_devices: "Nessun dispositivo registrato.",
    no_services: "Nessuna convenzione attiva rilevata.",
    close: "Chiudi",
    editor_device: "Contratto UnipolMove",
    editor_title: "Nome personalizzato (opzionale)",
    editor_subtitle: "Sottotitolo personalizzato (opzionale)",
    editor_icon: "Icona",
    editor_color: "Colore accento",
    editor_default_tab: "Vista grafico iniziale",
    editor_vehicle: "Veicolo predefinito (targa, opzionale)",
    editor_compact: "Modalità compatta",
    editor_hide_card_alert: "Nascondi avviso scadenza carta",
    editor_badges_section: "Badge in alto",
    editor_info_cards_section: "Card info sotto il grafico",
  },
};

// ---------------------------------------------------------------------------
// Bounded Intl caches, escaping, and formatting helpers
// ---------------------------------------------------------------------------
const _nfCache = new Map();
const _dfCache = new Map();

function navigateTo(path) {
  history.pushState(null, "", path);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
}

function escapeHtml(val) {
  return String(val ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function getLang(hass) {
  const raw = (hass?.locale?.language || hass?.language || "en").toLowerCase();
  return raw.startsWith("it") ? "it" : "en";
}

function getStrings(hass) {
  return STRINGS[getLang(hass)] || STRINGS.en;
}

function resolveLocaleTag(hass) {
  const lang = hass?.locale?.language || hass?.language || "en-US";
  switch (hass?.locale?.number_format) {
    case "comma_decimal":
      return "en-US";
    case "decimal_comma":
      return "de-DE";
    case "space_comma":
      return "fr-FR";
    case "quote_decimal":
      return "de-CH";
    case "system":
      return undefined;
    default:
      return lang;
  }
}

function fmtNum(hass, value, maxDecimals = 2, minDecimals = 0) {
  if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) {
    return "-";
  }
  const num = Number(value);
  const locale = resolveLocaleTag(hass);
  const grouping = hass?.locale?.number_format !== "none";
  const key = `${locale || "sys"}|${minDecimals}|${maxDecimals}|${grouping ? 1 : 0}`;
  try {
    let nf = _nfCache.get(key);
    if (!nf) {
      if (_nfCache.size >= 64) _nfCache.clear();
      nf = new Intl.NumberFormat(locale, {
        minimumFractionDigits: minDecimals,
        maximumFractionDigits: maxDecimals,
        useGrouping: grouping,
      });
      _nfCache.set(key, nf);
    }
    return nf.format(num);
  } catch {
    return num.toFixed(maxDecimals);
  }
}

function fmtMoney(hass, value) {
  if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) {
    return "-";
  }
  return `${fmtNum(hass, value, 2, 2)} €`;
}

function fmtPercent(hass, value, total) {
  if (!total || value == null) return "-";
  const locale = resolveLocaleTag(hass);
  const key = `pct|${locale || "sys"}`;
  try {
    let nf = _nfCache.get(key);
    if (!nf) {
      if (_nfCache.size >= 64) _nfCache.clear();
      nf = new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 0 });
      _nfCache.set(key, nf);
    }
    return nf.format(value / total);
  } catch {
    return `${Math.round((value / total) * 100)}%`;
  }
}

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

function fmtDate(hass, isoStr, opts = { day: "numeric", month: "short", year: "numeric" }) {
  if (!isoStr || typeof isoStr !== "string") return "-";
  const clean = isoStr.slice(0, 10);
  const parts = clean.split("-").map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return isoStr;
  const d = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2], 12, 0, 0));
  const lang = hass?.locale?.language || hass?.language || "en-US";
  const tz = hass?.locale?.time_zone === "server" ? hass?.config?.time_zone : undefined;
  const key = `${lang}|${tz || ""}|${opts.day || ""}|${opts.month || ""}|${opts.year || ""}`;
  try {
    let df = _dfCache.get(key);
    if (!df) {
      if (_dfCache.size >= 64) _dfCache.clear();
      df = new Intl.DateTimeFormat(lang, {
        ...opts,
        ...(tz ? { timeZone: tz } : {}),
      });
      _dfCache.set(key, df);
    }
    return df.format(d);
  } catch {
    return clean;
  }
}

function fmtMonthNum(hass, monthNum, year, style = "short") {
  const m = Number(monthNum);
  if (!m || m < 1 || m > 12) return "-";
  const y = Number(year) || 2026;
  const iso = `${y}-${String(m).padStart(2, "0")}-15`;
  return capitalize(fmtDate(hass, iso, { month: style }));
}

function isUsableState(stateObj) {
  if (!stateObj) return false;
  if (stateObj.attributes?.restored === true) return false;
  return stateObj.state !== "unavailable" && stateObj.state !== "unknown" && stateObj.state !== "";
}

function numState(stateObj) {
  if (!isUsableState(stateObj)) return null;
  const n = Number(stateObj.state);
  return Number.isFinite(n) ? n : null;
}

function fireEvent(node, type, detail = {}) {
  node.dispatchEvent(
    new CustomEvent(type, {
      bubbles: true,
      composed: true,
      detail,
    })
  );
}

// ---------------------------------------------------------------------------
// Colors: Home Assistant CIE LAB perceptual shading (Kn = 18)
// ---------------------------------------------------------------------------
function parseColor(str, fallback = [33, 150, 243]) {
  const s = (str || "").trim();
  let m = s.match(/^#([0-9a-f]{3,8})$/i);
  if (m) {
    let h = m[1];
    if (h.length <= 4) h = [...h].map((c) => c + c).join("");
    return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  }
  m = s.match(/^rgba?\(([^)]+)\)$/i);
  if (m) return m[1].split(/[\s,/]+/).slice(0, 3).map(Number);
  return fallback;
}

const _lin = (c) => ((c /= 255) <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const _gam = (c) => 255 * (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);
const _f = (t) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116);
const _fi = (t) => (t > 0.206893 ? t ** 3 : (t - 16 / 116) / 7.787);

function rgbToLab([r, g, b]) {
  [r, g, b] = [_lin(r), _lin(g), _lin(b)];
  const x = _f((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047);
  const y = _f(0.2126 * r + 0.7152 * g + 0.0722 * b);
  const z = _f((0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883);
  return [116 * y - 16, 500 * (x - y), 200 * (y - z)];
}

function labToRgb([l, a, bb]) {
  const y = (l + 16) / 116;
  const X = 0.95047 * _fi(a / 500 + y);
  const Y = _fi(y);
  const Z = 1.08883 * _fi(y - bb / 200);
  const r = _gam(3.2406 * X - 1.5372 * Y - 0.4986 * Z);
  const g = _gam(-0.9689 * X + 1.8758 * Y + 0.0415 * Z);
  const b = _gam(0.0557 * X - 0.204 * Y + 1.057 * Z);
  return [r, g, b].map((v) => Math.round(Math.min(255, Math.max(0, v))));
}

function labShade(rgb, index, darkMode) {
  if (!index) return rgb;
  const lab = rgbToLab(rgb);
  lab[0] += (darkMode ? 18 : -18) * index;
  return labToRgb(lab);
}

function rgbCss(rgb, alpha) {
  return alpha === undefined ? `rgb(${rgb.join(",")})` : `rgba(${rgb.join(",")},${alpha})`;
}

function niceScale(min, max, steps = 4) {
  if (max - min <= 0) max = min + 1;
  const raw = (max - min) / steps;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const n = raw / mag;
  const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
  const lo = Math.floor(min / step + 1e-9) * step;
  const hi = Math.ceil(max / step - 1e-9) * step;
  const ticks = [];
  for (let v = lo; v <= hi + step / 2; v += step) {
    ticks.push(Math.abs(v) < step / 1e6 ? 0 : v);
  }
  return { min: lo, max: hi, ticks };
}

function barSegmentPath(x, barW, y0, y1, rgb, roundTop) {
  const h = Math.abs(y1 - y0);
  const yy = Math.min(y0, y1);
  if (h < 2) {
    return `<rect x="${x.toFixed(1)}" y="${yy.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(h, 0.5).toFixed(1)}" fill="${rgbCss(rgb)}"/>`;
  }
  const inset = 0.75;
  const L = x + inset;
  const R = x + barW - inset;
  const T = yy + inset;
  const B = yy + h - inset;
  const r = Math.max(0, Math.min(4, (R - L) / 2, (B - T) / 2));
  const rs = roundTop ? r : 0;
  const d =
    `M${L.toFixed(1)},${(T + rs).toFixed(1)}` +
    (rs ? `Q${L.toFixed(1)},${T.toFixed(1)} ${(L + rs).toFixed(1)},${T.toFixed(1)}` : "") +
    `L${(R - rs).toFixed(1)},${T.toFixed(1)}` +
    (rs ? `Q${R.toFixed(1)},${T.toFixed(1)} ${R.toFixed(1)},${(T + rs).toFixed(1)}` : "") +
    `L${R.toFixed(1)},${B.toFixed(1)}L${L.toFixed(1)},${B.toFixed(1)}Z`;
  return `<path d="${d}" fill="${rgbCss(rgb, 0.5)}" stroke="${rgbCss(rgb)}" stroke-width="1.5" stroke-linejoin="round"/>`;
}

function ringGaugeHtml(pct, size, stroke, tone, innerHtml, ariaLabel, customColor = "") {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const val = Math.max(0, Math.min(100, Number(pct) || 0));
  const dash = ((c * val) / 100).toFixed(2);
  const styleAttr = customColor
    ? `width:${size}px;height:${size}px;--tone:${escapeHtml(customColor)}`
    : `width:${size}px;height:${size}px`;
  return `
    <div class="ring ${escapeHtml(tone)}" style="${styleAttr}" role="img" aria-label="${escapeHtml(ariaLabel)}">
      <svg viewBox="0 0 ${size} ${size}" aria-hidden="true">
        <circle class="ring-track" cx="${size / 2}" cy="${size / 2}" r="${r.toFixed(2)}" stroke-width="${stroke}"></circle>
        <circle class="ring-value" cx="${size / 2}" cy="${size / 2}" r="${r.toFixed(2)}" stroke-width="${stroke}"
          stroke-dasharray="${dash} ${c.toFixed(2)}" transform="rotate(-90 ${size / 2} ${size / 2})"></circle>
      </svg>
      <div class="ring-inner">${innerHtml}</div>
    </div>
  `;
}

// ---------------------------------------------------------------------------
// Card & Sheet Styles (Home Assistant Design System Tokens)
// ---------------------------------------------------------------------------
const CARD_STYLES = `
  :host {
    display: block;
    --card-accent: var(--blue-color, #2196f3);
    --tile-color: var(--card-accent);
    --radius: var(--ha-card-features-border-radius, var(--ha-border-radius-lg, 12px));
  }

  *, *::before, *::after {
    box-sizing: border-box;
  }

  ha-card {
    height: 100%;
    overflow: hidden;
  }

  .card {
    display: flex;
    flex-direction: column;
    gap: var(--ha-space-3, 12px);
    padding: 0 var(--ha-space-3, 12px) var(--ha-space-3, 12px);
    container-type: inline-size;
    font-family: var(--ha-font-family-body, Roboto, Noto, sans-serif);
    color: var(--primary-text-color, #212121);
    -webkit-font-smoothing: antialiased;
  }

  button {
    font: inherit;
    color: inherit;
    background: none;
    border: none;
    margin: 0;
    padding: 0;
    cursor: pointer;
  }

  button:focus-visible,
  [role="button"]:focus-visible {
    outline: 2px solid var(--card-accent);
    outline-offset: 2px;
    border-radius: var(--ha-border-radius-md, 8px);
  }

  .muted {
    color: var(--secondary-text-color, #727272);
  }

  /* ---------------------------------------------------------- tile header */
  .tile {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 64px;
    padding: var(--ha-space-3, 12px) var(--ha-space-1, 4px) 0;
  }

  .tile-main {
    flex: 1;
    min-width: 0;
    display: flex;
    align-items: center;
    gap: 10px;
    text-align: start;
    border-radius: var(--ha-border-radius-md, 8px);
  }

  .tile-icon {
    position: relative;
    flex: none;
    width: 36px;
    height: 36px;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: var(--ha-tile-icon-border-radius, var(--ha-border-radius-pill, 9999px));
    color: var(--tile-color);
    --mdc-icon-size: 24px;
  }

  .tile-icon::before {
    content: "";
    position: absolute;
    inset: 0;
    border-radius: inherit;
    background: var(--tile-color);
    opacity: 0.2;
    transition: opacity 180ms ease-in-out;
  }

  .tile-main:hover .tile-icon::before {
    opacity: 0.35;
  }

  .tile-icon > * {
    position: relative;
  }

  .tile-icon .badge {
    position: absolute;
    top: -3px;
    right: -3px;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--badge-bg, var(--error-color, #db4437));
    color: var(--text-primary-color, #ffffff);
    --mdc-icon-size: 12px;
  }

  .tile-info {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }

  .primary,
  .secondary {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .primary {
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: 20px;
    letter-spacing: 0.1px;
  }

  .secondary {
    font-size: var(--ha-font-size-s, 12px);
    line-height: 16px;
    letter-spacing: 0.4px;
    color: var(--secondary-text-color, #727272);
  }

  /* ---------------------------------------------------------- alerts */
  .alerts {
    display: flex;
    flex-direction: column;
    gap: var(--ha-space-2, 8px);
  }

  .alert {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    gap: var(--ha-space-2, 8px);
    padding: var(--ha-space-3, 12px);
    border-radius: var(--ha-border-radius-lg, 12px);
    overflow: hidden;
    --alert-color: var(--info-color, #039be5);
  }

  .alert::before {
    content: "";
    position: absolute;
    inset: 0;
    background: var(--alert-color);
    opacity: 0.12;
    pointer-events: none;
  }

  .alert > * {
    position: relative;
  }

  .alert > ha-icon {
    flex: none;
    color: var(--alert-color);
    --mdc-icon-size: 22px;
  }

  .alert-text {
    flex: 1 1 180px;
    min-width: 0;
    font-size: var(--ha-font-size-m, 14px);
    line-height: 20px;
    color: var(--primary-text-color, #212121);
  }

  .alert-title {
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: 20px;
  }

  .alert.warning {
    --alert-color: var(--warning-color, #ffa600);
  }

  .alert.error {
    --alert-color: var(--error-color, #db4437);
  }

  .alert-actions,
  .alert > .text-button {
    flex: none;
    display: flex;
    align-items: center;
    align-self: center;
    gap: 2px;
    margin-inline-start: auto;
  }

  .alert-dismiss {
    flex: none;
    width: 32px;
    height: 32px;
    margin-inline-end: -4px;
    border-radius: 50%;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    color: var(--secondary-text-color, #727272);
    --mdc-icon-size: 18px;
  }

  .alert-dismiss:hover {
    background: color-mix(in srgb, var(--primary-text-color, #212121) 10%, transparent);
    color: var(--primary-text-color, #212121);
  }

  .text-button {
    flex: none;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 4px;
    min-height: 36px;
    min-width: 36px;
    padding: 0 12px;
    border-radius: var(--ha-border-radius-pill, 9999px);
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    color: var(--card-accent);
    --mdc-icon-size: 18px;
  }

  .text-button:hover {
    background: color-mix(in srgb, var(--card-accent) 12%, transparent);
  }

  /* ---------------------------------------------------------- scrollable chips */
  .chips {
    display: flex;
    flex-wrap: nowrap;
    justify-content: flex-start;
    align-items: center;
    gap: var(--ha-space-2, 8px);
    overflow-x: auto;
    overscroll-behavior-x: contain;
    scrollbar-width: none;
    user-select: none;
    -webkit-user-select: none;
    --fade-start: 0px;
    --fade-end: 0px;
    -webkit-mask-image: linear-gradient(to right, transparent 0, #000 var(--fade-start), #000 calc(100% - var(--fade-end)), transparent 100%);
    mask-image: linear-gradient(to right, transparent 0, #000 var(--fade-start), #000 calc(100% - var(--fade-end)), transparent 100%);
  }

  .chips::-webkit-scrollbar {
    display: none;
  }

  .chips[data-more-start] {
    --fade-start: 28px;
  }

  .chips[data-more-end] {
    --fade-end: 28px;
  }

  .chips[data-dragging],
  .chips[data-dragging] * {
    cursor: grabbing;
  }

  .chip {
    position: relative;
    flex: none;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 32px;
    padding: 0 12px 0 8px;
    border-radius: var(--ha-badge-border-radius, 16px);
    border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color, #e0e0e0));
    font-size: var(--ha-font-size-s, 12px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: 1.2;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
    color: var(--primary-text-color, #212121);
    --mdc-icon-size: 18px;
    overflow: hidden;
  }

  .chip.no-icon {
    padding: 0 12px;
  }

  .chip ha-icon {
    color: var(--chip-color, var(--secondary-text-color, #727272));
  }

  .chip .label {
    color: var(--secondary-text-color, #727272);
    font-weight: var(--ha-font-weight-normal, 400);
  }

  .chip[aria-selected="true"],
  .chip[aria-pressed="true"] {
    border-color: var(--card-accent);
    --chip-color: var(--card-accent);
  }

  .chip[aria-selected="true"]::before,
  .chip[aria-pressed="true"]::before {
    content: "";
    position: absolute;
    inset: 0;
    background: var(--card-accent);
    opacity: 0.14;
  }

  .chip > * {
    position: relative;
  }

  button.chip:hover {
    background: color-mix(in srgb, var(--primary-text-color, #212121) 5%, transparent);
  }

  /* ---------------------------------------------------------- framed mobility stage */
  .stage-wrap {
    position: relative;
    height: 266px;
    border-radius: var(--ha-border-radius-lg, 12px);
    overflow: hidden;
    padding: 10px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .stage-wrap.has-vehicle-bar {
    height: 298px;
  }

  .vehicle-bar {
    flex: none;
    height: 24px;
    display: flex;
    align-items: center;
    gap: 6px;
    overflow-x: auto;
    scrollbar-width: none;
  }

  .vehicle-bar::-webkit-scrollbar {
    display: none;
  }

  .v-pill {
    flex: none;
    box-sizing: border-box;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    height: 24px;
    padding: 0 9px;
    border-radius: var(--ha-border-radius-pill, 9999px);
    background: var(--card-background-color, #ffffff);
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.2));
    font-size: var(--ha-font-size-xs, 11px);
    font-weight: var(--ha-font-weight-medium, 500);
    color: var(--secondary-text-color, #727272);
    white-space: nowrap;
    --mdc-icon-size: 14px;
    transition: background 120ms ease, color 120ms ease, border-color 120ms ease;
  }

  .v-pill:hover {
    color: var(--primary-text-color, #212121);
  }

  .v-pill[aria-pressed="true"] {
    background: var(--card-accent);
    border-color: var(--card-accent);
    color: var(--text-primary-color, #ffffff);
  }

  .stage-wrap::before {
    content: "";
    position: absolute;
    inset: 0;
    background: var(--disabled-color, #bdbdbd);
    opacity: 0.12;
    pointer-events: none;
  }

  .stage-wrap > * {
    position: relative;
  }

  .stage-tools {
    flex: none;
    height: 28px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    min-width: 0;
  }

  .stage-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 28px;
    min-width: 0;
    padding: 0 10px;
    border-radius: var(--ha-border-radius-pill, 9999px);
    background: var(--card-background-color, #ffffff);
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.14);
    font-size: var(--ha-font-size-s, 12px);
    font-weight: var(--ha-font-weight-medium, 500);
    font-variant-numeric: tabular-nums;
    color: var(--primary-text-color, #212121);
    white-space: nowrap;
    overflow: hidden;
  }

  .stage-pill span {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .stage-pill .label {
    color: var(--secondary-text-color, #727272);
    font-weight: var(--ha-font-weight-normal, 400);
  }

  .stage-pill.stepper {
    padding: 0 4px;
    gap: 2px;
  }

  .pill-nav {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 22px;
    height: 22px;
    border-radius: 50%;
    color: var(--secondary-text-color, #727272);
    --mdc-icon-size: 16px;
    flex: none;
  }

  .pill-nav:hover:not(:disabled) {
    background: color-mix(in srgb, var(--primary-text-color, #212121) 8%, transparent);
    color: var(--primary-text-color, #212121);
  }

  .pill-nav:disabled {
    opacity: 0.3;
    cursor: default;
  }

  .pill-clear {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 18px;
    height: 18px;
    margin-inline-end: -4px;
    border-radius: 50%;
    color: var(--secondary-text-color, #727272);
    --mdc-icon-size: 14px;
    flex: none;
  }

  .pill-clear:hover {
    background: color-mix(in srgb, var(--primary-text-color, #212121) 10%, transparent);
    color: var(--primary-text-color, #212121);
  }

  .range-pill {
    flex: none;
    display: inline-flex;
    align-items: center;
    gap: 2px;
    height: 28px;
    padding: 2px;
    border-radius: var(--ha-border-radius-pill, 9999px);
    background: var(--card-background-color, #ffffff);
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.14);
  }

  .range-btn {
    height: 24px;
    padding: 0 8px;
    border-radius: var(--ha-border-radius-pill, 9999px);
    font-size: var(--ha-font-size-s, 12px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: 24px;
    color: var(--secondary-text-color, #727272);
    transition: background 120ms ease, color 120ms ease;
    white-space: nowrap;
  }

  .range-btn:hover {
    color: var(--primary-text-color, #212121);
  }

  .range-btn[aria-checked="true"] {
    background: var(--card-accent);
    color: var(--text-primary-color, #ffffff);
  }

  .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex: none;
  }

  .chart {
    position: relative;
    flex: none;
    height: 168px;
    touch-action: pan-y;
  }

  .chart svg {
    display: block;
    overflow: visible;
  }

  .chart svg .ylab {
    text-anchor: end;
    fill: var(--secondary-text-color, #727272);
    font-size: var(--ha-font-size-s, 12px);
  }

  .chart svg .xlab {
    text-anchor: middle;
    fill: var(--secondary-text-color, #727272);
    font-size: var(--ha-font-size-s, 12px);
  }

  .chart svg .grid {
    stroke: var(--divider-color, rgba(127, 127, 127, 0.2));
    stroke-width: 1;
  }

  .chart svg .grid-zero {
    stroke: var(--divider-color, rgba(127, 127, 127, 0.35));
    stroke-width: 1;
  }

  .chart svg .hover-band {
    fill: var(--secondary-text-color, #727272);
    opacity: 0.08;
  }

  .chart svg .bar-col {
    transition: opacity 120ms ease;
  }

  .chart svg.has-hover .bar-col {
    opacity: 0.42;
  }

  .chart svg.has-hover .bar-col.is-active {
    opacity: 1;
  }

  .chart svg .hit {
    fill: transparent;
    cursor: default;
  }

  .tooltip {
    position: absolute;
    z-index: 2;
    pointer-events: none;
    white-space: nowrap;
    background: var(--ha-card-background, var(--card-background-color, #ffffff));
    border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.25));
    border-radius: var(--ha-border-radius-md, 8px);
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.18);
    padding: 8px 10px;
    font-size: var(--ha-font-size-s, 12px);
    line-height: 18px;
    color: var(--primary-text-color, #212121);
  }

  .tip-title {
    font-weight: var(--ha-font-weight-medium, 500);
    margin-bottom: 3px;
  }

  .tip-row {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .tip-marker {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex: none;
  }

  .tip-name {
    flex: 1;
    color: var(--secondary-text-color, #727272);
  }

  .tip-value {
    font-weight: var(--ha-font-weight-medium, 500);
    margin-inline-start: 14px;
    font-variant-numeric: tabular-nums;
  }

  .tip-total {
    border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.2));
    margin-top: 4px;
    padding-top: 4px;
  }

  .tip-total .tip-name {
    color: var(--primary-text-color, #212121);
    font-weight: var(--ha-font-weight-medium, 500);
  }

  .stage-footer {
    flex: none;
    height: 34px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }

  .split-bar {
    display: flex;
    gap: 2px;
    height: 6px;
    border-radius: var(--ha-border-radius-pill, 9999px);
    overflow: hidden;
  }

  .split-bar span {
    min-width: 3px;
    border-radius: 2px;
  }

  .split-bar .empty-bar {
    flex: 1;
    background: var(--divider-color, rgba(127, 127, 127, 0.2));
  }

  .band-strip {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    flex-wrap: nowrap;
    overflow: hidden;
  }

  .band-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-width: 0;
    font-size: var(--ha-font-size-s, 12px);
    line-height: 18px;
    font-variant-numeric: tabular-nums;
    color: var(--primary-text-color, #212121);
    padding: 2px 4px;
    border-radius: 6px;
    white-space: nowrap;
  }

  .band-pill:hover {
    background: color-mix(in srgb, var(--primary-text-color, #212121) 6%, transparent);
  }

  .band-pill .pct {
    color: var(--secondary-text-color, #727272);
  }

  @container (max-width: 460px) {
    .band-amt {
      display: none;
    }
  }

  .stage-empty {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 16px;
    text-align: center;
    color: var(--secondary-text-color, #727272);
    font-size: var(--ha-font-size-m, 14px);
    --mdc-icon-size: 32px;
  }

  /* ---------------------------------------------------------- segmented control (42px) */
  .segmented {
    position: relative;
    display: flex;
    gap: 4px;
    padding: 4px;
    height: 42px;
    border-radius: var(--radius);
  }

  .segmented::before {
    content: "";
    position: absolute;
    inset: 0;
    border-radius: inherit;
    background: var(--disabled-color, #bdbdbd);
    opacity: 0.2;
    pointer-events: none;
  }

  .option {
    position: relative;
    flex: 1 1 auto;
    min-width: 0;
    padding: 0 8px;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    border-radius: calc(var(--radius) - 4px);
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    color: var(--primary-text-color, #212121);
    --mdc-icon-size: 18px;
  }

  .option::before {
    content: "";
    position: absolute;
    inset: 0;
    border-radius: inherit;
    background: var(--card-accent);
    opacity: 0;
    transition: opacity 80ms ease-in-out;
  }

  .option:hover::before {
    opacity: 0.2;
  }

  .option[aria-checked="true"] {
    color: var(--text-primary-color, #ffffff);
  }

  .option[aria-checked="true"]::before {
    opacity: 1;
  }

  .option > * {
    position: relative;
  }

  .option span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  @container (max-width: 330px) {
    .option ha-icon {
      display: none;
    }
  }

  /* ---------------------------------------------------------- quick metric tiles */
  .quick {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--ha-space-2, 8px);
  }

  .quick.count-1 {
    grid-template-columns: minmax(0, 1fr);
  }

  .quick.count-3 > .quick-item:last-child {
    grid-column: 1 / -1;
  }

  @container (max-width: 280px) {
    .quick {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  .quick-item {
    position: relative;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 2px;
    min-width: 0;
    min-height: 58px;
    padding: var(--ha-space-2, 8px) var(--ha-space-3, 12px);
    border-radius: var(--radius);
    text-align: start;
    overflow: hidden;
  }

  .quick-item::before {
    content: "";
    position: absolute;
    inset: 0;
    background: var(--disabled-color, #bdbdbd);
    opacity: 0.2;
    pointer-events: none;
    transition: opacity 180ms ease-in-out;
  }

  .quick-item:hover::before {
    opacity: 0.3;
  }

  .quick-item > * {
    position: relative;
  }

  .quick-label {
    font-size: var(--ha-font-size-s, 12px);
    line-height: 16px;
    letter-spacing: 0.4px;
    color: var(--secondary-text-color, #727272);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .quick-row {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    column-gap: 6px;
    min-width: 0;
  }

  .quick-value {
    font-size: var(--ha-font-size-l, 16px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: 22px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .quick-sub {
    flex: none;
    max-width: 100%;
    margin-inline-start: auto;
    font-size: var(--ha-font-size-s, 12px);
    font-weight: var(--ha-font-weight-medium, 500);
    color: var(--secondary-text-color, #727272);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .quick-sub.ok {
    color: var(--success-color, #43a047);
  }

  .quick-sub.warn {
    color: var(--warning-color, #ffa600);
  }

  .quick-sub.err {
    color: var(--error-color, #db4437);
  }

  /* ---------------------------------------------------------- bottom sheet menu */
  .menu {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: var(--ha-space-1, 4px);
  }

  .menu-item {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: var(--ha-space-1, 4px);
    padding: var(--ha-space-2, 8px) 2px;
    border-radius: var(--radius);
    font-size: var(--ha-font-size-s, 12px);
    font-weight: var(--ha-font-weight-medium, 500);
    letter-spacing: 0.2px;
    color: var(--secondary-text-color, #727272);
    --mdc-icon-size: 22px;
    overflow: hidden;
  }

  .menu-item span {
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .menu-item ha-icon {
    color: var(--primary-text-color, #212121);
  }

  .menu-item:hover {
    background: color-mix(in srgb, var(--primary-text-color, #212121) 5%, transparent);
  }

  .menu-item .menu-dot {
    position: absolute;
    top: 6px;
    right: calc(50% - 17px);
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--dot-color, var(--warning-color, #ffa600));
  }

  /* ---------------------------------------------------------- native dialog / bottom sheet */
  dialog {
    width: min(580px, 95vw);
    max-height: min(85vh, 760px);
    height: min(80vh, 720px);
    padding: 0;
    border: none;
    overflow: hidden;
    border-radius: var(--ha-dialog-border-radius, var(--ha-border-radius-3xl, 24px));
    background: var(--ha-dialog-surface-background, var(--card-background-color, #ffffff));
    color: var(--primary-text-color, #212121);
    box-shadow: var(--ha-box-shadow-l, 0 16px 32px -6px rgba(0, 0, 0, 0.2));
    font-family: var(--ha-font-family-body, Roboto, Noto, sans-serif);
    -webkit-font-smoothing: antialiased;
    margin: auto;
  }

  dialog[open] {
    display: flex;
    flex-direction: column;
    animation: dialog-in var(--ha-animation-duration-normal, 250ms) ease-out;
  }

  dialog:modal {
    overscroll-behavior: contain;
  }

  dialog::backdrop {
    background: rgba(0, 0, 0, 0.36);
    overscroll-behavior: contain;
  }

  @keyframes dialog-in {
    from {
      opacity: 0;
      transform: scale(0.96);
    }
  }

  .dialog-header,
  .dialog-tabs {
    flex: none;
  }

  .dialog-header {
    display: flex;
    align-items: center;
    gap: var(--ha-space-2, 8px);
    padding: var(--ha-space-4, 16px) var(--ha-space-4, 16px) var(--ha-space-2, 8px) var(--ha-space-6, 24px);
  }

  .dialog-title {
    flex: 1;
    margin: 0;
    font-size: var(--ha-font-size-2xl, 24px);
    line-height: 1.2;
    font-weight: var(--ha-font-weight-normal, 400);
  }

  .icon-button {
    width: 40px;
    height: 40px;
    margin-block: -6px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--secondary-text-color, #727272);
    --mdc-icon-size: 24px;
  }

  .icon-button:hover {
    background: color-mix(in srgb, var(--primary-text-color, #212121) 8%, transparent);
  }

  .dialog-tabs {
    display: flex;
    gap: var(--ha-space-1, 4px);
    padding: var(--ha-space-1, 4px) var(--ha-space-6, 24px) var(--ha-space-3, 12px);
    overflow-x: auto;
    scrollbar-width: none;
    border-bottom: 1px solid var(--divider-color, rgba(0, 0, 0, 0.12));
  }

  .dialog-tabs .chip {
    flex: none;
  }

  .dialog-content {
    flex: 1;
    overflow-y: auto;
    padding: var(--ha-space-6, 24px);
    overscroll-behavior: contain;
  }

  .dialog-content > :first-child {
    margin-top: 0;
  }

  @media (max-width: 870px), (max-height: 500px) {
    dialog {
      width: 100vw;
      max-width: 100vw;
      margin: auto 0 0;
      height: 85dvh;
      max-height: 90dvh;
      border-radius: var(--ha-border-radius-2xl, 20px) var(--ha-border-radius-2xl, 20px) 0 0;
      padding-bottom: env(safe-area-inset-bottom, 0px);
    }
    .dialog-content {
      padding: var(--ha-space-4, 16px);
    }
    .dialog-header {
      padding: var(--ha-space-4, 16px) var(--ha-space-4, 16px) var(--ha-space-2, 8px);
    }
    .dialog-tabs {
      padding: var(--ha-space-1, 4px) var(--ha-space-4, 16px) var(--ha-space-3, 12px);
    }
    @keyframes dialog-in {
      from {
        transform: translateY(40px);
        opacity: 0;
      }
    }
  }

  /* ---------------------------------------------------------- sheet content patterns */
  .group {
    margin-top: var(--ha-space-4, 16px);
  }

  .group-title {
    margin: 0 0 var(--ha-space-1, 4px);
    font-size: var(--ha-font-size-s, 12px);
    font-weight: var(--ha-font-weight-medium, 500);
    letter-spacing: 0.4px;
    text-transform: uppercase;
    color: var(--secondary-text-color, #727272);
  }

  .group-rows {
    display: flex;
    flex-direction: column;
  }

  .row {
    display: flex;
    align-items: center;
    gap: var(--ha-space-3, 12px);
    min-height: 46px;
    border-bottom: 1px solid var(--divider-color, rgba(0, 0, 0, 0.12));
  }

  .group-rows > .row:last-child {
    border-bottom: none;
  }

  .row.total-row .row-name,
  .row.total-row .row-value {
    font-weight: var(--ha-font-weight-medium, 500);
    color: var(--primary-text-color, #212121);
  }

  .row-head {
    flex: 1;
    min-width: 0;
    display: flex;
    align-items: center;
    gap: var(--ha-space-4, 16px);
    min-height: 40px;
    text-align: start;
  }

  .row-icon {
    flex: none;
    color: var(--state-icon-color, #44739e);
    --mdc-icon-size: 22px;
  }

  .row-stack {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }

  .row-name {
    font-size: var(--ha-font-size-m, 14px);
    line-height: 20px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .row-sub {
    font-size: var(--ha-font-size-s, 12px);
    line-height: 16px;
    color: var(--secondary-text-color, #727272);
    font-variant-numeric: tabular-nums;
  }

  .row-value {
    flex: none;
    max-width: 52%;
    text-align: end;
    font-size: var(--ha-font-size-m, 14px);
    font-variant-numeric: tabular-nums;
    color: var(--secondary-text-color, #727272);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .row-value.strong {
    color: var(--primary-text-color, #212121);
    font-weight: var(--ha-font-weight-medium, 500);
  }

  .ring {
    position: relative;
    flex: none;
    --tone: var(--card-accent);
  }

  .ring.ok {
    --tone: var(--success-color, #43a047);
  }

  .ring.warning {
    --tone: var(--warning-color, #ffa600);
  }

  .ring.error {
    --tone: var(--error-color, #db4437);
  }

  .ring svg {
    display: block;
    width: 100%;
    height: 100%;
  }

  .ring-track {
    fill: none;
    stroke: var(--tone);
    stroke-opacity: 0.18;
  }

  .ring-value {
    fill: none;
    stroke: var(--tone);
    stroke-linecap: round;
  }

  .ring-inner {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--tone);
    --mdc-icon-size: 20px;
  }

  .mt-summary {
    position: relative;
    display: flex;
    align-items: center;
    gap: var(--ha-space-4, 16px);
    padding: var(--ha-space-4, 16px);
    border-radius: var(--ha-border-radius-lg, 12px);
    box-sizing: border-box;
    overflow: hidden;
    --tone: var(--card-accent);
  }

  .mt-summary.ok {
    --tone: var(--success-color, #43a047);
  }

  .mt-summary.warning {
    --tone: var(--warning-color, #ffa600);
  }

  .mt-summary.error {
    --tone: var(--error-color, #db4437);
  }

  .mt-summary::before {
    content: "";
    position: absolute;
    inset: 0;
    background: var(--tone);
    opacity: 0.1;
    pointer-events: none;
  }

  .mt-summary > * {
    position: relative;
  }

  .mt-summary-pct {
    font-size: var(--ha-font-size-l, 16px);
    font-weight: var(--ha-font-weight-medium, 500);
    font-variant-numeric: tabular-nums;
    color: var(--primary-text-color, #212121);
  }

  .mt-summary-text {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
    font-size: var(--ha-font-size-s, 12px);
    line-height: 16px;
  }

  .mt-summary-title {
    font-size: var(--ha-font-size-l, 16px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: 22px;
    font-variant-numeric: tabular-nums;
  }

  .mt-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: var(--ha-space-2, 8px);
    margin-top: var(--ha-space-2, 8px);
  }

  @media (max-width: 480px) {
    .mt-tile {
      padding: 10px;
    }
    .mt-val {
      font-size: var(--ha-font-size-m, 14px);
    }
  }

  @media (max-width: 340px) {
    .mt-grid {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  .mt-tile {
    display: flex;
    align-items: center;
    gap: var(--ha-space-2, 8px);
    padding: 10px var(--ha-space-3, 12px);
    border: 1px solid var(--divider-color, rgba(0, 0, 0, 0.12));
    border-radius: var(--radius);
    text-align: start;
    min-width: 0;
  }

  button.mt-tile:hover {
    background: color-mix(in srgb, var(--primary-text-color, #212121) 4%, transparent);
  }

  .mt-tile-text {
    display: flex;
    flex-direction: column;
    min-width: 0;
    font-size: var(--ha-font-size-s, 12px);
    line-height: 16px;
  }

  .mt-name {
    font-size: var(--ha-font-size-s, 12px);
    color: var(--secondary-text-color, #727272);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .mt-val {
    font-size: var(--ha-font-size-l, 16px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: 22px;
    font-variant-numeric: tabular-nums;
    color: var(--primary-text-color, #212121);
  }

  .filter-bar {
    display: flex;
    gap: var(--ha-space-2, 8px);
    overflow-x: auto;
    scrollbar-width: none;
    margin-top: var(--ha-space-2, 8px);
    padding-bottom: 2px;
  }

  .filter-bar::-webkit-scrollbar {
    display: none;
  }

  /* Expandable cards (transits, invoices, devices) */
  .item-list {
    display: flex;
    flex-direction: column;
    gap: var(--ha-space-2, 8px);
    margin-top: var(--ha-space-2, 8px);
  }

  .item-card {
    border: 1px solid var(--divider-color, rgba(0, 0, 0, 0.12));
    border-radius: var(--radius);
    padding: 0 var(--ha-space-3, 12px);
  }

  .item-head {
    display: flex;
    align-items: center;
    gap: var(--ha-space-3, 12px);
    min-height: 54px;
    width: 100%;
    text-align: start;
  }

  .item-dot {
    position: relative;
    flex: none;
    width: 32px;
    height: 32px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--item-tone, var(--card-accent));
    --mdc-icon-size: 18px;
  }

  .item-dot::before {
    content: "";
    position: absolute;
    inset: 0;
    border-radius: inherit;
    background: var(--item-tone, var(--card-accent));
    opacity: 0.18;
  }

  .item-dot > * {
    position: relative;
  }

  .item-info {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }

  .item-title {
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: 20px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .item-sub {
    font-size: var(--ha-font-size-s, 12px);
    line-height: 16px;
    color: var(--secondary-text-color, #727272);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .item-amount {
    flex: none;
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    font-variant-numeric: tabular-nums;
  }

  .plate-pill {
    display: inline-flex;
    align-items: center;
    padding: 1px 6px;
    border-radius: var(--ha-border-radius-sm, 4px);
    border: 1px solid var(--divider-color, rgba(0, 0, 0, 0.2));
    font-family: var(--ha-font-family-code, ui-monospace, monospace);
    font-size: 11px;
    font-weight: var(--ha-font-weight-bold, 700);
    letter-spacing: 0.4px;
    color: var(--primary-text-color, #212121);
  }

  .chevron {
    flex: none;
    color: var(--secondary-text-color, #727272);
    --mdc-icon-size: 20px;
    transition: transform 150ms ease-in-out;
  }

  .item-card.open .chevron {
    transform: rotate(180deg);
  }

  .item-card .group-rows {
    border-top: 1px solid var(--divider-color, rgba(0, 0, 0, 0.12));
  }

  .device-card {
    display: flex;
    flex-direction: column;
    gap: var(--ha-space-2, 8px);
    padding: var(--ha-space-3, 12px);
    border: 1px solid var(--divider-color, rgba(0, 0, 0, 0.12));
    border-radius: var(--radius);
  }

  .device-top {
    display: flex;
    align-items: center;
    gap: var(--ha-space-3, 12px);
  }

  .device-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
  }

  .empty {
    margin: var(--ha-space-3, 12px) 0;
    font-size: var(--ha-font-size-s, 12px);
    color: var(--secondary-text-color, #727272);
  }

  @media (prefers-reduced-motion: reduce) {
    * {
      animation-duration: 1ms !important;
      transition-duration: 1ms !important;
    }
  }
`;

// ---------------------------------------------------------------------------
// Main Card Element
// ---------------------------------------------------------------------------
class UnipolMoveCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._chartMode = "spend";
    this._chartRange = "12m";
    this._selectedYear = null;
    this._pinnedIdx = null;
    this._activeSheet = null;
    this._transitFilter = "all";
    this._selectedVehicle = "all";
    this._expandedTransits = new Set();
    this._expandedInvoices = new Set([0]);
    this._dismissedExpiries = new Map();
    this._lastSig = "";
    this._bound = false;
    this._entityMap = {};
    this._deviceName = "";
    this._anyEntityId = "";
    this._restoredCount = 0;
    this._chartWidth = 0;
    this._hoverIdx = null;
    this._ro = null;
    this._detached = false;
    this._hideOutsideTooltip = (ev) => {
      if (this._hoverIdx !== null && !ev.composedPath().includes(this)) {
        this._clearChartHover();
      }
    };
  }

  static getConfigElement() {
    return document.createElement(EDITOR_TAG);
  }

  static getStubConfig(hass) {
    const deviceId = UnipolMoveCard._findFirstDevice(hass);
    return {
      type: `custom:${CARD_TAG}`,
      ...(deviceId ? { device_id: deviceId } : {}),
      default_tab: "spend",
    };
  }

  static _findFirstDevice(hass) {
    if (!hass) return "";
    if (hass.entities) {
      for (const entry of Object.values(hass.entities)) {
        if (entry && entry.platform === INTEGRATION_DOMAIN && entry.device_id) {
          return entry.device_id;
        }
      }
    }
    if (hass.devices) {
      for (const dev of Object.values(hass.devices)) {
        if (dev && dev.manufacturer === "UnipolMove" && dev.id) {
          return dev.id;
        }
      }
    }
    return "";
  }

  setConfig(config) {
    if (!config) {
      throw new Error("Invalid configuration");
    }
    const validModes = new Set(["spend", "transits", "invoices"]);
    const mode = validModes.has(config.default_tab) ? config.default_tab : "spend";
    const changedMode = this._config?.default_tab !== config.default_tab;
    const prevVeh = String(this._config?.vehicle || "").trim().toUpperCase();
    const nextVeh = String(config.vehicle || "").trim().toUpperCase();
    this._config = { ...config, default_tab: mode };
    if (changedMode) {
      this._chartMode = mode;
      this._hoverIdx = null;
      this._pinnedIdx = null;
    }
    if (prevVeh !== nextVeh) {
      this._selectedVehicle = nextVeh || "all";
      this._hoverIdx = null;
      this._pinnedIdx = null;
      this._expandedTransits.clear();
    }
    this._lastSig = "";
    if (this._hass) {
      this._update(true);
    }
  }

  getCardSize() {
    let px = 128;
    if (!this._config?.compact) px += 332;
    if (Array.isArray(this._config?.badges) && this._config.badges.length > 0) px += 44;
    const infoCount = this._getEnabledList(
      this._config?.info_cards,
      ALL_INFO_CARDS,
      DEFAULT_INFO_CARDS
    ).length;
    if (infoCount > 2) px += 124;
    else if (infoCount > 0) px += 64;
    return Math.max(3, Math.ceil(px / 50));
  }

  getGridOptions() {
    return {
      columns: 12,
      min_columns: 6,
      rows: "auto",
    };
  }

  set hass(hass) {
    this._hass = hass;
    this._update(false);
  }

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    if (typeof document !== "undefined") {
      document.addEventListener("pointerdown", this._hideOutsideTooltip);
    }
    if (typeof ResizeObserver !== "undefined") {
      this._ro = new ResizeObserver(() => {
        const chart = this.shadowRoot?.querySelector(".chart");
        const w = chart ? Math.floor(chart.clientWidth) : 0;
        if (w && w !== this._chartWidth) {
          this._chartWidth = w;
          this._renderActiveChart();
        }
        const chips = this.shadowRoot?.querySelector(".chips");
        if (chips) this._updateStripFade(chips);
      });
      this._ro.observe(this);
    }
    if (this._detached && this._hass) {
      this._update(true);
    }
    this._detached = false;
  }

  disconnectedCallback() {
    if (typeof document !== "undefined") {
      document.removeEventListener("pointerdown", this._hideOutsideTooltip);
    }
    this._ro?.disconnect();
    this._ro = null;
    this._detached = true;
  }

  _clearChartHover() {
    this._hoverIdx = null;
    const tip = this.shadowRoot?.querySelector(".tooltip");
    if (tip) tip.hidden = true;
    const svg = this.shadowRoot?.querySelector(".chart svg");
    if (svg) {
      svg.classList.remove("has-hover");
      for (const col of svg.querySelectorAll(".bar-col")) {
        col.classList.remove("is-active");
      }
      const band = svg.querySelector(".hover-band");
      if (band && this._pinnedIdx === null) band.setAttribute("width", "0");
    }
  }

  _updateStripFade(strip) {
    const start = strip.scrollLeft > 4;
    const end = strip.scrollLeft + strip.clientWidth < strip.scrollWidth - 4;
    if (start) strip.setAttribute("data-more-start", "");
    else strip.removeAttribute("data-more-start");
    if (end) strip.setAttribute("data-more-end", "");
    else strip.removeAttribute("data-more-end");
  }

  _bindChipStrip() {
    const strip = this.shadowRoot?.querySelector(".chips");
    if (!strip || strip.dataset.bound) return;
    strip.dataset.bound = "1";
    this._updateStripFade(strip);
    strip.addEventListener("scroll", () => this._updateStripFade(strip), { passive: true });
    let downX = 0;
    let startLeft = 0;
    let dragging = false;
    strip.addEventListener("pointerdown", (ev) => {
      if (ev.pointerType !== "mouse") return;
      downX = ev.clientX;
      startLeft = strip.scrollLeft;
      dragging = false;
      const move = (m) => {
        const dx = m.clientX - downX;
        if (!dragging && Math.abs(dx) > 5) {
          dragging = true;
          strip.setAttribute("data-dragging", "");
        }
        if (dragging) strip.scrollLeft = startLeft - dx;
      };
      const up = () => {
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
        if (dragging) {
          strip.removeAttribute("data-dragging");
          const blockClick = (c) => {
            c.stopPropagation();
            c.preventDefault();
          };
          strip.addEventListener("click", blockClick, { capture: true, once: true });
          setTimeout(() => strip.removeEventListener("click", blockClick, { capture: true }), 0);
        }
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
    });
  }

  _resolvePalette() {
    const dark = Boolean(this._hass?.themes?.darkMode);
    let accentRaw = "";
    const cs = typeof getComputedStyle === "function" ? getComputedStyle(this) : null;
    const cfgColor = (this._config.color || "").trim();
    if (cfgColor && (cfgColor.startsWith("#") || cfgColor.startsWith("rgb"))) {
      accentRaw = cfgColor;
    } else if (cs) {
      if (cfgColor && cfgColor !== "state" && HA_COLORS.has(cfgColor)) {
        accentRaw = cs.getPropertyValue(`--${cfgColor}-color`);
      }
      if (!accentRaw.trim()) {
        accentRaw = cs.getPropertyValue("--blue-color") || cs.getPropertyValue("--primary-color");
      }
    }
    const base = parseColor(accentRaw || "#2196f3");
    const error = parseColor(cs?.getPropertyValue("--error-color") || "#db4437", [219, 68, 55]);
    const warning = parseColor(cs?.getPropertyValue("--warning-color") || "#ffa600", [255, 166, 0]);
    const success = parseColor(cs?.getPropertyValue("--success-color") || "#43a047", [67, 160, 71]);
    return {
      base,
      toll: labShade(base, 0, dark),
      parking: labShade(base, 1, dark),
      other_mob: labShade(base, 2, dark),
      error,
      warning,
      success,
    };
  }

  _resolveDeviceEntities() {
    const hass = this._hass;
    const map = {};
    if (!hass) return { map, deviceId: "", deviceName: "", anyEntityId: "", restoredCount: 0 };

    let deviceId = this._config.device_id || "";
    if (!deviceId) {
      deviceId = UnipolMoveCard._findFirstDevice(hass);
    }

    const dev = deviceId && hass.devices ? hass.devices[deviceId] : null;
    const deviceName = dev?.name_by_user || dev?.name || "";

    let anyEntityId = "";
    let restoredCount = 0;

    if (deviceId && hass.entities) {
      const candidates = [];
      for (const [eid, entry] of Object.entries(hass.entities)) {
        if (!entry || entry.device_id !== deviceId) continue;
        const stateObj = hass.states?.[eid];
        if (!anyEntityId || entry.translation_key === "unbilled_total") anyEntityId = eid;
        if (stateObj?.attributes?.restored === true) {
          restoredCount++;
          continue;
        }
        candidates.push({ eid, entry, stateObj });
      }

      for (const { eid, entry, stateObj } of candidates) {
        let key = entry.translation_key;
        if (!key) {
          key = KNOWN_KEYS.find((k) => eid.endsWith(`_${k}`));
        }
        if (!key) continue;
        const existing = map[key];
        if (!existing || (!isUsableState(existing.stateObj) && isUsableState(stateObj))) {
          map[key] = { entityId: eid, stateObj };
        }
      }
    }

    return { map, deviceId, deviceName, anyEntityId, restoredCount };
  }

  _dataState() {
    const items = Object.entries(this._entityMap)
      .filter(([key]) => key !== "refresh_data")
      .map(([, item]) => item);
    if (items.length === 0) return this._restoredCount > 0 ? "offline" : "ok";
    if (items.some((e) => isUsableState(e.stateObj))) return "ok";
    return items.some((e) => !e.stateObj || e.stateObj.state === "unavailable")
      ? "offline"
      : "waiting";
  }

  _computeSignature(map, deviceName) {
    const hass = this._hass;
    const parts = [
      this._chartMode,
      this._chartRange,
      this._selectedVehicle,
      String(this._selectedYear ?? ""),
      String(this._pinnedIdx ?? ""),
      this._config.title || "",
      this._config.subtitle || "",
      this._config.icon || "",
      this._config.color || "",
      String(Boolean(this._config.compact)),
      String(Boolean(this._config.hide_card_alert)),
      Array.isArray(this._config.badges) ? this._config.badges.join(",") : "*",
      Array.isArray(this._config.info_cards) ? this._config.info_cards.join(",") : "*",
      deviceName,
      hass?.locale?.language || hass?.language || "",
      hass?.locale?.number_format || "",
      String(Boolean(hass?.themes?.darkMode)),
      hass?.themes?.theme || "",
      String(hass?.user?.is_admin !== false),
      `restored:${this._restoredCount}`,
    ];
    for (const k of KNOWN_KEYS) {
      const item = map[k];
      if (!item) continue;
      const st = item.stateObj;
      parts.push(`${k}:${st?.state ?? ""}:${st?.last_updated ?? ""}`);
    }
    if (Array.isArray(this._config.badges)) {
      for (const b of this._config.badges) {
        if (typeof b === "string" && b.includes(".")) {
          const st = hass?.states?.[b];
          parts.push(`b:${b}:${st?.state ?? ""}:${st?.last_updated ?? ""}`);
        }
      }
    }
    return parts.join("|");
  }

  _update(force) {
    if (!this._hass || !this.shadowRoot) return;
    const { map, deviceName, anyEntityId, restoredCount } = this._resolveDeviceEntities();
    this._entityMap = map;
    this._deviceName = deviceName;
    this._anyEntityId = anyEntityId || "";
    this._restoredCount = restoredCount || 0;

    const sig = this._computeSignature(map, deviceName);
    if (!force && sig === this._lastSig) {
      return;
    }
    this._lastSig = sig;
    this._render();
  }

  _getState(key) {
    return this._entityMap[key]?.stateObj || null;
  }

  _getAttr(key, attr, fallback = null) {
    const val = this._getState(key)?.attributes?.[attr];
    return val !== undefined ? val : fallback;
  }

  _getEnabledList(cfgVal, allItems, defaultItems = allItems) {
    if (!Array.isArray(cfgVal)) return defaultItems;
    const valid = new Set(allItems);
    return cfgVal.filter((id) => valid.has(id));
  }

  _getCardDismissContext() {
    const cid = this._getAttr("active_plan", "contract_id", "");
    const key = cid || this._config.device_id || "default";
    const expiry = this._getAttr("active_plan", "card_expiry", "active") || "active";
    return { key, expiry: String(expiry) };
  }

  _isCardAlertDismissed(key, expiry) {
    if (this._dismissedExpiries.get(key) === expiry) return true;
    try {
      const raw = window.localStorage?.getItem(CARD_DISMISS_STORAGE_KEY);
      if (!raw) return false;
      const stored = JSON.parse(raw);
      return Boolean(stored && typeof stored === "object" && stored[key] === expiry);
    } catch {
      return false;
    }
  }

  _dismissCardAlert(key, expiry) {
    this._dismissedExpiries.set(key, expiry);
    try {
      const raw = window.localStorage?.getItem(CARD_DISMISS_STORAGE_KEY);
      const stored = raw ? JSON.parse(raw) : {};
      const next = stored && typeof stored === "object" ? stored : {};
      next[key] = expiry;
      window.localStorage?.setItem(CARD_DISMISS_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage restrictions (private browsing / companion app)
    }
  }

  _openMoreInfo(keyOrEntityId) {
    const eid = this._entityMap[keyOrEntityId]?.entityId || keyOrEntityId;
    if (!eid) return;
    fireEvent(this, "hass-more-info", { entityId: eid });
  }

  _openSheet(sheetId, opts = {}) {
    this._activeSheet = sheetId;
    if (sheetId === "transits" && opts.filter) {
      this._transitFilter = opts.filter;
    }
    this._renderSheet();
    const dialog = this.shadowRoot?.getElementById("sheet-dialog");
    if (dialog && !dialog.open) dialog.showModal();
  }

  _closeSheet() {
    this._activeSheet = null;
    const dialog = this.shadowRoot?.getElementById("sheet-dialog");
    if (dialog && dialog.open) dialog.close();
  }

  _ensureShell() {
    if (this._bound) return;
    this._bound = true;
    this.shadowRoot.innerHTML = `
      <style>${CARD_STYLES}</style>
      <ha-card>
        <div class="card" id="root"></div>
      </ha-card>
      <dialog id="sheet-dialog" closedby="any" aria-labelledby="sheet-title">
        <div class="dialog-header">
          <h2 class="dialog-title" id="sheet-title"></h2>
          <button type="button" class="icon-button" id="sheet-close-btn" aria-label="Close">
            <ha-icon icon="mdi:close"></ha-icon>
          </button>
        </div>
        <div class="dialog-tabs" id="sheet-tabs" role="tablist"></div>
        <div class="dialog-content" id="sheet-content"></div>
      </dialog>
    `;

    const dialog = this.shadowRoot.getElementById("sheet-dialog");
    const closeBtn = this.shadowRoot.getElementById("sheet-close-btn");
    closeBtn.addEventListener("click", () => this._closeSheet());
    dialog.addEventListener("close", () => {
      this._activeSheet = null;
    });

    if (typeof HTMLDialogElement !== "undefined" && !("closedBy" in HTMLDialogElement.prototype)) {
      let pressedOutside = false;
      const isOutside = (ev) => {
        const r = dialog.getBoundingClientRect();
        return ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom;
      };
      dialog.addEventListener("pointerdown", (ev) => {
        pressedOutside = isOutside(ev);
      });
      dialog.addEventListener("pointerup", (ev) => {
        if (pressedOutside && isOutside(ev)) this._closeSheet();
        pressedOutside = false;
      });
    }

    const handleAction = (ev) => {
      const btn = ev.target.closest("[data-action]");
      if (!btn) return;
      const action = btn.dataset.action;
      if (action === "more-info") {
        this._openMoreInfo(btn.dataset.key);
      } else if (action === "mode") {
        const nextMode = btn.dataset.mode;
        if (nextMode && nextMode !== this._chartMode) {
          this._chartMode = nextMode;
          this._hoverIdx = null;
          this._pinnedIdx = null;
          this._update(true);
        }
      } else if (action === "range") {
        const nextRange = btn.dataset.range;
        if (nextRange && nextRange !== this._chartRange) {
          this._chartRange = nextRange;
          this._hoverIdx = null;
          this._pinnedIdx = null;
          this._update(true);
        }
      } else if (action === "year-prev" || action === "year-next") {
        const { years, activeYear } = this._getStageDataset(this._chartMode);
        const curIdx = years.indexOf(activeYear);
        const nextIdx = action === "year-prev" ? curIdx - 1 : curIdx + 1;
        if (nextIdx >= 0 && nextIdx < years.length) {
          this._selectedYear = years[nextIdx];
          this._hoverIdx = null;
          this._pinnedIdx = null;
          this._update(true);
        }
      } else if (action === "unpin-bar") {
        this._pinnedIdx = null;
        this._hoverIdx = null;
        this._update(true);
      } else if (action === "sheet") {
        const sheetId = btn.dataset.sheet;
        if (sheetId) this._openSheet(sheetId, { filter: btn.dataset.filter || "" });
      } else if (action === "transit-filter") {
        const nextFilter = btn.dataset.filter || "all";
        if (nextFilter !== this._transitFilter) {
          this._transitFilter = nextFilter;
          this._expandedTransits.clear();
          this._renderSheet();
        }
      } else if (action === "vehicle-filter") {
        const nextVeh = btn.dataset.vehicle || "all";
        if (nextVeh !== this._selectedVehicle) {
          this._selectedVehicle = nextVeh;
          this._hoverIdx = null;
          this._pinnedIdx = null;
          this._expandedTransits.clear();
          this._update(true);
          if (this._activeSheet) this._renderSheet();
        }
      } else if (action === "toggle-transit") {
        const idx = Number(btn.dataset.index);
        if (this._expandedTransits.has(idx)) this._expandedTransits.delete(idx);
        else this._expandedTransits.add(idx);
        this._renderSheet();
      } else if (action === "toggle-invoice") {
        const idx = Number(btn.dataset.index);
        if (this._expandedInvoices.has(idx)) this._expandedInvoices.delete(idx);
        else this._expandedInvoices.add(idx);
        this._renderSheet();
      } else if (action === "dismiss-card") {
        const { key, expiry } = this._getCardDismissContext();
        this._dismissCardAlert(key, expiry);
        this._update(true);
      } else if (action === "setup") {
        navigateTo(btn.dataset.url || URL_SETUP);
      }
    };

    this.shadowRoot.getElementById("root").addEventListener("click", handleAction);
    this.shadowRoot.getElementById("sheet-tabs").addEventListener("click", handleAction);
    this.shadowRoot.getElementById("sheet-content").addEventListener("click", handleAction);
  }

  // -------------------------------------------------------------------------
  // Badge Chips
  // -------------------------------------------------------------------------
  _resolveBadgeEntity(item) {
    if (typeof item !== "string" || !item.trim()) return null;
    const raw = item.trim();
    const hass = this._hass;
    if (raw.includes(".")) {
      const stateObj = hass?.states?.[raw] || null;
      const entry = hass?.entities?.[raw] || null;
      const key =
        entry?.translation_key || KNOWN_KEYS.find((k) => raw.endsWith(`_${k}`)) || "";
      return { entityId: raw, stateObj, entry, key };
    }
    const mapped = this._entityMap[raw];
    if (!mapped) return null;
    return {
      entityId: mapped.entityId,
      stateObj: mapped.stateObj,
      entry: hass?.entities?.[mapped.entityId] || null,
      key: raw,
    };
  }

  _formatBadgeState(entityId, stateObj, key, t) {
    const hass = this._hass;
    if (entityId.startsWith("binary_sensor.")) {
      return stateObj.state === "on" ? t.chip_on : t.chip_off;
    }
    if (typeof hass?.formatEntityState === "function") {
      try {
        const formatted = hass.formatEntityState(stateObj);
        if (formatted !== undefined && formatted !== null && formatted !== "") {
          return String(formatted);
        }
      } catch {
        // Fallback below
      }
    }
    const dc = stateObj.attributes?.device_class;
    const unit = stateObj.attributes?.unit_of_measurement;
    if (dc === "date") return fmtDate(hass, stateObj.state);
    if (unit === "€") return fmtMoney(hass, stateObj.state);
    const num = Number(stateObj.state);
    if (unit && Number.isFinite(num)) return `${fmtNum(hass, num, 2)} ${unit}`;
    return String(stateObj.state ?? "-");
  }

  _renderBadgeChip(item, t) {
    const resolved = this._resolveBadgeEntity(item);
    if (!resolved || !resolved.entityId || !isUsableState(resolved.stateObj)) return "";
    const hass = this._hass;
    const { entityId, stateObj, entry, key } = resolved;

    let icon = stateObj.attributes?.icon || KEY_ICONS[key] || "mdi:information-outline";
    let label = "";
    if (entry?.name) {
      label = String(entry.name);
    } else {
      let fn = String(stateObj.attributes?.friendly_name || entityId);
      const dev = entry?.device_id ? hass?.devices?.[entry.device_id] : null;
      const cid = this._getAttr("active_plan", "contract_id", "");
      const baseDevName =
        cid && this._deviceName?.endsWith(`(${cid})`)
          ? this._deviceName.slice(0, -(cid.length + 2)).trim()
          : "";
      const devNames = [dev?.name_by_user, dev?.name, this._deviceName, baseDevName, "UnipolMove"].filter(Boolean);
      for (const dn of devNames) {
        if (fn.startsWith(`${dn} `) && fn.length > dn.length + 1) {
          fn = fn.slice(dn.length + 1).trim();
          break;
        }
      }
      label = fn;
    }

    const value = this._formatBadgeState(entityId, stateObj, key, t);
    let chipColor = "";
    if ((key === "direct_debit_active" || key === "european_toll") && stateObj.state === "on") {
      chipColor = "var(--success-color, #43a047)";
    } else if (key === "unpaid_invoices" && stateObj.state === "on") {
      chipColor = "var(--error-color, #db4437)";
    } else if ((key === "anomaly_movements" || key === "payment_card_expiring") && stateObj.state === "on") {
      chipColor = "var(--warning-color, #ffa600)";
    }

    return `
      <button type="button" class="chip" ${chipColor ? `style="--chip-color:${chipColor}"` : ""} data-action="more-info" data-key="${escapeHtml(entityId)}">
        <ha-icon icon="${escapeHtml(icon)}" aria-hidden="true"></ha-icon>
        ${label ? `<span class="label">${escapeHtml(label)}</span>` : ""}
        <span>${escapeHtml(value)}</span>
      </button>
    `;
  }

  // -------------------------------------------------------------------------
  // Unavailable / Waiting State
  // -------------------------------------------------------------------------
  _renderUnavailable(root, t, mode) {
    const isAdmin = this._hass?.user?.is_admin !== false;
    const title = this._config.title || this._deviceName || t.card_name;
    const icon = this._config.icon || "mdi:highway";
    const isOffline = mode === "offline";
    const statusText = isOffline ? t.unavailable : t.waiting_short;
    const alertIcon = isOffline ? "mdi:cloud-off-outline" : "mdi:timer-sand";
    const alertTitle = isOffline ? t.offline_title : t.waiting_title;
    const alertText = isOffline ? t.offline_text : t.waiting_text;

    root.innerHTML = `
      <div class="tile" style="--tile-color:var(--state-inactive-color, #9e9e9e)">
        <button type="button" class="tile-main" data-action="more-info" data-key="${escapeHtml(this._anyEntityId)}">
          <div class="tile-icon">
            <ha-icon icon="${escapeHtml(icon)}" aria-hidden="true"></ha-icon>
          </div>
          <div class="tile-info">
            <span class="primary">${escapeHtml(title)}</span>
            <span class="secondary">${escapeHtml(statusText)}</span>
          </div>
        </button>
      </div>
      <div class="alerts">
        <div class="alert ${isOffline ? "warning" : ""}" role="status">
          <ha-icon icon="${alertIcon}" aria-hidden="true"></ha-icon>
          <div class="alert-text">
            <div class="alert-title">${escapeHtml(alertTitle)}</div>
            <div>${escapeHtml(alertText)}</div>
          </div>
          ${isAdmin && isOffline ? `<button type="button" class="text-button" data-action="setup" data-url="${URL_INTEGRATION}">${escapeHtml(t.open_integration)}</button>` : ""}
        </div>
      </div>
    `;
  }

  // -------------------------------------------------------------------------
  // Main Card Render
  // -------------------------------------------------------------------------
  _render() {
    this._ensureShell();
    const hass = this._hass;
    const t = getStrings(hass);
    const root = this.shadowRoot.getElementById("root");
    const palette = this._resolvePalette();
    this.style.setProperty("--card-accent", rgbCss(palette.base));

    const hasAnyEntity = Object.keys(this._entityMap).length > 0;
    if (!hasAnyEntity && !this._restoredCount) {
      const isAdmin = hass?.user?.is_admin !== false;
      const hasIntegration = Object.values(hass?.entities || {}).some(
        (e) => e?.platform === INTEGRATION_DOMAIN
      );
      const targetUrl = hasIntegration ? URL_INTEGRATION : URL_SETUP;
      root.innerHTML = `
        <div class="tile" style="--tile-color:var(--state-inactive-color, #9e9e9e)">
          <div class="tile-main">
            <div class="tile-icon"><ha-icon icon="mdi:highway" aria-hidden="true"></ha-icon></div>
            <div class="tile-info">
              <span class="primary">${escapeHtml(this._config.title || t.setup_title)}</span>
              <span class="secondary">${escapeHtml(isAdmin ? t.setup_hint : t.ask_admin)}</span>
            </div>
          </div>
          ${isAdmin ? `<button type="button" class="text-button" data-action="setup" data-url="${targetUrl}">${escapeHtml(t.setup_action)}</button>` : ""}
        </div>
      `;
      return;
    }

    const dataState = this._dataState();
    if (dataState !== "ok") {
      this._renderUnavailable(root, t, dataState);
      return;
    }

    const planState = this._getState("active_plan");
    const statusState = this._getState("contract_status");
    const planName = isUsableState(planState) ? planState.state : "";
    const contractId = this._getAttr("active_plan", "contract_id", "");
    const devices = this._getAttr("active_plan", "devices", []) || [];
    const plates = devices.map((d) => d.license_plate).filter(Boolean);

    let cleanDeviceName = this._deviceName || "";
    if (!this._config.title && contractId && cleanDeviceName.endsWith(`(${contractId})`)) {
      cleanDeviceName = cleanDeviceName.slice(0, -(contractId.length + 2)).trim();
    }
    const title = this._config.title || cleanDeviceName || t.card_name;
    const iconName = this._config.icon || "mdi:highway";

    const normStatus = (statusState?.state || "active").toLowerCase();
    const abnormalStatus =
      normStatus !== "active" ? t[`status_${normStatus}`] || normStatus : "";

    const hasUnpaid = this._getState("unpaid_invoices")?.state === "on";
    const hasAnomalies = this._getState("anomaly_movements")?.state === "on";
    const cardExpiring = this._getState("payment_card_expiring")?.state === "on";
    const cardExpired = Boolean(this._getAttr("active_plan", "card_expired", false));

    const tileColor =
      normStatus === "ceased" || normStatus === "suspended"
        ? "var(--state-inactive-color, #9e9e9e)"
        : hasUnpaid || cardExpired
          ? "var(--error-color, #db4437)"
          : hasAnomalies || cardExpiring
            ? "var(--warning-color, #ffa600)"
            : "var(--card-accent)";

    const badgeBg = hasUnpaid || cardExpired ? "var(--error-color, #db4437)" : "var(--warning-color, #ffa600)";
    const showCornerBadge = hasUnpaid || hasAnomalies || cardExpired;

    const customSubtitle =
      this._config.subtitle !== undefined ? String(this._config.subtitle).trim() : "";
    const plateText = plates.slice(0, 2).join(", ");
    const baseSubtitle = customSubtitle || [planName, plateText].filter(Boolean).join(" · ");
    const subtitle = [baseSubtitle, abnormalStatus].filter(Boolean).join(" · ") || t.card_name;

    // 1. Tile Header
    const headerHtml = `
      <div class="tile" style="--tile-color:${tileColor}">
        <button type="button" class="tile-main" data-action="more-info" data-key="unbilled_total">
          <div class="tile-icon">
            <ha-icon icon="${escapeHtml(iconName)}" aria-hidden="true"></ha-icon>
            ${showCornerBadge ? `<span class="badge" style="--badge-bg:${badgeBg}"><ha-icon icon="mdi:exclamation-thick" aria-hidden="true"></ha-icon></span>` : ""}
          </div>
          <div class="tile-info">
            <span class="primary">${escapeHtml(title)}</span>
            <span class="secondary">${escapeHtml(subtitle)}</span>
          </div>
        </button>
      </div>
    `;

    // 2. Actionable Alerts
    const alerts = [];
    if (hasUnpaid) {
      const bal = numState(this._getState("unpaid_balance"));
      const balTxt = bal && bal > 0 ? ` · ${fmtMoney(hass, bal)}` : "";
      alerts.push({
        type: "error",
        icon: "mdi:alert-circle-outline",
        title: `${t.alert_unpaid}${balTxt}`,
        text: "",
        actionLabel: t.alert_view,
        sheet: "invoices",
      });
    }
    if (hasAnomalies) {
      const cnt = numState(this._getState("anomaly_movements_count")) || 1;
      alerts.push({
        type: "warning",
        icon: "mdi:alert-outline",
        title: `${t.alert_anomalies} (${fmtNum(hass, cnt, 0)})`,
        text: "",
        actionLabel: t.alert_review,
        sheet: "transits",
        filter: "anomalies",
      });
    }
    if ((this._getAttr("active_plan", "unavailable_sections", []) || []).length) {
      alerts.push({
        type: "warning",
        icon: "mdi:cloud-alert-outline",
        title: t.alert_partial,
        text: t.alert_partial_text,
      });
    }
    const { key: dismissKey, expiry: cardExpVal } = this._getCardDismissContext();
    const cardAlertIgnored =
      Boolean(this._config.hide_card_alert) || this._isCardAlertDismissed(dismissKey, cardExpVal);
    if (cardExpiring && !cardAlertIgnored) {
      const cardExpiryStr = this._getAttr("active_plan", "card_expiry", "");
      alerts.push({
        type: cardExpired ? "error" : "warning",
        icon: "mdi:credit-card-clock-outline",
        title: cardExpired ? t.alert_card_expired : t.alert_card_expiring,
        text: cardExpiryStr ? `${t.expiry_label}: ${cardExpiryStr}` : "",
        actionLabel: t.alert_details,
        sheet: "contract",
        dismissAction: "dismiss-card",
      });
    }

    const alertsHtml = alerts.length
      ? `<div class="alerts">${alerts
          .map(
            (a) => `
          <div class="alert ${escapeHtml(a.type)}" role="${a.type === "error" ? "alert" : "status"}">
            <ha-icon icon="${escapeHtml(a.icon)}" aria-hidden="true"></ha-icon>
            <div class="alert-text">
              <div class="alert-title">${escapeHtml(a.title)}</div>
              ${a.text ? `<div>${escapeHtml(a.text)}</div>` : ""}
            </div>
            <div class="alert-actions">
              ${a.sheet ? `<button type="button" class="text-button" data-action="sheet" data-sheet="${escapeHtml(a.sheet)}" ${a.filter ? `data-filter="${escapeHtml(a.filter)}"` : ""}>${escapeHtml(a.actionLabel)}</button>` : ""}
              ${a.dismissAction ? `<button type="button" class="alert-dismiss" data-action="${escapeHtml(a.dismissAction)}" aria-label="${escapeHtml(t.alert_dismiss)}" title="${escapeHtml(t.alert_dismiss)}"><ha-icon icon="mdi:close" aria-hidden="true"></ha-icon></button>` : ""}
            </div>
          </div>
        `
          )
          .join("")}</div>`
      : "";

    // 3. Optional Entity Badges Strip
    const configuredBadges = Array.isArray(this._config.badges) ? this._config.badges : [];
    const chips = configuredBadges.map((item) => this._renderBadgeChip(item, t)).filter(Boolean);
    const chipsHtml = chips.length ? `<div class="chips">${chips.join("")}</div>` : "";

    // 4. Framed Mobility Stage + 5. Segmented Switcher (hidden in compact mode)
    const stageHtml = this._config.compact ? "" : this._renderStage(t, palette);
    const segmentedHtml = this._config.compact
      ? ""
      : `
        <div class="segmented" role="radiogroup" aria-label="${escapeHtml(title)}">
          <button type="button" class="option" role="radio" aria-checked="${this._chartMode === "spend" ? "true" : "false"}" data-action="mode" data-mode="spend">
            <ha-icon icon="mdi:currency-eur" aria-hidden="true"></ha-icon>
            <span>${escapeHtml(t.mode_spend)}</span>
          </button>
          <button type="button" class="option" role="radio" aria-checked="${this._chartMode === "transits" ? "true" : "false"}" data-action="mode" data-mode="transits">
            <ha-icon icon="mdi:highway" aria-hidden="true"></ha-icon>
            <span>${escapeHtml(t.mode_transits)}</span>
          </button>
          <button type="button" class="option" role="radio" aria-checked="${this._chartMode === "invoices" ? "true" : "false"}" data-action="mode" data-mode="invoices">
            <ha-icon icon="mdi:receipt-text-outline" aria-hidden="true"></ha-icon>
            <span>${escapeHtml(t.mode_invoices)}</span>
          </button>
        </div>
      `;

    // 6. Configurable Quick Metric Tiles
    const unbilledVal = numState(this._getState("unbilled_total"));
    const nextDebitIso = this._getState("next_debit_date")?.state;
    const nextDebitTxt =
      isUsableState(this._getState("next_debit_date"))
        ? `${t.debit_short} ${fmtDate(hass, nextDebitIso, { day: "numeric", month: "short" })}`
        : "";

    const lastMovAmt = numState(this._getState("last_movement_amount"));
    const lastMovRoute = this._getAttr("last_movement_amount", "route", "") ||
      (isUsableState(this._getState("last_movement_route")) ? this._getState("last_movement_route").state : "");

    const monthSpendVal = numState(this._getState("current_month_spend"));
    const monthTrips = numState(this._getState("monthly_transits"));
    const monthSub =
      monthTrips !== null
        ? `${fmtNum(hass, monthTrips, 0)} ${monthTrips === 1 ? t.trip_singular : t.trips_short}`
        : "";

    const yearSpendVal = numState(this._getState("yearly_spend"));
    const avgMonthVal = numState(this._getState("average_monthly_spend"));
    const yearSub = avgMonthVal !== null ? `${fmtMoney(hass, avgMonthVal)} ${t.avg_short}` : "";

    const quickRenderers = {
      unbilled: () => `
        <button type="button" class="quick-item" data-action="sheet" data-sheet="transits">
          <span class="quick-label">${escapeHtml(t.quick_unbilled)}</span>
          <div class="quick-row">
            <span class="quick-value">${unbilledVal !== null ? escapeHtml(fmtMoney(hass, unbilledVal)) : "-"}</span>
            ${nextDebitTxt ? `<span class="quick-sub">${escapeHtml(nextDebitTxt)}</span>` : ""}
          </div>
        </button>
      `,
      last_movement: () => `
        <button type="button" class="quick-item" data-action="more-info" data-key="last_movement_amount">
          <span class="quick-label">${escapeHtml(t.quick_last_movement)}</span>
          <div class="quick-row">
            <span class="quick-value">${lastMovAmt !== null ? escapeHtml(fmtMoney(hass, lastMovAmt)) : "-"}</span>
            ${lastMovRoute ? `<span class="quick-sub">${escapeHtml(lastMovRoute)}</span>` : ""}
          </div>
        </button>
      `,
      month_spend: () => `
        <button type="button" class="quick-item" data-action="more-info" data-key="current_month_spend">
          <span class="quick-label">${escapeHtml(t.quick_month_spend)}</span>
          <div class="quick-row">
            <span class="quick-value">${monthSpendVal !== null ? escapeHtml(fmtMoney(hass, monthSpendVal)) : "-"}</span>
            ${monthSub ? `<span class="quick-sub">${escapeHtml(monthSub)}</span>` : ""}
          </div>
        </button>
      `,
      yearly_spend: () => `
        <button type="button" class="quick-item" data-action="more-info" data-key="yearly_spend">
          <span class="quick-label">${escapeHtml(t.quick_yearly_spend)}</span>
          <div class="quick-row">
            <span class="quick-value">${yearSpendVal !== null ? escapeHtml(fmtMoney(hass, yearSpendVal)) : "-"}</span>
            ${yearSub ? `<span class="quick-sub">${escapeHtml(yearSub)}</span>` : ""}
          </div>
        </button>
      `,
    };

    const enabledInfoCards = this._getEnabledList(
      this._config.info_cards,
      ALL_INFO_CARDS,
      DEFAULT_INFO_CARDS
    );
    const quickTiles = enabledInfoCards.map((id) => quickRenderers[id]?.() || "").filter(Boolean);
    const quickHtml = quickTiles.length
      ? `<div class="quick count-${quickTiles.length}">${quickTiles.join("")}</div>`
      : "";

    // 7. Bottom 4-Item Menu Bar
    const dotFor = (sheetId) => {
      if (sheetId === "transits" && hasAnomalies) {
        return `<span class="menu-dot" style="--dot-color:var(--warning-color, #ffa600)"></span>`;
      }
      if (sheetId === "invoices" && hasUnpaid) {
        return `<span class="menu-dot" style="--dot-color:var(--error-color, #db4437)"></span>`;
      }
      if (sheetId === "contract" && cardExpiring) {
        const c = cardExpired ? "var(--error-color, #db4437)" : "var(--warning-color, #ffa600)";
        return `<span class="menu-dot" style="--dot-color:${c}"></span>`;
      }
      return "";
    };

    const menuHtml = `
      <div class="menu">
        ${SHEETS.map(
          (s) => `
          <button type="button" class="menu-item" data-action="sheet" data-sheet="${escapeHtml(s.id)}">
            ${dotFor(s.id)}
            <ha-icon icon="${escapeHtml(s.icon)}" aria-hidden="true"></ha-icon>
            <span>${escapeHtml(t[s.key])}</span>
          </button>
        `
        ).join("")}
      </div>
    `;

    root.innerHTML = headerHtml + alertsHtml + chipsHtml + stageHtml + segmentedHtml + quickHtml + menuHtml;

    if (!this._config.compact) {
      this._renderActiveChart();
    }
    this._bindChipStrip();
    if (this._activeSheet) {
      this._renderSheet();
    }
  }

  // -------------------------------------------------------------------------
  // Framed Stage Data & Rendering
  // -------------------------------------------------------------------------
  _getStageDataset(mode) {
    if (mode === "invoices") {
      const allInv = (this._getAttr("last_invoice_amount", "invoices_history", []) || [])
        .filter((inv) => inv && inv.amount != null)
        .slice()
        .reverse();
      const years = [
        ...new Set(
          allInv
            .map((inv) => (inv.invoice_date ? Number(String(inv.invoice_date).slice(0, 4)) : null))
            .filter(Boolean)
        ),
      ].sort((a, b) => a - b);
      const activeYear =
        this._selectedYear && years.includes(this._selectedYear)
          ? this._selectedYear
          : years[years.length - 1] || null;
      let items = allInv;
      if (this._chartRange === "6m") items = allInv.slice(-6);
      else if (this._chartRange === "12m") items = allInv.slice(-12);
      else if (this._chartRange === "year" && activeYear) {
        items = allInv.filter(
          (inv) => inv.invoice_date && Number(String(inv.invoice_date).slice(0, 4)) === activeYear
        );
      }
      return { items, years, activeYear };
    }

    const rawHist = this._getAttr("yearly_spend", "monthly_history", []) || [];
    const vehicles = this._getVehicles();
    const activeVehId = this._activeVehicle(vehicles);
    let sourceHist = rawHist;

    if (activeVehId !== "all") {
      const vehObj = vehicles.find((v) => v.id === activeVehId);
      const byVeh = this._getAttr("yearly_spend", "monthly_history_by_vehicle", null);
      const vehSeries =
        byVeh && typeof byVeh === "object"
          ? byVeh[activeVehId] ||
            (vehObj?.rawKey ? byVeh[vehObj.rawKey] : null) ||
            (vehObj?.code ? byVeh[vehObj.code] : null)
          : null;
      if (Array.isArray(vehSeries)) {
        sourceHist = vehSeries;
      } else {
        const movs = (this._getAttr("last_movement_amount", "recent_movements", []) || []).filter(
          (m) => this._movementMatchesVehicle(m, vehObj)
        );
        const buckets = new Map();
        for (const m of rawHist) {
          buckets.set(`${m.year}-${m.month_num}`, {
            year: m.year,
            month_num: m.month_num,
            toll: 0,
            parking: 0,
            area_c: 0,
            ferry: 0,
            other: 0,
            total: 0,
            transits: 0,
          });
        }
        for (const mov of movs) {
          if (!mov?.date) continue;
          const parts = String(mov.date).split("-");
          if (parts.length < 2) continue;
          const yr = Number(parts[0]);
          const mo = Number(parts[1]);
          const key = `${yr}-${mo}`;
          if (!buckets.has(key)) {
            buckets.set(key, {
              year: yr,
              month_num: mo,
              toll: 0,
              parking: 0,
              area_c: 0,
              ferry: 0,
              other: 0,
              total: 0,
              transits: 0,
            });
          }
          const b = buckets.get(key);
          const cat = mov.category || "other";
          const rawAmt = Number(mov.amount || 0);
          const amt = cat === "cashback" ? -Math.abs(rawAmt) : rawAmt;
          if (cat !== "cashback") {
            const bCat = ["toll", "parking", "area_c", "ferry"].includes(cat) ? cat : "other";
            b[bCat] = Math.round((b[bCat] + amt) * 100) / 100;
            b.transits += 1;
          }
          b.total = Math.round((b.total + amt) * 100) / 100;
        }
        sourceHist = [...buckets.values()].sort(
          (a, b) => a.year - b.year || a.month_num - b.month_num
        );
      }
    }

    const years = [
      ...new Set(sourceHist.map((m) => Number(m.year)).filter(Boolean)),
    ].sort((a, b) => a - b);
    const activeYear =
      this._selectedYear && years.includes(this._selectedYear)
        ? this._selectedYear
        : years[years.length - 1] || null;
    let items = sourceHist;
    if (this._chartRange === "6m") items = sourceHist.slice(-6);
    else if (this._chartRange === "12m") items = sourceHist.slice(-12);
    else if (this._chartRange === "year" && activeYear) {
      items = sourceHist.filter((m) => Number(m.year) === activeYear);
    }
    return { items, years, activeYear };
  }

  _getVehicles() {
    const devices = this._getAttr("active_plan", "devices", []) || [];
    const byVeh = this._getAttr("yearly_spend", "monthly_history_by_vehicle", null);
    const movs = this._getAttr("last_movement_amount", "recent_movements", []) || [];
    const seen = new Map();
    const genericNames = new Set(["primary device", "obu"]);

    for (const dev of devices) {
      if (!dev || typeof dev !== "object") continue;
      const plate = String(dev.license_plate || "").trim().toUpperCase();
      const code = String(dev.code || "").trim();
      const id = plate || code.toUpperCase();
      if (!id || seen.has(id)) continue;
      const rawName = String(dev.name || "").trim();
      const isGeneric =
        !rawName ||
        genericNames.has(rawName.toLowerCase()) ||
        /^vehicle\s+\d+$/i.test(rawName);
      seen.set(id, {
        id,
        rawKey: plate || code,
        plate,
        code,
        name: isGeneric ? "" : rawName,
        shortLabel: plate || rawName || code,
        fullLabel: !isGeneric && plate ? `${rawName} · ${plate}` : plate || rawName || code,
        icon: dev.vehicle_type === "motorcycle" ? "mdi:motorbike" : "mdi:car",
      });
    }

    const extraKeys = [
      ...(byVeh && typeof byVeh === "object" ? Object.keys(byVeh) : []),
      ...movs.map((m) => String(m?.license_plate || "").trim()),
    ];
    for (const rawKey of extraKeys) {
      const clean = String(rawKey || "").trim();
      const id = clean.toUpperCase();
      if (!id || seen.has(id)) continue;
      seen.set(id, {
        id,
        rawKey: clean,
        plate: id,
        code: "",
        name: "",
        shortLabel: id,
        fullLabel: id,
        icon: "mdi:car",
      });
    }
    return [...seen.values()];
  }

  _activeVehicle(vehicles) {
    if (!this._selectedVehicle || this._selectedVehicle === "all") return "all";
    const norm = String(this._selectedVehicle).trim().toUpperCase();
    return vehicles.some((v) => v.id === norm) ? norm : "all";
  }

  _movementMatchesVehicle(mov, vehicle) {
    if (!vehicle || vehicle === "all") return true;
    const mPlate = String(mov?.license_plate || "").trim().toUpperCase();
    const mCode = String(mov?.device_code || "").trim().toUpperCase();
    if (mPlate && (mPlate === vehicle.id || (vehicle.plate && mPlate === vehicle.plate))) {
      return true;
    }
    if (vehicle.code && mCode && mCode === vehicle.code.toUpperCase()) return true;
    return false;
  }

  _renderStage(t, palette) {
    const hass = this._hass;
    const mode = this._chartMode;
    const vehicles = this._getVehicles();
    const activeVehId = this._activeVehicle(vehicles);
    const hasVehicleBar = mode !== "invoices" && vehicles.length > 1;
    const { items, years, activeYear } = this._getStageDataset(mode);
    const hasData = items.length > 0;
    const pinned =
      this._pinnedIdx !== null && this._pinnedIdx >= 0 && this._pinnedIdx < items.length
        ? items[this._pinnedIdx]
        : null;

    let leftPillHtml = "";
    if (!hasData) {
      leftPillHtml = `<div class="stage-pill"><span class="label">${escapeHtml(t[`mode_${mode}`])}</span></div>`;
    } else if (mode === "spend") {
      if (pinned) {
        const lbl = `${fmtMonthNum(hass, pinned.month_num, pinned.year, "short")} ${pinned.year || ""}`.trim();
        leftPillHtml = `
          <div class="stage-pill">
            <span class="label">${escapeHtml(lbl)}</span>
            <span>${escapeHtml(fmtMoney(hass, pinned.total))}</span>
            <button type="button" class="pill-clear" data-action="unpin-bar" aria-label="${escapeHtml(t.clear_selection)}" title="${escapeHtml(t.clear_selection)}">
              <ha-icon icon="mdi:close" aria-hidden="true"></ha-icon>
            </button>
          </div>
        `;
      } else {
        const sum = items.reduce((acc, m) => acc + Number(m.total || 0), 0);
        leftPillHtml = `
          <div class="stage-pill">
            <span class="label">${escapeHtml(t.total_label)}</span>
            <span>${escapeHtml(fmtMoney(hass, sum))}</span>
          </div>
        `;
      }
    } else if (mode === "transits") {
      if (pinned) {
        const lbl = `${fmtMonthNum(hass, pinned.month_num, pinned.year, "short")} ${pinned.year || ""}`.trim();
        const cnt = Number(pinned.transits || 0);
        leftPillHtml = `
          <div class="stage-pill">
            <span class="label">${escapeHtml(lbl)}</span>
            <span>${escapeHtml(fmtNum(hass, cnt, 0))} ${escapeHtml(cnt === 1 ? t.trip_singular : t.trips_short)}</span>
            <button type="button" class="pill-clear" data-action="unpin-bar" aria-label="${escapeHtml(t.clear_selection)}" title="${escapeHtml(t.clear_selection)}">
              <ha-icon icon="mdi:close" aria-hidden="true"></ha-icon>
            </button>
          </div>
        `;
      } else {
        const cnt = items.reduce((acc, m) => acc + Number(m.transits || 0), 0);
        leftPillHtml = `
          <div class="stage-pill">
            <span class="label">${escapeHtml(t.transits_label)}</span>
            <span>${escapeHtml(fmtNum(hass, cnt, 0))}</span>
          </div>
        `;
      }
    } else {
      if (pinned) {
        const lbl = fmtDate(hass, pinned.invoice_date, { month: "short", year: "numeric" });
        leftPillHtml = `
          <div class="stage-pill">
            <span class="label">${escapeHtml(lbl)}</span>
            <span>${escapeHtml(fmtMoney(hass, pinned.amount))}</span>
            <button type="button" class="pill-clear" data-action="unpin-bar" aria-label="${escapeHtml(t.clear_selection)}" title="${escapeHtml(t.clear_selection)}">
              <ha-icon icon="mdi:close" aria-hidden="true"></ha-icon>
            </button>
          </div>
        `;
      } else {
        const sum = items.reduce((acc, inv) => acc + Number(inv.amount || 0), 0);
        leftPillHtml = `
          <div class="stage-pill">
            <span class="label">${escapeHtml(t.total_label)}</span>
            <span>${escapeHtml(fmtMoney(hass, sum))}</span>
          </div>
        `;
      }
    }

    const yrIdx = years.indexOf(activeYear);
    const yearStepperHtml =
      this._chartRange === "year" && activeYear
        ? `
          <div class="stage-pill stepper">
            <button type="button" class="pill-nav" data-action="year-prev" ${yrIdx <= 0 ? "disabled" : ""} aria-label="${escapeHtml(t.prev_year)}">
              <ha-icon icon="mdi:chevron-left" aria-hidden="true"></ha-icon>
            </button>
            <span>${escapeHtml(String(activeYear))}</span>
            <button type="button" class="pill-nav" data-action="year-next" ${yrIdx >= years.length - 1 ? "disabled" : ""} aria-label="${escapeHtml(t.next_year)}">
              <ha-icon icon="mdi:chevron-right" aria-hidden="true"></ha-icon>
            </button>
          </div>
        `
        : "";

    const rangePillHtml = hasData
      ? `
        <div class="range-pill" role="radiogroup">
          <button type="button" class="range-btn" role="radio" aria-checked="${this._chartRange === "6m" ? "true" : "false"}" data-action="range" data-range="6m">${escapeHtml(t.range_6m)}</button>
          <button type="button" class="range-btn" role="radio" aria-checked="${this._chartRange === "12m" ? "true" : "false"}" data-action="range" data-range="12m">${escapeHtml(t.range_12m)}</button>
          ${years.length > 0 ? `<button type="button" class="range-btn" role="radio" aria-checked="${this._chartRange === "year" ? "true" : "false"}" data-action="range" data-range="year">${escapeHtml(t.range_year)}</button>` : ""}
        </div>
      `
      : "";

    // Footer breakdown strip
    let footerHtml = "";
    if (hasData) {
      const scope = pinned ? [pinned] : items;
      if (mode === "invoices") {
        const paidSum = scope
          .filter((i) => i.status === "paid")
          .reduce((a, i) => a + Number(i.amount || 0), 0);
        const pendSum = scope
          .filter((i) => i.status === "to_debit")
          .reduce((a, i) => a + Number(i.amount || 0), 0);
        const errSum = scope
          .filter((i) => i.status === "unpaid" || i.status === "payment_error")
          .reduce((a, i) => a + Number(i.amount || 0), 0);
        const tot = paidSum + pendSum + errSum;
        const bars = [
          { val: paidSum, col: palette.base, label: t.inv_paid },
          { val: pendSum, col: palette.warning, label: t.inv_to_debit },
          { val: errSum, col: palette.error, label: t.inv_unpaid },
        ];
        footerHtml = this._renderSplitFooter(bars, tot, true);
      } else {
        const tollSum = scope.reduce((a, m) => a + Math.max(0, Number(m.toll || 0)), 0);
        const parkSum = scope.reduce((a, m) => a + Math.max(0, Number(m.parking || 0)), 0);
        const otherSum = scope.reduce(
          (a, m) =>
            a +
            Math.max(0, Number(m.area_c || 0)) +
            Math.max(0, Number(m.ferry || 0)) +
            Math.max(0, Number(m.other || 0)),
          0
        );
        const tot = tollSum + parkSum + otherSum;
        const bars = [
          { val: tollSum, col: palette.toll, label: t.cat_toll },
          { val: parkSum, col: palette.parking, label: t.cat_parking },
          { val: otherSum, col: palette.other_mob, label: t.cat_other_mob },
        ];
        footerHtml = this._renderSplitFooter(bars, tot, mode === "spend");
      }
    }

    const vehicleBarHtml = hasVehicleBar
      ? `
        <div class="vehicle-bar" role="group" aria-label="${escapeHtml(t.vehicle_filter_label)}">
          <button type="button" class="v-pill" aria-pressed="${activeVehId === "all" ? "true" : "false"}" data-action="vehicle-filter" data-vehicle="all">
            <ha-icon icon="mdi:car-multiple" aria-hidden="true"></ha-icon>
            <span>${escapeHtml(t.filter_all)}</span>
          </button>
          ${vehicles
            .map(
              (v) => `
            <button type="button" class="v-pill" aria-pressed="${v.id === activeVehId ? "true" : "false"}" data-action="vehicle-filter" data-vehicle="${escapeHtml(v.id)}" title="${escapeHtml(v.fullLabel)}">
              <ha-icon icon="${escapeHtml(v.icon)}" aria-hidden="true"></ha-icon>
              <span>${escapeHtml(v.shortLabel)}</span>
            </button>
          `
            )
            .join("")}
        </div>
      `
      : "";

    return `
      <div class="stage-wrap ${hasVehicleBar ? "has-vehicle-bar" : ""}">
        <div class="stage-tools">
          ${leftPillHtml}
          <div style="display:flex;align-items:center;gap:6px;flex:none">
            ${yearStepperHtml}
            ${rangePillHtml}
          </div>
        </div>
        ${vehicleBarHtml}
        ${
          hasData
            ? `
          <div class="chart" data-chart="${escapeHtml(mode)}">
            <div class="svg-host"></div>
            <div class="tooltip" hidden></div>
          </div>
          ${footerHtml}
        `
            : `
          <div class="stage-empty">
            <ha-icon icon="mdi:chart-bar" aria-hidden="true"></ha-icon>
            <span>${escapeHtml(t.chart_empty)}</span>
          </div>
        `
        }
      </div>
    `;
  }

  _renderSplitFooter(bars, total, showMoneyFlag) {
    const hass = this._hass;
    const nonZero = bars.filter((b) => b.val > 0);
    const segsHtml =
      total > 0 && nonZero.length
        ? nonZero
            .map(
              (b) =>
                `<span style="flex:${(b.val / total).toFixed(4)};background:${rgbCss(b.col)}"></span>`
            )
            .join("")
        : `<span class="empty-bar"></span>`;

    const showMoney = showMoneyFlag && !bars.every((b) => b.val === 0);
    const legendHtml = bars
      .map(
        (b) => `
        <span class="band-pill">
          <span class="dot" style="background:${rgbCss(b.col)}"></span>
          <span>${escapeHtml(b.label)}</span>
          <span class="pct">${total > 0 ? escapeHtml(fmtPercent(hass, b.val, total)) : "0%"}</span>
          ${showMoney && b.val > 0 ? `<span class="band-amt muted">${escapeHtml(fmtMoney(hass, b.val))}</span>` : ""}
        </span>
      `
      )
      .join("");

    return `
      <div class="stage-footer">
        <div class="split-bar">${segsHtml}</div>
        <div class="band-strip">${legendHtml}</div>
      </div>
    `;
  }

  // -------------------------------------------------------------------------
  // Interactive SVG Bar Charts (Spend, Transits, Invoices)
  // -------------------------------------------------------------------------
  _renderActiveChart() {
    const chartEl = this.shadowRoot?.querySelector(".chart");
    if (!chartEl) return;
    const host = chartEl.querySelector(".svg-host");
    const tip = chartEl.querySelector(".tooltip");
    if (!host || !tip) return;

    const W = this._chartWidth || chartEl.clientWidth || 420;
    const kind = chartEl.dataset.chart;
    const palette = this._resolvePalette();
    const t = getStrings(this._hass);
    const { items } = this._getStageDataset(kind);
    if (!items.length) return;

    if (kind === "spend") {
      this._drawEnergyChart(host, tip, W, 168, {
        unit: "€",
        ariaLabel: t.chart_label_spend,
        items,
        getLabel: (m) => fmtMonthNum(this._hass, m.month_num, m.year, "short"),
        getSegments: (m) => {
          const toll = Math.max(0, Number(m.toll || 0));
          const parking = Math.max(0, Number(m.parking || 0));
          const otherMob =
            Math.max(0, Number(m.area_c || 0)) +
            Math.max(0, Number(m.ferry || 0)) +
            Math.max(0, Number(m.other || 0));
          const segs = [
            { key: "toll", value: toll, color: palette.toll },
            { key: "parking", value: parking, color: palette.parking },
            { key: "other_mob", value: otherMob, color: palette.other_mob },
          ].filter((s) => s.value > 0);
          if (!segs.length && Number(m.total || 0) > 0) {
            return [{ key: "total", value: Number(m.total), color: palette.base }];
          }
          return segs;
        },
        buildTooltip: (m) => {
          const title = `${fmtMonthNum(this._hass, m.month_num, m.year, "long")} ${m.year || ""}`.trim();
          const rows = [];
          const otherMob =
            Number(m.area_c || 0) + Number(m.ferry || 0) + Number(m.other || 0);
          const entries = [
            [t.cat_other_mob, otherMob, palette.other_mob],
            [t.cat_parking, Number(m.parking || 0), palette.parking],
            [t.cat_toll, Number(m.toll || 0), palette.toll],
          ];
          for (const [label, val, col] of entries) {
            if (val > 0) {
              rows.push(
                `<div class="tip-row"><span class="tip-marker" style="background:${rgbCss(col)}"></span><span class="tip-name">${escapeHtml(label)}</span><span class="tip-value">${escapeHtml(fmtMoney(this._hass, val))}</span></div>`
              );
            }
          }
          rows.push(
            `<div class="tip-row tip-total"><span class="tip-name">${escapeHtml(t.total_label)}</span><span class="tip-value">${escapeHtml(fmtMoney(this._hass, m.total))}</span></div>`
          );
          if (m.transits != null) {
            rows.push(
              `<div class="tip-row"><span class="tip-name">${escapeHtml(t.transits_label)}</span><span class="tip-value">${escapeHtml(fmtNum(this._hass, m.transits, 0))}</span></div>`
            );
          }
          return `<div class="tip-title">${escapeHtml(title)}</div>${rows.join("")}`;
        },
      });
    } else if (kind === "transits") {
      this._drawEnergyChart(host, tip, W, 168, {
        unit: "#",
        ariaLabel: t.chart_label_transits,
        items,
        getLabel: (m) => fmtMonthNum(this._hass, m.month_num, m.year, "short"),
        getSegments: (m) => {
          const cnt = Math.max(0, Number(m.transits || 0));
          return cnt > 0 ? [{ key: "transits", value: cnt, color: palette.base }] : [];
        },
        buildTooltip: (m) => {
          const title = `${fmtMonthNum(this._hass, m.month_num, m.year, "long")} ${m.year || ""}`.trim();
          const cnt = Number(m.transits || 0);
          const tot = Number(m.total || 0);
          const avg = cnt > 0 ? tot / cnt : 0;
          return `
            <div class="tip-title">${escapeHtml(title)}</div>
            <div class="tip-row"><span class="tip-marker" style="background:${rgbCss(palette.base)}"></span><span class="tip-name">${escapeHtml(t.transits_label)}</span><span class="tip-value">${escapeHtml(fmtNum(this._hass, cnt, 0))}</span></div>
            <div class="tip-row"><span class="tip-name">${escapeHtml(t.total_label)}</span><span class="tip-value">${escapeHtml(fmtMoney(this._hass, tot))}</span></div>
            ${cnt > 0 ? `<div class="tip-row"><span class="tip-name">${escapeHtml(t.avg_trip_label)}</span><span class="tip-value">${escapeHtml(fmtMoney(this._hass, avg))}</span></div>` : ""}
          `;
        },
      });
    } else if (kind === "invoices") {
      const invColor = (inv) =>
        inv.status === "unpaid" || inv.status === "payment_error"
          ? palette.error
          : inv.status === "to_debit"
            ? palette.warning
            : palette.base;
      this._drawEnergyChart(host, tip, W, 168, {
        unit: "€",
        ariaLabel: t.chart_label_invoices,
        items,
        getLabel: (inv) => capitalize(fmtDate(this._hass, inv.invoice_date, { month: "short" })),
        getSegments: (inv) => {
          const amt = Math.max(0, Number(inv.amount || 0));
          return amt > 0 ? [{ key: "inv", value: amt, color: invColor(inv) }] : [];
        },
        buildTooltip: (inv) => {
          const dateTxt = fmtDate(this._hass, inv.invoice_date, {
            day: "numeric",
            month: "short",
            year: "numeric",
          });
          const statusLbl = t[`inv_${inv.status}`] || inv.status || "";
          return `
            <div class="tip-title">${escapeHtml(dateTxt)}</div>
            <div class="tip-row"><span class="tip-marker" style="background:${rgbCss(invColor(inv))}"></span><span class="tip-name">${escapeHtml(t.invoice_label)}</span><span class="tip-value">${escapeHtml(fmtMoney(this._hass, inv.amount))}</span></div>
            <div class="tip-row"><span class="tip-name">${escapeHtml(inv.invoice_number || "")}</span><span class="tip-value">${escapeHtml(statusLbl)}</span></div>
          `;
        },
      });
    }
  }

  _drawEnergyChart(host, tip, W, H, opts) {
    const { items, unit, ariaLabel, getLabel, getSegments, buildTooltip } = opts;
    const n = items.length;
    const totals = items.map((item) => getSegments(item).reduce((acc, s) => acc + s.value, 0));
    const maxVal = Math.max(1, ...totals);
    const scale = niceScale(0, maxVal, 4);

    const top = 20;
    const bottom = 22;
    const hasFrac = unit !== "#" && scale.ticks.some((v) => v % 1 !== 0);
    const yLabels = scale.ticks.map((v) =>
      fmtNum(this._hass, v, hasFrac ? 1 : 0, hasFrac ? 1 : 0)
    );
    const left = Math.max(28, Math.ceil(Math.max(...yLabels.map((s) => s.length)) * 7) + 8);
    const right = 4;
    const plotW = Math.max(10, W - left - right);
    const plotH = H - top - bottom;
    const y = (v) => top + ((scale.max - v) / (scale.max - scale.min)) * plotH;
    const slotW = plotW / n;
    const barW = Math.min(40, Math.max(8, slotW * 0.62));

    const parts = [];
    scale.ticks.forEach((v, i) => {
      const yy = Math.round(y(v)) + 0.5;
      const cls = v === 0 ? "grid-zero" : "grid";
      parts.push(`<line class="${cls}" x1="${left}" x2="${W - right}" y1="${yy}" y2="${yy}"/>`);
      parts.push(`<text class="ylab" x="${left - 8}" y="${yy + 4}">${escapeHtml(yLabels[i])}</text>`);
    });
    parts.push(`<text class="ylab" x="${left - 8}" y="${top - 8}">${escapeHtml(unit)}</text>`);
    parts.push(`<rect class="hover-band" x="0" y="${top}" width="0" height="${plotH}" rx="4"/>`);

    for (let i = 0; i < n; i++) {
      const x = left + slotW * i + (slotW - barW) / 2;
      const segs = getSegments(items[i]);
      let acc = 0;
      const segHtml = segs
        .map((seg, j) => {
          const out = barSegmentPath(
            x,
            barW,
            y(acc),
            y(acc + seg.value),
            seg.color,
            j === segs.length - 1
          );
          acc += seg.value;
          return out;
        })
        .join("");
      parts.push(`<g class="bar-col" data-col="${i}">${segHtml}</g>`);
    }

    const xLabels = items.map(getLabel);
    const maxChars = Math.max(1, ...xLabels.map((s) => s.length));
    const estW = maxChars * 6.5 + 8;
    const stepChoices = [1, 2, 3, 4];
    const xStep = stepChoices.find((p) => slotW * p >= estW) || 4;
    for (let i = 0; i < n; i += xStep) {
      const cx = left + slotW * (i + 0.5);
      parts.push(`<text class="xlab" x="${cx.toFixed(1)}" y="${H - 4}">${escapeHtml(xLabels[i])}</text>`);
    }

    host.innerHTML = `
      <svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${escapeHtml(ariaLabel)}">
        <title>${escapeHtml(ariaLabel)}</title>
        ${parts.join("")}
        <rect class="hit" x="${left}" y="${top}" width="${plotW}" height="${plotH}"/>
      </svg>
    `;

    const svg = host.querySelector("svg");
    const hoverBand = svg?.querySelector(".hover-band");
    if (!svg || !hoverBand) return;

    const setActiveCol = (idx) => {
      const cols = svg.querySelectorAll?.(".bar-col") || [];
      if (idx === null) {
        svg.classList?.remove("has-hover");
        for (const c of cols) c.classList?.remove("is-active");
        return;
      }
      svg.classList?.add("has-hover");
      for (const c of cols) {
        if (Number(c.getAttribute?.("data-col")) === idx) c.classList?.add("is-active");
        else c.classList?.remove("is-active");
      }
    };

    const slotIndex = (ev) => {
      const r = svg.getBoundingClientRect();
      const idx = Math.floor((ev.clientX - r.left - left) / slotW);
      return idx >= 0 && idx < n ? idx : null;
    };

    const showTip = (idx) => {
      if (idx === null) return hideTip();
      this._hoverIdx = idx;
      setActiveCol(idx);
      hoverBand.setAttribute("x", (left + slotW * idx).toFixed(1));
      hoverBand.setAttribute("width", slotW.toFixed(1));
      tip.innerHTML = buildTooltip(items[idx]);
      tip.hidden = false;
      const cx = left + slotW * (idx + 0.5);
      const tw = tip.offsetWidth || 150;
      const lx = cx < W / 2 ? cx + slotW / 2 + 8 : cx - slotW / 2 - 8 - tw;
      tip.style.left = `${Math.max(0, Math.min(W - tw, lx))}px`;
      tip.style.top = `${Math.max(0, Math.min(top, H - (tip.offsetHeight || 86)))}px`;
    };

    const restorePinnedHighlight = () => {
      if (this._pinnedIdx !== null && this._pinnedIdx < n) {
        setActiveCol(this._pinnedIdx);
        hoverBand.setAttribute("x", (left + slotW * this._pinnedIdx).toFixed(1));
        hoverBand.setAttribute("width", slotW.toFixed(1));
      } else {
        setActiveCol(null);
        hoverBand.setAttribute("width", "0");
      }
    };

    const hideTip = () => {
      this._hoverIdx = null;
      tip.hidden = true;
      restorePinnedHighlight();
    };

    svg.addEventListener("pointermove", (ev) => {
      if (ev.pointerType === "mouse") showTip(slotIndex(ev));
    });
    svg.addEventListener("pointerleave", (ev) => {
      if (ev.pointerType === "mouse") hideTip();
    });
    svg.addEventListener("click", (ev) => {
      const idx = slotIndex(ev);
      if (idx === null) return;
      this._pinnedIdx = idx === this._pinnedIdx ? null : idx;
      this._hoverIdx = this._pinnedIdx;
      this._update(true);
    });

    if (this._hoverIdx !== null && this._hoverIdx < n) {
      showTip(this._hoverIdx);
    } else {
      restorePinnedHighlight();
    }
  }

  // -------------------------------------------------------------------------
  // Tabbed Sheet Dialog (Transits, Invoices, Devices, Contract)
  // -------------------------------------------------------------------------
  _renderSheet() {
    const t = getStrings(this._hass);
    const titleEl = this.shadowRoot?.getElementById("sheet-title");
    const tabsEl = this.shadowRoot?.getElementById("sheet-tabs");
    const contentEl = this.shadowRoot?.getElementById("sheet-content");
    const closeBtn = this.shadowRoot?.getElementById("sheet-close-btn");
    if (!titleEl || !tabsEl || !contentEl) return;

    const active = this._activeSheet || "transits";
    const meta = SHEETS.find((s) => s.id === active) || SHEETS[0];
    titleEl.textContent = t[meta.key];
    if (closeBtn) closeBtn.setAttribute("aria-label", t.close);

    tabsEl.innerHTML = SHEETS.map(
      (s) => `
      <button type="button" class="chip" role="tab" aria-selected="${s.id === active ? "true" : "false"}" data-action="sheet" data-sheet="${escapeHtml(s.id)}">
        <ha-icon icon="${escapeHtml(s.icon)}" aria-hidden="true"></ha-icon>
        <span>${escapeHtml(t[s.key])}</span>
      </button>
    `
    ).join("");

    if (active === "transits") contentEl.innerHTML = this._renderTransitsSheet(t);
    else if (active === "invoices") contentEl.innerHTML = this._renderInvoicesSheet(t);
    else if (active === "devices") contentEl.innerHTML = this._renderDevicesSheet(t);
    else contentEl.innerHTML = this._renderContractSheet(t);
  }

  _categoryIcon(cat) {
    if (cat === "parking") return "mdi:parking";
    if (cat === "area_c") return "mdi:city-variant-outline";
    if (cat === "ferry") return "mdi:ferry";
    if (cat === "cashback") return "mdi:wallet-outline";
    return "mdi:highway";
  }

  _renderTransitsSheet(t) {
    const hass = this._hass;
    const unbilledAttrs = this._getState("unbilled_total")?.attributes || {};
    const unbilledTotal = numState(this._getState("unbilled_total"));
    const tolls = Number(unbilledAttrs.tolls_unbilled || 0);
    const parking = Number(unbilledAttrs.parking_unbilled || 0);
    const areaC = Number(unbilledAttrs.area_c_unbilled || 0);
    const ferry = Number(unbilledAttrs.ferry_unbilled || 0);
    const subFee = Number(unbilledAttrs.subscription_fee || 0);
    const otherFee = Number(unbilledAttrs.other_charges || 0);

    const breakdownRows = [
      { icon: "mdi:highway", label: t.row_tolls_unbilled, val: fmtMoney(hass, tolls), show: tolls > 0 },
      { icon: "mdi:parking", label: t.row_parking_unbilled, val: fmtMoney(hass, parking), show: parking > 0 },
      { icon: "mdi:city-variant-outline", label: t.row_area_c_unbilled, val: fmtMoney(hass, areaC), show: areaC > 0 },
      { icon: "mdi:ferry", label: t.row_ferry_unbilled, val: fmtMoney(hass, ferry), show: ferry > 0 },
      { icon: "mdi:calendar-month-outline", label: t.row_subscription_fee, val: fmtMoney(hass, subFee), show: subFee > 0 },
      { icon: "mdi:tag-outline", label: t.row_other_charges, val: fmtMoney(hass, otherFee), show: otherFee > 0 },
    ].filter((r) => r.show);

    const unbilledHtml = `
      <div class="group">
        <h3 class="group-title">${escapeHtml(t.group_unbilled)}</h3>
        <div class="group-rows">
          ${breakdownRows
            .map(
              (r) => `
            <div class="row">
              <div class="row-head">
                <ha-icon class="row-icon" icon="${escapeHtml(r.icon)}" aria-hidden="true"></ha-icon>
                <span class="row-name">${escapeHtml(r.label)}</span>
              </div>
              <span class="row-value">${escapeHtml(r.val)}</span>
            </div>
          `
            )
            .join("")}
          <div class="row total-row">
            <div class="row-head">
              <ha-icon class="row-icon" icon="mdi:cash-clock" aria-hidden="true"></ha-icon>
              <span class="row-name">${escapeHtml(t.row_total_unbilled)}</span>
            </div>
            <span class="row-value strong">${escapeHtml(fmtMoney(hass, unbilledTotal))}</span>
          </div>
        </div>
      </div>
    `;

    const vehicles = this._getVehicles();
    const activeVehId = this._activeVehicle(vehicles);
    const activeVehObj =
      activeVehId !== "all" ? vehicles.find((v) => v.id === activeVehId) : null;

    const rawMovs = this._getAttr("last_movement_amount", "recent_movements", []) || [];
    const rawAnomalies = this._getAttr("anomaly_movements_count", "anomalies", []) || [];
    const allMovs = activeVehObj
      ? rawMovs.filter((m) => this._movementMatchesVehicle(m, activeVehObj))
      : rawMovs;
    const anomalies = activeVehObj
      ? rawAnomalies.filter((m) => this._movementMatchesVehicle(m, activeVehObj))
      : rawAnomalies;

    const vehicleFilterHtml =
      vehicles.length > 1
        ? `
      <div class="filter-bar" role="group" aria-label="${escapeHtml(t.vehicle_filter_label)}">
        <button type="button" class="chip" aria-pressed="${activeVehId === "all" ? "true" : "false"}" data-action="vehicle-filter" data-vehicle="all">
          <ha-icon icon="mdi:car-multiple" aria-hidden="true"></ha-icon>
          <span>${escapeHtml(t.filter_all_vehicles)}</span>
        </button>
        ${vehicles
          .map(
            (v) => `
          <button type="button" class="chip" aria-pressed="${v.id === activeVehId ? "true" : "false"}" data-action="vehicle-filter" data-vehicle="${escapeHtml(v.id)}" title="${escapeHtml(v.fullLabel)}">
            <ha-icon icon="${escapeHtml(v.icon)}" aria-hidden="true"></ha-icon>
            <span>${escapeHtml(v.shortLabel)}</span>
          </button>
        `
          )
          .join("")}
      </div>
    `
        : "";

    const filters = [
      { id: "all", label: t.filter_all },
      { id: "toll", label: t.cat_toll },
      { id: "parking", label: t.cat_parking },
      { id: "area_c", label: t.cat_area_c },
      ...(anomalies.length > 0 ? [{ id: "anomalies", label: `${t.filter_anomalies} (${anomalies.length})` }] : []),
    ];

    const activeFilter = filters.some((f) => f.id === this._transitFilter) ? this._transitFilter : "all";
    const list =
      activeFilter === "anomalies"
        ? anomalies
        : activeFilter === "all"
          ? allMovs
          : allMovs.filter((m) => m.category === activeFilter);

    const filterHtml = `
      ${vehicleFilterHtml}
      <div class="filter-bar">
        ${filters
          .map(
            (f) => `
          <button type="button" class="chip no-icon" aria-pressed="${f.id === activeFilter ? "true" : "false"}" data-action="transit-filter" data-filter="${escapeHtml(f.id)}">
            <span>${escapeHtml(f.label)}</span>
          </button>
        `
          )
          .join("")}
      </div>
    `;

    const listHtml = list.length
      ? `
        <div class="item-list">
          ${list
            .slice(0, 30)
            .map((m, idx) => {
              const isOpen = this._expandedTransits.has(idx);
              const isAnomaly = m.status === "to_verify" || m.status === "error";
              const tone = isAnomaly
                ? "var(--warning-color, #ffa600)"
                : m.status === "billed"
                  ? "var(--card-accent)"
                  : "var(--info-color, #039be5)";
              const dateTxt = fmtDate(hass, m.date, { day: "numeric", month: "short", year: "numeric" });
              const stLabel = t[`mov_${m.status}`] || m.status || "";
              const subParts = [dateTxt, m.license_plate, stLabel].filter(Boolean);
              const catLabel = t[`cat_${m.category}`] || m.category || "";
              return `
                <div class="item-card ${isOpen ? "open" : ""}">
                  <button type="button" class="item-head" data-action="toggle-transit" data-index="${idx}" aria-expanded="${isOpen ? "true" : "false"}">
                    <div class="item-dot" style="--item-tone:${tone}">
                      <ha-icon icon="${escapeHtml(isAnomaly ? "mdi:alert-outline" : this._categoryIcon(m.category))}" aria-hidden="true"></ha-icon>
                    </div>
                    <div class="item-info">
                      <span class="item-title">${escapeHtml(m.route || "-")}</span>
                      <span class="item-sub">${escapeHtml(subParts.join(" · "))}</span>
                    </div>
                    <span class="item-amount">${escapeHtml(fmtMoney(hass, m.amount))}</span>
                    <ha-icon class="chevron" icon="mdi:chevron-down" aria-hidden="true"></ha-icon>
                  </button>
                  ${
                    isOpen
                      ? `
                    <div class="group-rows">
                      <div class="row">
                        <div class="row-head"><span class="row-name">${escapeHtml(t.row_datetime)}</span></div>
                        <span class="row-value">${escapeHtml([dateTxt, m.time].filter(Boolean).join(" · "))}</span>
                      </div>
                      <div class="row">
                        <div class="row-head"><span class="row-name">${escapeHtml(t.row_category)}</span></div>
                        <span class="row-value">${escapeHtml(catLabel)}</span>
                      </div>
                      ${m.license_plate ? `<div class="row"><div class="row-head"><span class="row-name">${escapeHtml(t.row_plate)}</span></div><span class="row-value"><span class="plate-pill">${escapeHtml(m.license_plate)}</span></span></div>` : ""}
                      ${m.device_code ? `<div class="row"><div class="row-head"><span class="row-name">${escapeHtml(t.row_device)}</span></div><span class="row-value">${escapeHtml(m.device_code)}</span></div>` : ""}
                      <div class="row">
                        <div class="row-head"><span class="row-name">${escapeHtml(t.row_status)}</span></div>
                        <span class="row-value">${escapeHtml(stLabel)}</span>
                      </div>
                      ${Number(m.discount_amount || 0) > 0 ? `<div class="row"><div class="row-head"><span class="row-name">${escapeHtml(t.row_discount)}</span></div><span class="row-value">-${escapeHtml(fmtMoney(hass, m.discount_amount))}</span></div>` : ""}
                      ${m.invoice_number ? `<div class="row"><div class="row-head"><span class="row-name">${escapeHtml(t.row_invoice_ref)}</span></div><span class="row-value">${escapeHtml(m.invoice_number)}</span></div>` : ""}
                    </div>
                  `
                      : ""
                  }
                </div>
              `;
            })
            .join("")}
        </div>
      `
      : `<p class="empty">${escapeHtml(t.no_transits)}</p>`;

    return `
      ${unbilledHtml}
      <div class="group">
        <h3 class="group-title">${escapeHtml(t.group_recent_transits)}</h3>
        ${filterHtml}
        ${listHtml}
      </div>
    `;
  }

  _renderInvoicesSheet(t) {
    const hass = this._hass;
    const yearSpend = numState(this._getState("yearly_spend"));
    const avgMonth = numState(this._getState("average_monthly_spend"));
    const unpaidBal = numState(this._getState("unpaid_balance"));
    const invoices = this._getAttr("last_invoice_amount", "invoices_history", []) || [];

    const summaryHtml = `
      <div class="group">
        <h3 class="group-title">${escapeHtml(t.group_invoices_summary)}</h3>
        <div class="mt-grid">
          <button type="button" class="mt-tile" data-action="more-info" data-key="yearly_spend">
            <div class="mt-tile-text">
              <span class="mt-name">${escapeHtml(t.summary_yearly_spend)}</span>
              <span class="mt-val">${yearSpend !== null ? escapeHtml(fmtMoney(hass, yearSpend)) : "-"}</span>
            </div>
          </button>
          <button type="button" class="mt-tile" data-action="more-info" data-key="average_monthly_spend">
            <div class="mt-tile-text">
              <span class="mt-name">${escapeHtml(t.summary_avg_month)}</span>
              <span class="mt-val">${avgMonth !== null ? escapeHtml(fmtMoney(hass, avgMonth)) : "-"}</span>
            </div>
          </button>
          <button type="button" class="mt-tile" data-action="more-info" data-key="unpaid_balance">
            <div class="mt-tile-text">
              <span class="mt-name">${escapeHtml(t.summary_open_balance)}</span>
              <span class="mt-val">${escapeHtml(fmtMoney(hass, unpaidBal))}</span>
            </div>
          </button>
        </div>
      </div>
    `;

    const listHtml = invoices.length
      ? `
        <div class="item-list">
          ${invoices
            .map((inv, idx) => {
              const isOpen = this._expandedInvoices.has(idx);
              const isErr = inv.status === "unpaid" || inv.status === "payment_error";
              const isPend = inv.status === "to_debit";
              const tone = isErr
                ? "var(--error-color, #db4437)"
                : isPend
                  ? "var(--warning-color, #ffa600)"
                  : "var(--success-color, #43a047)";
              const icon = isErr
                ? "mdi:receipt-text-remove"
                : isPend
                  ? "mdi:receipt-text-clock"
                  : "mdi:receipt-text-check";
              const dateTxt = fmtDate(hass, inv.invoice_date, {
                day: "numeric",
                month: "short",
                year: "numeric",
              });
              const statusTxt = t[`inv_${inv.status}`] || inv.status || "";
              const sub = [dateTxt, inv.merchant_name, statusTxt].filter(Boolean).join(" · ");
              return `
                <div class="item-card ${isOpen ? "open" : ""}">
                  <button type="button" class="item-head" data-action="toggle-invoice" data-index="${idx}" aria-expanded="${isOpen ? "true" : "false"}">
                    <div class="item-dot" style="--item-tone:${tone}">
                      <ha-icon icon="${icon}" aria-hidden="true"></ha-icon>
                    </div>
                    <div class="item-info">
                      <span class="item-title">${escapeHtml(inv.invoice_number || t.invoice_label)}</span>
                      <span class="item-sub">${escapeHtml(sub)}</span>
                    </div>
                    <span class="item-amount">${escapeHtml(fmtMoney(hass, inv.amount))}</span>
                    <ha-icon class="chevron" icon="mdi:chevron-down" aria-hidden="true"></ha-icon>
                  </button>
                  ${
                    isOpen
                      ? `
                    <div class="group-rows">
                      <div class="row">
                        <div class="row-head"><span class="row-name">${escapeHtml(t.row_status)}</span></div>
                        <span class="row-value">${escapeHtml(statusTxt)}</span>
                      </div>
                      <div class="row">
                        <div class="row-head"><span class="row-name">${escapeHtml(t.row_merchant)}</span></div>
                        <span class="row-value">${escapeHtml(inv.merchant_name || "UnipolMove")}</span>
                      </div>
                      ${inv.country ? `<div class="row"><div class="row-head"><span class="row-name">${escapeHtml(t.row_country)}</span></div><span class="row-value">${escapeHtml(inv.country)}</span></div>` : ""}
                      <div class="row">
                        <div class="row-head"><span class="row-name">${escapeHtml(t.row_pdf_status)}</span></div>
                        <span class="row-value">${escapeHtml(inv.pdf_ready ? t.pdf_available : t.pdf_processing)}</span>
                      </div>
                    </div>
                  `
                      : ""
                  }
                </div>
              `;
            })
            .join("")}
        </div>
      `
      : `<p class="empty">${escapeHtml(this._getState("last_invoice_amount")?.state === "unavailable" ? t.unavailable : t.no_invoices)}</p>`;

    return `
      ${summaryHtml}
      <div class="group">
        <h3 class="group-title">${escapeHtml(t.group_invoices_history)}</h3>
        ${listHtml}
      </div>
    `;
  }

  _renderDevicesSheet(t) {
    const hass = this._hass;
    const planAttrs = this._getState("active_plan")?.attributes || {};
    const devices = planAttrs.devices || [];
    const activeCount = Number(planAttrs.active_devices_count || 0);
    const totalCount = devices.length;
    const europeOn = Boolean(planAttrs.european_enabled);
    const totalDevSpend = devices.reduce((a, d) => a + Math.max(0, Number(d.yearly_spend || 0)), 0);

    const summaryPct = totalCount > 0 ? Math.round((activeCount / totalCount) * 100) : 0;
    const summaryTitle = t.summary_devices_active
      .replace("{active}", String(activeCount))
      .replace("{total}", String(totalCount));
    const summaryHtml = `
      <div class="mt-summary ${activeCount > 0 ? "ok" : ""}">
        ${ringGaugeHtml(
          summaryPct,
          56,
          5,
          activeCount > 0 ? "ok" : "",
          `<span class="mt-summary-pct">${escapeHtml(String(activeCount))}</span>`,
          summaryTitle
        )}
        <div class="mt-summary-text">
          <span class="mt-summary-title">${escapeHtml(summaryTitle)}</span>
          <span class="muted">${escapeHtml(europeOn ? t.summary_europe_on : t.summary_europe_off)}</span>
        </div>
      </div>
    `;

    const cardsHtml = devices.length
      ? `
        <div class="item-list">
          ${devices
            .map((dev) => {
              const spend = Number(dev.yearly_spend || 0);
              const trips = Number(dev.yearly_transits || 0);
              const pct = totalDevSpend > 0 ? Math.round((spend / totalDevSpend) * 100) : 0;
              const isMoto = dev.vehicle_type === "motorcycle";
              const vIcon = isMoto ? "mdi:motorbike" : "mdi:car";
              const stKey = `device_status_${dev.status || "active"}`;
              const stLabel = t[stKey] || dev.status || "";
              const tone = dev.status === "active" ? "ok" : "warning";
              const services = [...(dev.extra_services || []), ...(dev.active_conventions || [])];
              return `
                <div class="device-card">
                  <div class="device-top">
                    ${ringGaugeHtml(
                      totalDevSpend > 0 ? pct : 100,
                      52,
                      5,
                      tone,
                      `<ha-icon icon="${vIcon}" aria-hidden="true"></ha-icon>`,
                      `${dev.name} ${pct}%`
                    )}
                    <div class="item-info">
                      <span class="item-title">${escapeHtml(dev.name || "OBU")}</span>
                      <div class="device-meta">
                        ${dev.license_plate ? `<span class="plate-pill">${escapeHtml(dev.license_plate)}</span>` : ""}
                        <span class="item-sub">${escapeHtml(isMoto ? t.device_motorcycle : t.device_car)} · ${escapeHtml(stLabel)}</span>
                      </div>
                    </div>
                    <div style="text-align:end;flex:none">
                      <div class="item-amount">${escapeHtml(fmtMoney(hass, spend))}</div>
                      <div class="item-sub">${escapeHtml(fmtNum(hass, trips, 0))} ${escapeHtml(trips === 1 ? t.trip_singular : t.trips_short)}</div>
                    </div>
                  </div>
                  <div class="group-rows">
                    ${dev.code ? `<div class="row"><div class="row-head"><span class="row-name">${escapeHtml(t.row_device)}</span></div><span class="row-value">${escapeHtml(dev.code)}</span></div>` : ""}
                    ${dev.pan_masked ? `<div class="row"><div class="row-head"><span class="row-name">${escapeHtml(t.device_pan)}</span></div><span class="row-value">${escapeHtml(dev.pan_masked)}</span></div>` : ""}
                    ${dev.shipment_status ? `<div class="row"><div class="row-head"><span class="row-name">${escapeHtml(t.device_tracking)}</span></div><span class="row-value">${escapeHtml(dev.shipment_status)}</span></div>` : ""}
                    ${services.length ? `<div class="row"><div class="row-head"><span class="row-name">${escapeHtml(t.device_conventions)}</span></div><span class="row-value">${escapeHtml(services.join(", "))}</span></div>` : ""}
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>
      `
      : `<p class="empty">${escapeHtml(t.no_devices)}</p>`;

    return `
      ${summaryHtml}
      <div class="group">
        <h3 class="group-title">${escapeHtml(t.group_devices_roster)}</h3>
        ${cardsHtml}
      </div>
    `;
  }

  _renderContractGroup(title, rows) {
    if (!rows.length) return "";
    return `
      <div class="group">
        <h3 class="group-title">${escapeHtml(title)}</h3>
        <div class="group-rows">
          ${rows
            .map(
              (r) => `
            <div class="row">
              ${
                r.key
                  ? `<button type="button" class="row-head" data-action="more-info" data-key="${escapeHtml(r.key)}"><ha-icon class="row-icon" icon="${escapeHtml(r.icon)}" aria-hidden="true"></ha-icon><span class="row-name">${escapeHtml(r.label)}</span></button>`
                  : `<div class="row-head"><ha-icon class="row-icon" icon="${escapeHtml(r.icon)}" aria-hidden="true"></ha-icon><span class="row-name">${escapeHtml(r.label)}</span></div>`
              }
              <span class="row-value">${escapeHtml(r.value)}</span>
            </div>
          `
            )
            .join("")}
        </div>
      </div>
    `;
  }

  _renderContractSheet(t) {
    const hass = this._hass;
    const planState = this._getState("active_plan");
    const planAttrs = planState?.attributes || {};
    const statusRaw = (this._getState("contract_status")?.state || "active").toLowerCase();
    const statusLabel = t[`status_${statusRaw}`] || statusRaw;
    const hasIssue =
      this._getState("unpaid_invoices")?.state === "on" ||
      this._getState("payment_card_expiring")?.state === "on";

    const summaryTone = hasIssue ? "warning" : statusRaw === "active" ? "ok" : "";
    const summarySub = hasIssue
      ? `${t.summary_plan_issue} · ${statusLabel}`
      : statusRaw === "active"
        ? t.summary_plan_active
        : statusLabel;
    const summaryHtml = `
      <div class="mt-summary ${summaryTone}">
        ${ringGaugeHtml(
          100,
          56,
          5,
          summaryTone,
          `<ha-icon icon="${hasIssue ? "mdi:alert-outline" : "mdi:check-decagram-outline"}" aria-hidden="true"></ha-icon>`,
          statusLabel
        )}
        <div class="mt-summary-text">
          <span class="mt-summary-title">${escapeHtml(isUsableState(planState) ? planState.state : t.card_name)}</span>
          <span class="muted">${escapeHtml(summarySub)}</span>
        </div>
      </div>
    `;

    const planRows = [
      planAttrs.contract_id ? { icon: "mdi:identifier", label: t.contract_id_label, value: planAttrs.contract_id } : null,
      isUsableState(planState) ? { icon: "mdi:file-certificate-outline", label: t.contract_plan_label, value: planState.state, key: "active_plan" } : null,
      planAttrs.package_type ? { icon: "mdi:tag-outline", label: t.contract_package_label, value: planAttrs.package_type } : null,
      planAttrs.package_price != null ? { icon: "mdi:currency-eur", label: t.contract_price_label, value: fmtMoney(hass, planAttrs.package_price) } : null,
      { icon: "mdi:earth", label: t.contract_europe_label, value: planAttrs.european_enabled ? t.yes_label : t.no_label, key: "european_toll" },
      planAttrs.mixed_use_active ? { icon: "mdi:account-check-outline", label: t.contract_mixed_label, value: t.yes_label } : null,
    ].filter(Boolean);

    const payMethod = planAttrs.payment_method || "unknown";
    const cardSuffix = [planAttrs.card_brand, planAttrs.card_pan_masked].filter(Boolean).join(" ");
    const payLabelBase = t[`pay_${payMethod}`] || t.pay_unknown;
    const payLabel =
      payMethod === "credit_card" && cardSuffix ? `${payLabelBase} · ${cardSuffix}` : payLabelBase;
    const nextDebitState = this._getState("next_debit_date");
    const adminCredit = numState(this._getState("administrative_credit"));
    const openTicketsCount = Number(
      numState(this._getState("open_support_tickets")) ?? planAttrs.open_support_tickets ?? 0
    );

    const billingRows = [
      { icon: payMethod === "sdd" ? "mdi:bank-check" : "mdi:credit-card-outline", label: t.contract_payment_label, value: payLabel, key: "direct_debit_active" },
      planAttrs.card_expiry ? { icon: "mdi:credit-card-clock-outline", label: t.contract_card_expiry_label, value: planAttrs.card_expiry, key: "payment_card_expiring" } : null,
      isUsableState(nextDebitState) ? { icon: "mdi:calendar-clock", label: t.contract_next_debit_label, value: fmtDate(hass, nextDebitState.state), key: "next_debit_date" } : null,
      adminCredit !== null && adminCredit > 0 ? { icon: "mdi:wallet-outline", label: t.contract_credit_label, value: fmtMoney(hass, adminCredit), key: "administrative_credit" } : null,
      openTicketsCount > 0 ? { icon: "mdi:lifebuoy", label: t.contract_tickets_label, value: String(openTicketsCount), key: "open_support_tickets" } : null,
    ].filter(Boolean);

    const activeServices = planAttrs.active_services || [];
    const serviceRows = activeServices.map((srv) => ({
      icon: "mdi:shield-check-outline",
      label: srv.service || "-",
      value: [srv.plate, srv.end_date ? fmtDate(hass, srv.end_date) : ""].filter(Boolean).join(" · ") || t.status_active,
    }));

    const supportTickets = (planAttrs.support_tickets || []).slice(0, 5);
    const ticketRows = supportTickets.map((tk) => ({
      icon: "mdi:lifebuoy",
      label: tk.reason || tk.ticket_number || "-",
      value: [t[`ticket_status_${tk.status}`] || tk.status, tk.date ? fmtDate(hass, tk.date) : ""]
        .filter(Boolean)
        .join(" · "),
      key: "open_support_tickets",
    }));

    return (
      summaryHtml +
      this._renderContractGroup(t.group_contract_plan, planRows) +
      this._renderContractGroup(t.group_contract_billing, billingRows) +
      (ticketRows.length ? this._renderContractGroup(t.group_contract_tickets, ticketRows) : "") +
      (serviceRows.length
        ? this._renderContractGroup(t.group_contract_services, serviceRows)
        : `<div class="group"><h3 class="group-title">${escapeHtml(t.group_contract_services)}</h3><p class="empty">${escapeHtml(t.no_services)}</p></div>`)
    );
  }
}

// ---------------------------------------------------------------------------
// Visual Card Editor using Home Assistant native <ha-form>
// ---------------------------------------------------------------------------
async function loadHaForm() {
  if (window.customElements.get("ha-form")) return;
  try {
    const helpers = await window.loadCardHelpers?.();
    const card = await helpers?.createCardElement({ type: "entities", entities: [] });
    await card?.constructor?.getConfigElement?.();
  } catch {
    // Fallback if running outside Home Assistant
  }
}

class UnipolMoveCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._form = null;
  }

  connectedCallback() {
    loadHaForm()
      .then(() => window.customElements.whenDefined("ha-form"))
      .then(() => this._syncForm())
      .catch(() => {});
  }

  setConfig(config) {
    this._config = { ...config };
    this._syncForm();
  }

  set hass(hass) {
    this._hass = hass;
    this._syncForm();
  }

  _buildSchema() {
    const t = getStrings(this._hass);
    return [
      {
        name: "device_id",
        required: true,
        selector: {
          device: {
            integration: INTEGRATION_DOMAIN,
          },
        },
      },
      {
        type: "grid",
        name: "",
        schema: [
          { name: "title", selector: { text: {} } },
          { name: "subtitle", selector: { text: {} } },
        ],
      },
      {
        type: "grid",
        name: "",
        schema: [
          { name: "icon", selector: { icon: {} } },
          { name: "color", selector: { ui_color: { default_color: "state" } } },
        ],
      },
      {
        type: "grid",
        name: "",
        schema: [
          {
            name: "default_tab",
            selector: {
              select: {
                mode: "dropdown",
                options: [
                  { value: "spend", label: t.mode_spend },
                  { value: "transits", label: t.mode_transits },
                  { value: "invoices", label: t.mode_invoices },
                ],
              },
            },
          },
          { name: "vehicle", selector: { text: {} } },
        ],
      },
      {
        name: "compact",
        selector: { boolean: {} },
      },
      {
        name: "hide_card_alert",
        selector: { boolean: {} },
      },
      {
        type: "expandable",
        name: "",
        flatten: true,
        title: t.editor_badges_section,
        icon: "mdi:tag-multiple-outline",
        schema: [
          {
            name: "badges",
            selector: {
              entity: {
                multiple: true,
                filter: [
                  { integration: INTEGRATION_DOMAIN, domain: "sensor" },
                  { integration: INTEGRATION_DOMAIN, domain: "binary_sensor" },
                ],
              },
            },
          },
        ],
      },
      {
        type: "expandable",
        name: "",
        flatten: true,
        title: t.editor_info_cards_section,
        icon: "mdi:view-grid-outline",
        schema: [
          {
            name: "info_cards",
            selector: {
              select: {
                multiple: true,
                mode: "list",
                options: [
                  { value: "unbilled", label: t.quick_unbilled },
                  { value: "last_movement", label: t.quick_last_movement },
                  { value: "month_spend", label: t.quick_month_spend },
                  { value: "yearly_spend", label: t.quick_yearly_spend },
                ],
              },
            },
          },
        ],
      },
    ];
  }

  _syncForm() {
    if (!this._hass || !this.shadowRoot || !window.customElements.get("ha-form")) return;
    const t = getStrings(this._hass);

    if (!this._form) {
      this.shadowRoot.innerHTML = `<style>:host{display:block;}</style>`;
      const form = document.createElement("ha-form");
      form.addEventListener("value-changed", (ev) => {
        const val = ev.detail.value || {};
        const next = { ...this._config, ...val };
        for (const k of ["title", "subtitle", "icon", "color", "vehicle"]) {
          if (!next[k]) delete next[k];
        }
        if (next.vehicle) next.vehicle = String(next.vehicle).trim().toUpperCase();
        if (next.default_tab === "spend") delete next.default_tab;
        if (!next.compact) delete next.compact;
        if (!next.hide_card_alert) delete next.hide_card_alert;
        if (!Array.isArray(val.badges) || val.badges.length === 0) {
          delete next.badges;
        }
        const sameList = (a, b) =>
          Array.isArray(a) && a.length === b.length && a.every((v, i) => v === b[i]);
        if (!Array.isArray(val.info_cards)) {
          next.info_cards = [];
        } else if (sameList(val.info_cards, DEFAULT_INFO_CARDS)) {
          delete next.info_cards;
        }
        this._config = next;
        fireEvent(this, "config-changed", { config: next });
      });
      this.shadowRoot.appendChild(form);
      this._form = form;
    }

    this._form.computeLabel = (schema) => {
      const labels = {
        device_id: t.editor_device,
        title: t.editor_title,
        subtitle: t.editor_subtitle,
        icon: t.editor_icon,
        color: t.editor_color,
        default_tab: t.editor_default_tab,
        vehicle: t.editor_vehicle,
        compact: t.editor_compact,
        hide_card_alert: t.editor_hide_card_alert,
        badges: "",
        info_cards: "",
      };
      return schema.name in labels ? labels[schema.name] : schema.name;
    };

    this._form.hass = this._hass;
    this._form.schema = this._buildSchema();
    this._form.data = {
      device_id: this._config.device_id || "",
      title: this._config.title || "",
      subtitle: this._config.subtitle || "",
      icon: this._config.icon || "",
      color: this._config.color || "",
      default_tab: this._config.default_tab || "spend",
      vehicle: this._config.vehicle || "",
      compact: Boolean(this._config.compact),
      hide_card_alert: Boolean(this._config.hide_card_alert),
      badges: Array.isArray(this._config.badges) ? this._config.badges : [],
      info_cards: Array.isArray(this._config.info_cards)
        ? this._config.info_cards
        : [...DEFAULT_INFO_CARDS],
    };
  }
}

// ---------------------------------------------------------------------------
// Safe Registration (survives Home Assistant's customElements registry swap)
// ---------------------------------------------------------------------------
function registerUnipolMoveCard() {
  const registry = window.customElements;
  if (!registry.get(CARD_TAG)) registry.define(CARD_TAG, UnipolMoveCard);
  if (!registry.get(EDITOR_TAG)) registry.define(EDITOR_TAG, UnipolMoveCardEditor);
}

if (
  window.customElements.get("home-assistant") ||
  window.customElements.get("hc-main") ||
  window.__UNIPOLMOVE_STANDALONE_DEMO__
) {
  registerUnipolMoveCard();
} else {
  Promise.race([
    window.customElements.whenDefined("home-assistant"),
    window.customElements.whenDefined("hc-main"),
    new Promise((resolve) => setTimeout(resolve, 30000)),
  ]).then(registerUnipolMoveCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === CARD_TAG)) {
  const navLang = (typeof navigator !== "undefined" ? navigator.language : "en").toLowerCase();
  const langKey = navLang.startsWith("it") ? "it" : "en";
  window.customCards.push({
    type: CARD_TAG,
    name: STRINGS[langKey].card_name,
    description: STRINGS[langKey].card_description,
    preview: true,
    documentationURL: "https://github.com/fabioscarparo/ha-unipolmove#lovelace-card",
  });
}

console.info(
  `%c UNIPOLMOVE CARD %c ${VERSION} `,
  "color:#fff;background:#0096ff;font-weight:500",
  "color:#0096ff;background:transparent"
);
})();
