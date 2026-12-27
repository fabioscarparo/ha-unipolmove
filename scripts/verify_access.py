"""Check login and data against a real UnipolMove account without Home Assistant.

    python3 scripts/verify_access.py

Prompts for email and password, signs in using the exact same client code as the
integration, lists discovered contracts, devices, accrued charges, recent
movements, anomalies, active services, and invoices. Nothing is written to disk
unless you pass --save, which stores raw responses in verify_<contract>.json
(contains personal data, never commit or share it).

Requires only aiohttp.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import importlib.util
import json
import sys
import time
import types
from pathlib import Path
from typing import Any

import aiohttp

PACKAGE_DIR = Path(__file__).resolve().parent.parent / "custom_components" / "unipolmove"


def _load_modules():
    """Load pure integration modules without importing Home Assistant."""
    pkg_name = "unipolmove_verify"
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(PACKAGE_DIR)]
    sys.modules[pkg_name] = pkg
    mods = {}
    for mod_name in ("const", "api"):
        spec = importlib.util.spec_from_file_location(
            f"{pkg_name}.{mod_name}", PACKAGE_DIR / f"{mod_name}.py"
        )
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"{pkg_name}.{mod_name}"] = mod
        spec.loader.exec_module(mod)
        mods[mod_name] = mod
    return mods["const"], mods["api"]


async def _fetch_movements(api_mod: Any, client: Any, cid: str) -> list[dict[str, Any]]:
    """Fetch the yearly movements; if the portal fails, show which narrower queries it answers."""
    try:
        movements, _ = await client.async_get_all_movements(cid, interval="ULTIMO_ANNO")
        return movements
    except api_mod.UnipolMoveAuthError:
        raise
    except api_mod.UnipolMoveApiError as err:
        print(f"Movements request failed (HTTP {err.status or 'timeout'}). Trying narrower queries:")
    client.failed_sections.add("movements")
    api_mod._GATEWAY_RETRY_DELAYS = ()  # show the first answer to each query
    for version, template in (
        ("v7", api_mod._MOVEMENTS_V7_PATH),
        ("v6", api_mod._MOVEMENTS_V6_PATH),
    ):
        for interval, limit in (
            ("ULTIMO_ANNO", 100),
            ("ULTIMO_ANNO", 10),
            ("ULTIMI_6_MESI", 100),
            ("ULTIMO_MESE", 100),
        ):
            started = time.monotonic()
            try:
                data = await client._async_request(
                    "GET",
                    template.format(contract_id=cid),
                    params={
                        "offset": "1",
                        "limite": str(limit),
                        "intervallo": interval,
                        "ordinaPer": "date-D",
                        "statoPagamento": "0,1,3,4",
                    },
                    referer="https://www.unipolmove.it/app/post-vendita/homepage/movements",
                )
                items = data.get("listaMovimenti") if isinstance(data, dict) else None
                result = f"ok, {len(items or [])} movements"
            except api_mod.UnipolMoveApiError as err:
                result = f"failed, HTTP {err.status or 'timeout'}"
            elapsed = time.monotonic() - started
            print(f"  {version} {interval:<13} limit={limit:<3} {elapsed:5.1f}s  {result}")
    return []


async def main(save_raw: bool, contract_override: str | None) -> int:
    """Run an interactive verification check against UnipolMove's portal API."""
    _const, api_mod = _load_modules()
    email = input("UnipolMove email: ").strip()
    password = getpass.getpass("Password: ")

    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar()) as session:
        client = api_mod.UnipolMoveApiClient(email, password, session)
        try:
            cookies = await client.async_login()
        except api_mod.UnipolMoveApiError as err:
            print(f"\nLogin failed ({type(err).__name__}): {err}")
            return 1

        print(
            f"\nLogin succeeded. Session cookies obtained "
            f"(MRHSession={'ok' if cookies.mrh_session else 'missing'})."
        )

        contracts = await client.async_get_contracts()
        contract_ids = [str(c.get("idContratto")) for c in contracts if c.get("idContratto")]
        if contract_override:
            contract_ids = [contract_override.strip()]
        print(f"Contracts found: {len(contract_ids)} ({', '.join(contract_ids) or 'none'})")

        for cid in contract_ids:
            print(f"\n=== Contract {cid} ===")
            details = await client.async_get_contract_details(cid)
            profile = await client.async_get_contract_profile(cid)
            agg = await client.async_get_aggregate_costs(cid)
            movements = await _fetch_movements(api_mod, client, cid)
            anomalies = await client.async_get_anomaly_movements(cid)
            invoices = await client.async_get_invoices(cid, limit=12)
            plates = [
                str(d.get("targa1"))
                for d in (profile.get("dispositivi") or details.get("dispositivi") or [])
                if isinstance(d, dict) and d.get("targa1")
            ]
            services = await client.async_get_activated_services(cid, plates=plates)
            unpaid_cards, expired_cards = await client.async_get_card_alerts()
            payment_cards = await client.async_get_payment_cards()
            tickets = await client.async_get_support_tickets(cid)

            devices = profile.get("dispositivi") or details.get("dispositivi") or []
            print(f"Contract status: {profile.get('statoContratto') or 'unknown'}")
            print(f"Devices ({len(devices)}):")
            for dev in devices:
                print(
                    f"  - {dev.get('nome') or 'OBU'} | Plate: {dev.get('targa1') or '-'} | "
                    f"Code: {dev.get('codiceDispositivo') or '-'} | State: {dev.get('stato') or '-'}"
                )

            print(
                f"Accrued unbilled costs: tolls={agg.get('importoScontatoTransiti', 0)} EUR, "
                f"parking={agg.get('importoScontatoParcheggi', 0)} EUR, "
                f"Area C={agg.get('importoScontatoAreaC', 0)} EUR, "
                f"ferry={agg.get('importoScontatoTraghetti', 0)} EUR"
            )
            print(f"Movements fetched (last 12 months): {len(movements)}")
            for mov in movements[:5]:
                route = (
                    f"{mov.get('inizioTratta')} - {mov.get('fineTratta')}"
                    if mov.get("inizioTratta") and mov.get("fineTratta")
                    else mov.get("nomeStruttura") or mov.get("descrizioneMovimento") or "-"
                )
                print(
                    f"  {mov.get('dataUscita') or mov.get('dataIngresso')} | "
                    f"{route} | {mov.get('saldo') or mov.get('importoAddebitato')} EUR | "
                    f"{mov.get('targa') or '-'}"
                )
            print(f"Anomalous transits: {len(anomalies)}")
            print(f"Active services/conventions: {len(services)}")
            print(f"Support tickets: {len(tickets)}")
            print(
                f"Payment cards: saved={len(payment_cards)}, "
                f"unpaid={len(unpaid_cards)}, expiring/expired={len(expired_cards)}"
            )
            invoice_groups = (
                [invoices]
                if isinstance(invoices, list)
                else [v for v in invoices.values() if isinstance(v, list)]
            )
            print(f"Invoice entries: {sum(len(group) for group in invoice_groups)}")
            if client.failed_sections:
                print(
                    "WARNING: the portal returned errors for: "
                    f"{', '.join(sorted(client.failed_sections))}. "
                    "Zeros above for these sections mean unknown, not zero."
                )
            else:
                print("All sections answered without errors.")
            client.failed_sections.clear()

            if save_raw:
                out_file = Path(f"verify_{cid}.json")
                out_file.write_text(
                    json.dumps(
                        {
                            "details": details,
                            "profile": profile,
                            "aggregate_costs": agg,
                            "movements": movements,
                            "anomalies": anomalies,
                            "invoices": invoices,
                            "services": services,
                            "tickets": tickets,
                            "payment_cards": payment_cards,
                            "unpaid_cards": unpaid_cards,
                            "expired_cards": expired_cards,
                        },
                        indent=2,
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
                print(
                    f"Raw responses saved to {out_file} "
                    "(contains personal data: never commit or share it)."
                )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--save",
        action="store_true",
        help="Save raw API responses to verify_<contract_id>.json",
    )
    parser.add_argument(
        "--contract",
        default=None,
        help="Optional contract ID override (for example P000000000)",
    )
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.save, args.contract)))
