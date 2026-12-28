"""Unit tests for the UnipolMove API client and coordinator aggregation."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import pathlib
import sys
import types
import unittest
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
COMP_DIR = REPO_ROOT / "custom_components" / "unipolmove"


def _load_modules() -> tuple[
    types.ModuleType,
    types.ModuleType,
    types.ModuleType,
    types.ModuleType,
    types.ModuleType,
]:
    """Load const, api, coordinator, sensor, and binary_sensor with minimal Home Assistant stubs."""

    class _EnumStub:
        def __getattr__(self, name: str) -> str:
            return name.lower()

    @dataclass(frozen=True, kw_only=True)
    class _BaseDesc:
        key: str = ""
        translation_key: str | None = None
        device_class: Any = None
        state_class: Any = None
        native_unit_of_measurement: str | None = None
        suggested_display_precision: int | None = None
        entity_category: Any = None
        icon: str | None = None
        options: Any = None

    class _GenericBase:
        available = True

        def __init__(self, coordinator: Any = None, *_args: Any, **_kwargs: Any) -> None:
            self.coordinator = coordinator

        def __class_getitem__(cls, _item: Any) -> type:
            return cls

    class _MemoryStore:
        """In-memory Store that keeps JSON text, like the real one does on disk."""

        files: dict[str, str] = {}

        def __init__(self, _hass: Any, _version: int, key: str, **_kwargs: Any) -> None:
            self.key = key

        def __class_getitem__(cls, _item: Any) -> type:
            return cls

        async def async_load(self) -> Any:
            return json.loads(self.files[self.key]) if self.key in self.files else None

        async def async_save(self, data: Any) -> None:
            self.files[self.key] = json.dumps(data)

    ha_stubs: dict[str, dict[str, Any]] = {
        "homeassistant": {},
        "homeassistant.components": {},
        "homeassistant.components.sensor": {
            "SensorDeviceClass": _EnumStub(),
            "SensorEntity": type("SensorEntity", (), {}),
            "SensorEntityDescription": _BaseDesc,
            "SensorStateClass": _EnumStub(),
        },
        "homeassistant.components.binary_sensor": {
            "BinarySensorDeviceClass": _EnumStub(),
            "BinarySensorEntity": type("BinarySensorEntity", (), {}),
            "BinarySensorEntityDescription": _BaseDesc,
        },
        "homeassistant.config_entries": {"ConfigEntry": object},
        "homeassistant.const": {
            "CONF_PASSWORD": "password",
            "CONF_USERNAME": "username",
            "EntityCategory": _EnumStub(),
        },
        "homeassistant.core": {"HomeAssistant": object},
        "homeassistant.exceptions": {
            "ConfigEntryAuthFailed": type("ConfigEntryAuthFailed", (Exception,), {}),
            "HomeAssistantError": type("HomeAssistantError", (Exception,), {}),
        },
        "homeassistant.helpers": {},
        "homeassistant.helpers.aiohttp_client": {
            "async_create_clientsession": lambda hass, **kwargs: None,
        },
        "homeassistant.helpers.device_registry": {"DeviceInfo": dict},
        "homeassistant.helpers.entity_platform": {"AddEntitiesCallback": Any},
        "homeassistant.helpers.storage": {"Store": _MemoryStore},
        "homeassistant.helpers.update_coordinator": {
            "CoordinatorEntity": _GenericBase,
            "DataUpdateCoordinator": _GenericBase,
            "UpdateFailed": type("UpdateFailed", (Exception,), {}),
        },
    }
    for mod_name, attrs in ha_stubs.items():
        if mod_name not in sys.modules:
            m = types.ModuleType(mod_name)
            for k, v in attrs.items():
                setattr(m, k, v)
            sys.modules[mod_name] = m
        else:
            m = sys.modules[mod_name]
            for k, v in attrs.items():
                if not hasattr(m, k):
                    setattr(m, k, v)

    # Provide lightweight aiohttp stub only if aiohttp is not installed in stdlib test env
    if "aiohttp" not in sys.modules:
        try:
            import aiohttp  # noqa: F401
        except ImportError:
            aio = types.ModuleType("aiohttp")
            aio.ClientTimeout = lambda **kw: kw
            aio.ClientError = Exception
            aio.ClientSession = object
            aio.ClientResponse = object
            aio.CookieJar = lambda: None
            sys.modules["aiohttp"] = aio

    pkg_name = "unipolmove_api_testpkg"
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(COMP_DIR)]
    pkg.UnipolMoveConfigEntry = Any
    sys.modules[pkg_name] = pkg

    def _load(sub: str) -> types.ModuleType:
        spec = importlib.util.spec_from_file_location(f"{pkg_name}.{sub}", COMP_DIR / f"{sub}.py")
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"{pkg_name}.{sub}"] = mod
        spec.loader.exec_module(mod)
        return mod

    const_mod = _load("const")
    api_mod = _load("api")
    coord_mod = _load("coordinator")
    _load("entity")
    sensor_mod = _load("sensor")
    binary_mod = _load("binary_sensor")
    return const_mod, api_mod, coord_mod, sensor_mod, binary_mod


CONST_MOD, API_MOD, COORD_MOD, SENSOR_MOD, BINARY_MOD = _load_modules()


class _FakeMorsel:
    def __init__(self, value: str) -> None:
        self.value = value


class _FakeHeaders(dict):
    def getall(self, key: str, default: Any = None) -> list[str]:
        val = self.get(key)
        if val is None:
            return default if default is not None else []
        return val if isinstance(val, list) else [val]


class _FakeResponse:
    def __init__(
        self,
        status: int = 200,
        body: Any = None,
        *,
        cookies: dict[str, str] | None = None,
        headers: dict[str, Any] | None = None,
        url: str = "https://www.unipolmove.it/api/test",
    ) -> None:
        self.status = status
        self.ok = 200 <= status < 300
        self._body = body
        self.cookies = {k: _FakeMorsel(v) for k, v in (cookies or {}).items()}
        self.headers = _FakeHeaders(headers or {"Content-Type": "application/json"})
        self.url = url

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    async def json(self, content_type: str | None = None) -> Any:
        return self._body

    async def text(self) -> str:
        if isinstance(self._body, str):
            return self._body
        if isinstance(self._body, bytes):
            return self._body.decode("utf-8", errors="ignore")
        return json.dumps(self._body) if self._body is not None else ""

    async def read(self) -> bytes:
        if isinstance(self._body, bytes):
            return self._body
        return (await self.text()).encode("utf-8")


class _FakeSession:
    def __init__(self, handlers: list[Any]) -> None:
        self._handlers = list(handlers)
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self.cookie_jar = None

    def _next(self, method: str, url: str, kwargs: dict[str, Any]) -> _FakeResponse:
        self.calls.append((method, url, kwargs))
        handler = self._handlers.pop(0)
        return handler(method, url, kwargs) if callable(handler) else handler

    def get(self, url: str, **kwargs: Any) -> _FakeResponse:
        return self._next("GET", url, kwargs)

    def post(self, url: str, **kwargs: Any) -> _FakeResponse:
        return self._next("POST", url, kwargs)

    def request(self, method: str, url: str, **kwargs: Any) -> _FakeResponse:
        return self._next(method, url, kwargs)


SAMPLE_ENV = {
    "x-unipol-canale": "WEB",
    "x-unipolTech-tenant": "tenant-abc",
    "apiConnect": {
        "headers_us": {"x-ibm-client-id": "us-id", "x-ibm-client-secret": "us-sec"},
        "headers_ut_prv": {"x-ibm-client-id": "ut-id", "x-ibm-client-secret": "ut-sec"},
        "headers_ut_prv_mobility_service": {
            "x-ibm-client-id": "mob-id",
            "x-ibm-client-secret": "mob-sec",
        },
    },
}


class TestUnipolMoveApiClient(unittest.TestCase):
    """Test UnipolMove API client auth, header routing, and retries."""

    def test_gateway_header_routing(self) -> None:
        gw = API_MOD.GatewayConfig(
            us_client_id="us-id",
            us_client_secret="us-sec",
            ut_prv_client_id="ut-id",
            ut_prv_client_secret="ut-sec",
            mobility_client_id="mob-id",
            mobility_client_secret="mob-sec",
        )
        self.assertEqual(
            gw.credentials_for_path("/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/P1"),
            ("us-id", "us-sec"),
        )
        self.assertEqual(
            gw.credentials_for_path(
                "/api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v7/contratti/P1/movimenti"
            ),
            ("mob-id", "mob-sec"),
        )
        self.assertEqual(
            gw.credentials_for_path("/api/ut/prv/bff-umove-web/v1/priv/domains/test"),
            ("ut-id", "ut-sec"),
        )

    def test_login_and_contract_discovery_filters_drafts(self) -> None:
        session = _FakeSession(
            [
                _FakeResponse(200, SAMPLE_ENV),
                _FakeResponse(
                    200,
                    {"ok": True},
                    cookies={"MRHSession": "mrh-1", "LastMRH_Session": "last-1"},
                ),
                _FakeResponse(200, {"tipo": "PF", "statoAccount": "REGISTRATO"}),
                _FakeResponse(
                    200,
                    {
                        "contratti": [
                            {"idContratto": "P000111222", "stato": "attivo", "nomeOfferta": "Base"},
                            {"idContratto": "P000999999", "stato": "proposto", "nomeOfferta": "Draft"},
                            {"idContratto": "P000888888", "stato": "sospeso", "nomeOfferta": "Suspended"},
                        ]
                    },
                ),
            ]
        )
        client = API_MOD.UnipolMoveApiClient("user@example.com", "secret", session)

        async def _run():
            await client.async_login()
            return await client.async_get_contracts()

        contracts = asyncio.run(_run())
        self.assertEqual(len(contracts), 1)
        self.assertEqual(contracts[0]["idContratto"], "P000111222")
        # Verify user context sent x-unipol-tenant header
        _, _, ctx_kwargs = session.calls[2]
        self.assertEqual(ctx_kwargs["headers"]["x-unipol-tenant"], "tenant-abc")
        # Verify US gateway headers and isCompany=PF were attached to the widget call
        _, _, widget_kwargs = session.calls[3]
        self.assertEqual(widget_kwargs["headers"]["x-ibm-client-id"], "us-id")
        self.assertEqual(widget_kwargs["params"], {"isCompany": "PF"})
        self.assertEqual(widget_kwargs["cookies"]["MRHSession"], "mrh-1")

    def test_auto_relogin_on_401(self) -> None:
        session = _FakeSession(
            [
                _FakeResponse(200, SAMPLE_ENV),
                _FakeResponse(
                    200,
                    {},
                    cookies={"MRHSession": "old-mrh", "LastMRH_Session": "old-last"},
                ),
                _FakeResponse(401, {"message": "Unauthorized"}),
                _FakeResponse(
                    200,
                    {},
                    cookies={"MRHSession": "new-mrh", "LastMRH_Session": "new-last"},
                ),
                _FakeResponse(200, {"saldoDaAddebitare": {"importoTotale": "12.50"}}),
            ]
        )
        client = API_MOD.UnipolMoveApiClient("user@example.com", "secret", session)

        async def _run():
            return await client.async_get_contract_details("P000111222")

        details = asyncio.run(_run())
        self.assertEqual(details["saldoDaAddebitare"]["importoTotale"], "12.50")
        self.assertEqual(session.calls[-1][2]["cookies"]["MRHSession"], "new-mrh")

    def test_invalid_login_raises_auth_error(self) -> None:
        session = _FakeSession(
            [
                _FakeResponse(200, SAMPLE_ENV),
                _FakeResponse(403, {"errorCode": 403001}, cookies={}),
            ]
        )
        client = API_MOD.UnipolMoveApiClient("user@example.com", "wrong", session)
        with self.assertRaises(API_MOD.UnipolMoveAuthError):
            asyncio.run(client.async_login())

    def test_login_does_not_wait_for_the_gateway_config(self) -> None:
        login_started = asyncio.Event()

        class _SlowConfig(_FakeResponse):
            async def __aenter__(self) -> _FakeResponse:
                await asyncio.wait_for(login_started.wait(), 1)
                return self

        def _login(*_args: Any) -> _FakeResponse:
            login_started.set()
            return _FakeResponse(200, {}, cookies={"MRHSession": "m", "LastMRH_Session": "l"})

        session = _FakeSession([_SlowConfig(200, SAMPLE_ENV), _login])
        client = API_MOD.UnipolMoveApiClient("user@example.com", "secret", session)
        self.assertEqual(asyncio.run(client.async_login()).mrh_session, "m")
        self.assertEqual(client._gateway.us_client_id, "us-id")

    def test_business_fallbacks_and_readonly_endpoints(self) -> None:
        session = _FakeSession(
            [
                _FakeResponse(200, SAMPLE_ENV),
                _FakeResponse(
                    200,
                    {},
                    cookies={"MRHSession": "mrh-2", "LastMRH_Session": "last-2"},
                ),
                # v3 invoices returns 404 -> falls back to v2/fatture-business
                _FakeResponse(404, {"message": "Not found"}),
                _FakeResponse(200, {"listaFatture": [{"invoiceNumber": "BIZ-1", "invoiceAmount": "99,00"}]}),
                # v3 services returns 404 -> falls back to v4/web/.../servizi
                _FakeResponse(404, {"message": "Not found"}),
                _FakeResponse(200, [{"tipoServizio": "AREA_C", "stato": "ATTIVO"}]),
                # v1 support tickets returns 404 -> falls back to v2/segnalazioni
                _FakeResponse(404, {"message": "Not found"}),
                _FakeResponse(
                    200,
                    {
                        "segnalazioni": [
                            {
                                "numTicket": "TK-101",
                                "stato": "IN_LAVORAZIONE",
                                "motivazione": "Toll verification",
                                "dataSegnalazione": "2026-12-18",
                            }
                        ]
                    },
                ),
                # Saved payment cards
                _FakeResponse(
                    200,
                    {
                        "listaCarte": [
                            {
                                "tokenCarta": "tok-1",
                                "circuito": "Mastercard",
                                "panMascherato": "520000******4821",
                                "dataScadenza": "01/27",
                            }
                        ]
                    },
                ),
                # Device shipment tracking
                _FakeResponse(
                    200,
                    {
                        "stepTracciamento": [
                            {"descrizione": "Dispatched", "data": "2026-12-19", "completato": True}
                        ]
                    },
                ),
                # Excel movements export
                _FakeResponse(200, b"PK\x03\x04fake-xlsx-bytes"),
            ]
        )
        client = API_MOD.UnipolMoveApiClient("biz@example.com", "secret", session)

        async def _run():
            invs = await client.async_get_invoices("B0001")
            srvs = await client.async_get_activated_services("B0001")
            tickets = await client.async_get_support_tickets("B0001")
            cards = await client.async_get_payment_cards()
            steps = await client.async_get_device_tracking("B0001", "ENC-OBU-1")
            xlsx = await client.async_generate_movements_excel(
                "B0001", [{"inizioTratta": "Milano", "saldo": "5.00"}], "Acme Srl"
            )
            return invs, srvs, tickets, cards, steps, xlsx

        invs, srvs, tickets, cards, steps, xlsx = asyncio.run(_run())
        self.assertEqual(invs["listaFatture"][0]["invoiceNumber"], "BIZ-1")
        self.assertEqual(srvs[0]["tipoServizio"], "AREA_C")
        self.assertEqual(tickets[0]["numTicket"], "TK-101")
        self.assertEqual(cards[0]["circuito"], "Mastercard")
        self.assertEqual(steps[0]["descrizione"], "Dispatched")
        self.assertTrue(xlsx.startswith(b"PK\x03\x04"))
        # Verify Excel export posted intestatario + listaMovimenti
        self.assertEqual(session.calls[-1][2]["json"]["intestatario"], "Acme Srl")
        self.assertEqual(len(session.calls[-1][2]["json"]["listaMovimenti"]), 1)

    def test_movements_pagination_uses_page_numbers_and_totale_elementi(self) -> None:
        # Simulate a server clamping each page to 2 items out of totaleElementi=5
        session = _FakeSession(
            [
                _FakeResponse(200, SAMPLE_ENV),
                _FakeResponse(
                    200,
                    {},
                    cookies={"MRHSession": "mrh-p", "LastMRH_Session": "last-p"},
                ),
                _FakeResponse(
                    200,
                    {
                        "paginazione": {"totaleElementi": "5"},
                        "listaMovimenti": [{"dataUscita": "2026-12-01"}, {"dataUscita": "2026-11-01"}],
                    },
                ),
                _FakeResponse(
                    200,
                    {
                        "paginazione": {"totaleElementi": "5"},
                        "listaMovimenti": [{"dataUscita": "2026-08-01"}, {"dataUscita": "2026-06-01"}],
                    },
                ),
                _FakeResponse(
                    200,
                    {
                        "paginazione": {"totaleElementi": "5"},
                        "listaMovimenti": [{"dataUscita": "2026-03-01"}],
                    },
                ),
            ]
        )
        client = API_MOD.UnipolMoveApiClient("user@example.com", "secret", session)
        items, _ = asyncio.run(client.async_get_all_movements("P0001", batch_size=100))
        self.assertEqual(len(items), 5)
        offsets = [call[2]["params"]["offset"] for call in session.calls[2:]]
        self.assertEqual(offsets, ["1", "2", "3"])

    def test_optional_403_does_not_relogin_and_fnc_invoices_return_immediately(self) -> None:
        session = _FakeSession(
            [
                _FakeResponse(200, SAMPLE_ENV),
                _FakeResponse(
                    200,
                    {},
                    cookies={"MRHSession": "mrh-fast", "LastMRH_Session": "last-fast"},
                ),
                # Optional endpoint returns 403 Forbidden (permission denied, not session expiry)
                _FakeResponse(403, {"message": "Forbidden"}),
                # Invoices v3 returns top-level FNC structure -> must stop immediately without fallbacks
                _FakeResponse(
                    200,
                    {
                        "fattureFNCAnnoList": [
                            {
                                "anno": 2026,
                                "fattureFNCMese": {
                                    "invoices": [{"invoiceNumber": "FNC-1", "invoiceAmount": "12,00"}]
                                },
                            }
                        ]
                    },
                ),
            ]
        )
        client = API_MOD.UnipolMoveApiClient("user@example.com", "secret", session)

        async def _run():
            cards = await client.async_get_payment_cards()
            invs = await client.async_get_invoices("P0001")
            return cards, invs

        cards, invs = asyncio.run(_run())
        self.assertEqual(cards, [])
        self.assertIn("fattureFNCAnnoList", invs)
        # Only 1 login call (no redundant re-login on optional 403) and 1 invoice call
        login_calls = [c for c in session.calls if c[1].endswith("/login")]
        self.assertEqual(len(login_calls), 1)
        inv_calls = [c for c in session.calls if "fatture" in c[1]]
        self.assertEqual(len(inv_calls), 1)

    def test_parallel_movement_pagination_preserves_page_order(self) -> None:
        class _AsyncDelayedSession:
            def __init__(self) -> None:
                self.active = 0
                self.max_active = 0

            def get(self, url: str, **kwargs: Any) -> _FakeResponse:
                return _FakeResponse(200, SAMPLE_ENV)

            def post(self, url: str, **kwargs: Any) -> _FakeResponse:
                return _FakeResponse(
                    200, {}, cookies={"MRHSession": "mrh-c", "LastMRH_Session": "last-c"}
                )

            def request(self, method: str, url: str, **kwargs: Any) -> Any:
                page_num = int(kwargs["params"]["offset"])
                outer = self

                class _Ctx:
                    async def __aenter__(self) -> _FakeResponse:
                        outer.active += 1
                        outer.max_active = max(outer.max_active, outer.active)
                        await asyncio.sleep(0.02)
                        return _FakeResponse(
                            200,
                            {
                                "paginazione": {"totaleElementi": "8"},
                                "listaMovimenti": [
                                    {"id": f"p{page_num}-a"},
                                    {"id": f"p{page_num}-b"},
                                ],
                            },
                        )

                    async def __aexit__(self, *exc: Any) -> None:
                        outer.active -= 1

                return _Ctx()

        session = _AsyncDelayedSession()
        client = API_MOD.UnipolMoveApiClient("user@example.com", "secret", session)
        items, _ = asyncio.run(client.async_get_all_movements("P0001", batch_size=100))
        self.assertEqual(
            [m["id"] for m in items],
            ["p1-a", "p1-b", "p2-a", "p2-b", "p3-a", "p3-b", "p4-a", "p4-b"],
        )
        # Pages 2, 3, and 4 must have overlapped concurrently
        self.assertGreaterEqual(session.max_active, 2)


class TestUnipolMoveAggregation(unittest.TestCase):
    """Test pure parsing and contract snapshot aggregation."""

    def test_parse_euro_and_dates(self) -> None:
        self.assertEqual(COORD_MOD.parse_euro("1.234,56 €"), 1234.56)
        self.assertEqual(COORD_MOD.parse_euro("42,90"), 42.9)
        self.assertEqual(COORD_MOD.parse_euro(18.5), 18.5)
        self.assertIsNone(COORD_MOD.parse_euro("-"))
        self.assertEqual(COORD_MOD.parse_date_any("19/12/2026"), date(2026, 12, 19))
        self.assertEqual(COORD_MOD.parse_date_any("2026-12-19T08:12:00Z"), date(2026, 12, 19))

    def test_normalize_plan_name_strips_cms_cta(self) -> None:
        self.assertEqual(
            COORD_MOD.normalize_plan_name("Scopri l'offerta BASE", None, None),
            "UnipolMove Base",
        )
        self.assertEqual(
            COORD_MOD.normalize_plan_name("Scopri l'offerta PAY PER USE", None, None),
            "UnipolMove Pay per Use",
        )
        self.assertEqual(
            COORD_MOD.normalize_plan_name("UnipolMove Europeo", None, None),
            "UnipolMove Europeo",
        )

    def test_fnc_nested_invoices_normalization(self) -> None:
        raw_fnc = {
            "listaFatture": [
                {
                    "anno": "2026",
                    "fattureFNCAnnoList": [
                        {
                            "mese": "Dicembre",
                            "totalAmount": 73.1,
                            "fattureFNCMese": {
                                "invoices": [
                                    {
                                        "invoiceNumber": "FT-2026-12",
                                        "invoiceDate": "05/12/2026",
                                        "invoiceAmount": "73,10",
                                        "paymentStatus": "ADDEBITATO",
                                        "merchantName": "UnipolMove",
                                        "paese": "Italia",
                                        "idDocumento": "{DOC-12}",
                                    }
                                ],
                                "recapDoc": {
                                    "invoiceList": [
                                        {
                                            "invoiceNumber": "FT-2026-11",
                                            "invoiceDate": "05/11/2026",
                                            "invoiceAmount": 44.5,
                                            "paymentStatus": "ERRORE_PAGAMENTO",
                                            "merchantName": "UnipolMove",
                                            "paese": "Italia",
                                        }
                                    ],
                                    "paymentCollectDocList": [],
                                },
                            },
                        }
                    ],
                }
            ]
        }
        invs = COORD_MOD.normalize_invoices(raw_fnc)
        self.assertEqual(len(invs), 2)
        self.assertEqual(invs[0]["invoice_number"], "FT-2026-12")
        self.assertEqual(invs[0]["status"], "paid")
        self.assertEqual(invs[0]["amount"], 73.1)
        self.assertEqual(invs[1]["invoice_number"], "FT-2026-11")
        self.assertEqual(invs[1]["status"], "payment_error")

    def test_build_contract_data_full_snapshot(self) -> None:
        details = {
            "saldoDaAddebitare": {
                "saldoAbbonamento": "2,50",
                "altreSpese": "0,00",
                "dataAddebito": "2027-01-05",
                "importoTotale": "33,60",
            },
            "creditoAmministrativo": "5,00",
            "usoPromiscuoAttivo": False,
        }
        profile = {
            "statoContratto": "ATTIVO",
            "offertaSelezionata": {
                "tipoPacchetto": "canoneEuropeo",
                "prezzoPacchetto": "2,50",
                "serviziAggiuntivi": [{"id": "s1", "titolo": "European Toll"}],
            },
            "configurazioneOfferta": {"titolo": "UnipolMove Europeo"},
            "datiCliente": {
                "nome": "Mario",
                "cognome": "Rossi",
                "cartaDiCredito": {"tokenCarta": "tok-1", "dataScadenza": "01/27"},
            },
            "dispositivi": [
                {
                    "nome": "Family Car",
                    "codiceDispositivo": "OBU-100",
                    "pan": "1234567890124821",
                    "targa1": "AB123CD",
                    "tipoVeicolo1": "AUTO",
                    "stato": "ATTIVO",
                    "serviziAggiuntivi": [{"id": "s1"}],
                }
            ],
        }
        agg = {
            "importoScontatoTransiti": "20.60",
            "importoScontatoParcheggi": "10.50",
            "importoScontatoAreaC": "0",
            "importoScontatoPrenotazioneParcheggi": "0",
            "importoScontatoTraghetti": "0",
        }
        raw_movements = [
            {
                "dataIngresso": "2026-12-19",
                "dataUscita": "2026-12-19",
                "oraIngresso": "08:10",
                "oraUscita": "09:20",
                "inizioTratta": "Milano Est",
                "fineTratta": "Verona Sud",
                "tipologia": "PA",
                "saldo": "11,60",
                "totaleNonScontato": "11,60",
                "statoSaldo": "DA ADDEBITARE",
                "targa": "AB123CD",
                "dispositivo": "OBU-100",
                "codicePaese": "ITA",
            },
            {
                "dataUscita": "2026-12-17",
                "nomeStruttura": "Linate P2",
                "tipologia": "PARCHEGGI",
                "saldo": "10,50",
                "totaleNonScontato": "12,00",
                "statoSaldo": "DA ADDEBITARE",
                "targa": "AB123CD",
                "dispositivo": "OBU-100",
                "codicePaese": "ITA",
            },
        ]
        raw_anomalies = [
            {
                "dataUscita": "2026-12-18",
                "fineTratta": "Padova Est",
                "tipologia": "PA",
                "saldo": "0,00",
                "statoAnomalia": "DA VERIFICARE",
                "targa": "AB123CD",
                "dispositivo": "OBU-100",
            }
        ]
        snapshot = COORD_MOD.build_contract_data(
            "P000111222",
            details,
            profile,
            agg,
            raw_movements,
            raw_anomalies,
            [],
            [{"tipoServizio": "AREA_C", "stato": "ATTIVO", "targa": "AB123CD"}],
            [],
            [{"tokenCarta": "tok-1"}],
            raw_tickets=[
                {
                    "numTicket": "TK-2026-01",
                    "stato": "IN_LAVORAZIONE",
                    "motivazione": "Missing entry booth",
                    "dataSegnalazione": "2026-12-20",
                    "codiceDispositivo": "OBU-100",
                    "targa": "AB123CD",
                },
                {
                    "numTicket": "TK-2026-00",
                    "stato": "CHIUSO_ESITO_POSITIVO",
                    "motivazione": "Device activation",
                    "dataSegnalazione": "2026-10-02",
                },
            ],
            payment_cards=[
                {
                    "tokenCarta": "tok-1",
                    "circuito": "Mastercard",
                    "panMascherato": "520000******4821",
                    "dataScadenza": "01/27",
                }
            ],
            device_tracking={
                "OBU-100": [
                    {"descrizione": "In transit", "data": "2026-12-19", "completato": True}
                ]
            },
            today=date(2026, 12, 21),
        )

        self.assertEqual(snapshot.contract_status, "active")
        self.assertTrue(snapshot.european_enabled)
        self.assertEqual(snapshot.payment_method, "credit_card")
        self.assertEqual(snapshot.card_brand, "Mastercard")
        self.assertEqual(snapshot.card_pan_masked, "**** 4821")
        self.assertTrue(snapshot.card_expiring)
        self.assertEqual(snapshot.unbilled_total, 33.6)
        self.assertEqual(snapshot.unbilled_tolls, 20.6)
        self.assertEqual(snapshot.unbilled_mobility, 10.5)
        self.assertEqual(snapshot.subscription_fee, 2.5)
        self.assertEqual(snapshot.next_debit_date, date(2027, 1, 5))
        self.assertEqual(snapshot.current_month_spend, 22.1)
        self.assertEqual(snapshot.current_month_transits, 2)
        self.assertEqual(snapshot.current_month_discounts, 1.5)
        self.assertEqual(len(snapshot.anomalies), 1)
        self.assertEqual(snapshot.open_tickets_count, 1)
        self.assertEqual(len(snapshot.support_tickets), 2)
        self.assertEqual(snapshot.support_tickets[0]["status"], "in_progress")
        self.assertEqual(snapshot.devices[0]["pan_masked"], "**** 4821")
        self.assertEqual(snapshot.devices[0]["shipment_status"], "In transit")
        self.assertEqual(snapshot.devices[0]["yearly_spend"], 22.1)
        self.assertEqual(snapshot.devices[0]["extra_services"], ["European Toll"])
        self.assertIn("AB123CD", snapshot.monthly_history_by_vehicle)
        dec_veh = snapshot.monthly_history_by_vehicle["AB123CD"][-1]
        self.assertEqual((dec_veh["year"], dec_veh["month_num"]), (2026, 12))
        self.assertEqual(dec_veh["total"], 22.1)
        self.assertEqual(dec_veh["transits"], 2)

    def test_multi_vehicle_monthly_history_and_code_to_plate_mapping(self) -> None:
        profile = {
            "dispositivi": [
                {
                    "nome": "Family SUV",
                    "codiceDispositivo": "OBU-100",
                    "targa1": "AB123CD",
                    "tipoVeicolo1": "AUTO",
                    "stato": "ATTIVO",
                },
                {
                    "nome": "Weekend Bike",
                    "codiceDispositivo": "OBU-200",
                    "targa1": "EF456GH",
                    "tipoVeicolo1": "MOTO",
                    "stato": "ATTIVO",
                },
            ]
        }
        raw_movements = [
            {
                "dataUscita": "2026-12-19",
                "inizioTratta": "Milano Est",
                "fineTratta": "Verona Sud",
                "tipologia": "PA",
                "saldo": "15,00",
                "targa": "ab123cd",
                "dispositivo": "OBU-100",
            },
            {
                "dataUscita": "2026-11-10",
                "nomeStruttura": "Linate P2",
                "tipologia": "PARCHEGGI",
                "saldo": "10,00",
                "targa": "AB123CD",
            },
            {
                "dataUscita": "2026-12-12",
                "inizioTratta": "Bologna",
                "fineTratta": "Firenze",
                "tipologia": "PA",
                "saldo": "8,40",
                # Plate intentionally omitted to verify code_to_plate fallback
                "dispositivo": "OBU-200",
            },
        ]
        snapshot = COORD_MOD.build_contract_data(
            "P000222333",
            {},
            profile,
            {},
            raw_movements,
            [],
            [],
            [],
            [],
            [],
            today=date(2026, 12, 21),
        )
        self.assertEqual(list(snapshot.monthly_history_by_vehicle.keys()), ["AB123CD", "EF456GH"])
        self.assertEqual(len(snapshot.monthly_history_by_vehicle["AB123CD"]), 12)
        self.assertEqual(len(snapshot.monthly_history_by_vehicle["EF456GH"]), 12)

        ab_nov = snapshot.monthly_history_by_vehicle["AB123CD"][-2]
        ab_dec = snapshot.monthly_history_by_vehicle["AB123CD"][-1]
        ef_dec = snapshot.monthly_history_by_vehicle["EF456GH"][-1]

        self.assertEqual((ab_nov["year"], ab_nov["month_num"]), (2026, 11))
        self.assertEqual(ab_nov["parking"], 10.0)
        self.assertEqual(ab_dec["toll"], 15.0)
        self.assertEqual(ab_dec["transits"], 1)
        self.assertEqual(ef_dec["toll"], 8.4)
        self.assertEqual(ef_dec["transits"], 1)

        dev_by_plate = {d["license_plate"]: d for d in snapshot.devices}
        self.assertEqual(dev_by_plate["AB123CD"]["yearly_spend"], 25.0)
        self.assertEqual(dev_by_plate["AB123CD"]["yearly_transits"], 2)
        self.assertEqual(dev_by_plate["EF456GH"]["yearly_spend"], 8.4)
        self.assertEqual(dev_by_plate["EF456GH"]["yearly_transits"], 1)

    def test_sensor_attributes_under_recorder_limit_and_unrecorded_set(self) -> None:
        # _unrecorded_attributes must be declared as a class attribute on SensorEntity subclass
        self.assertIn("_unrecorded_attributes", SENSOR_MOD.UnipolMoveSensorEntity.__dict__)
        unrecorded = SENSOR_MOD.UnipolMoveSensorEntity._unrecorded_attributes
        for key in (
            "recent_movements",
            "anomalies",
            "invoices_history",
            "unpaid_invoices",
            "monthly_history",
            "monthly_history_by_vehicle",
            "devices",
            "active_services",
            "support_tickets",
        ):
            self.assertIn(key, unrecorded)

        # Stress test: 120 verbose movements + 30 anomalies + 40 invoices
        raw_movements = [
            {
                "dataIngresso": f"2026-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}",
                "dataUscita": f"2026-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}",
                "oraIngresso": "08:15",
                "oraUscita": "09:45",
                "inizioTratta": f"Barriera Autostradale Milano Est Ingresso {i:03d}",
                "fineTratta": f"Barriera Autostradale Venezia Mestre Uscita {i:03d}",
                "tipologia": "PA",
                "descrizioneMovimento": "Pedaggio autostradale tratta lunga con sconto pendolari",
                "saldo": "14,20",
                "totaleNonScontato": "16,00",
                "sconti": ["Sconto pendolari 10%"],
                "statoSaldo": "FATTURATO",
                "targa": "AB123CD" if i % 2 == 0 else "EF456GH",
                "dispositivo": "OBU-100" if i % 2 == 0 else "OBU-200",
                "codicePaese": "ITA",
                "numeroFattura": f"FT2026-{i:04d}",
            }
            for i in range(120)
        ]
        raw_invoices = [
            {
                "invoiceNumber": f"FT2026-{i:04d}",
                "idDocumento": f"DOC-2026-{i:04d}",
                "invoiceDate": f"2026-{(i % 12) + 1:02d}-05",
                "invoiceAmount": "123,45",
                "paymentStatus": "KO" if i < 20 else "OK",
                "merchantName": "UnipolMove S.p.A.",
                "paese": "Italia",
            }
            for i in range(40)
        ]
        snapshot = COORD_MOD.build_contract_data(
            "P000156684",
            {},
            {
                "dispositivi": [
                    {"codiceDispositivo": "OBU-100", "targa1": "AB123CD", "stato": "ATTIVO"},
                    {"codiceDispositivo": "OBU-200", "targa1": "EF456GH", "stato": "ATTIVO"},
                ]
            },
            {},
            raw_movements,
            raw_movements[:30],
            raw_invoices,
            [],
            [],
            [],
            today=date(2026, 12, 21),
        )

        for desc in SENSOR_MOD.SENSOR_DESCRIPTIONS:
            if not desc.attrs_fn:
                continue
            attrs = desc.attrs_fn(snapshot)
            full_bytes = len(json.dumps(attrs, ensure_ascii=False).encode("utf-8"))
            self.assertLess(
                full_bytes,
                16384,
                f"Full attributes for {desc.key} reached {full_bytes} bytes (>= 16384)",
            )
            recorded = {k: v for k, v in attrs.items() if k not in unrecorded}
            rec_bytes = len(json.dumps(recorded, ensure_ascii=False).encode("utf-8"))
            self.assertLess(
                rec_bytes,
                2048,
                f"Recorded attributes for {desc.key} reached {rec_bytes} bytes",
            )

        last_attrs = SENSOR_MOD._last_movement_attrs(snapshot)
        self.assertGreater(len(last_attrs["recent_movements"]), 20)
        sample = last_attrs["recent_movements"][0]
        for req_key in ("date", "time", "route", "category", "amount", "status", "license_plate", "device_code"):
            self.assertIn(req_key, sample)
        self.assertNotIn("entry_station", sample)


class _PortalSession:
    """Fake portal routing by path, with sessions that can expire and endpoints that can fail."""

    def __init__(self) -> None:
        self.valid: set[str] = set()
        self.logins = 0
        self.password_ok = True
        self.login_error: tuple[int, Any] = (403, {"errorCode": 403001, "errorMessage": "Authentication_Failed"})
        self.errors: dict[str, int] = {}
        self.failures_left: int | None = None  # None: `errors` never stop
        self.once: _FakeResponse | None = None  # answer to the next request only
        self.started: list[str] = []
        self.started_before_first_answer = 0
        self.cookie_jar = None

    def get(self, url: str, **_kwargs: Any) -> _FakeResponse:
        return _FakeResponse(200, SAMPLE_ENV)

    def post(self, url: str, **_kwargs: Any) -> _FakeResponse:
        self.logins += 1
        if not self.password_ok:
            return _FakeResponse(*self.login_error)
        sid = f"s{self.logins}"
        self.valid.add(sid)
        return _FakeResponse(200, {}, cookies={"MRHSession": sid, "LastMRH_Session": "x"})

    def request(self, _method: str, url: str, **kwargs: Any) -> Any:
        outer = self

        class _Ctx:
            async def __aenter__(self) -> _FakeResponse:
                outer.started.append(url)
                await asyncio.sleep(0.01)  # let the parallel requests overlap
                if not outer.started_before_first_answer:
                    outer.started_before_first_answer = len(outer.started)
                return outer._answer(url, kwargs["cookies"]["MRHSession"])

            async def __aexit__(self, *_exc: Any) -> None:
                return None

        return _Ctx()

    def _answer(self, url: str, sid: str) -> _FakeResponse:
        if sid not in self.valid:
            return _FakeResponse(200, "<html>login</html>", url="https://www.unipolmove.it/app/login")
        if self.once is not None:
            answer, self.once = self.once, None
            return answer
        for fragment, status in self.errors.items():
            if fragment in url and self.failures_left != 0:
                if self.failures_left is not None:
                    self.failures_left -= 1
                return _FakeResponse(status, {})
        if url.endswith("/profilo"):
            return _FakeResponse(200, {"datiCliente": {"pagamentoIban": {"a": 1}}})
        if url.endswith("/movimenti"):
            return _FakeResponse(200, {"listaMovimenti": [{"saldo": 1.5, "tipologia": "PEDAGGIO"}]})
        if url.endswith("/costiAggregati"):
            return _FakeResponse(200, {"importoScontatoTransiti": 12.5})
        if url.endswith("/v3/contratti/P1/fatture"):
            return _FakeResponse(
                200, {"listaFatture": [{"numeroFattura": "F1", "importo": 20.0, "stato": "INSOLUTO"}]}
            )
        if url.endswith("/contratti/P1"):
            return _FakeResponse(
                200, {"saldoDaAddebitare": {"saldoAbbonamento": 2.0, "dataAddebito": "2026-01-15"}}
            )
        return _FakeResponse(200, {})


class TestSessionExpiryAndPartialData(unittest.TestCase):
    """An expired session costs one login, and failed endpoints never read as "all clear"."""

    def setUp(self) -> None:
        self.portal = _PortalSession()
        coord = object.__new__(COORD_MOD.UnipolMoveDataUpdateCoordinator)
        coord.contract_id = "P1"
        coord.movement_interval = "ULTIMO_ANNO"
        coord.invoice_limit = 24
        coord._unavailable_sections = set()
        coord._poll_interval = coord.update_interval = timedelta(hours=3)
        coord._retry_interval = None
        coord.data = None
        coord.api = API_MOD.UnipolMoveApiClient("user@example.com", "secret", self.portal)
        coord._store = COORD_MOD.snapshot_store(None, "entry1")
        coord._store.files.clear()
        self.coord = coord

    def _update(self) -> Any:
        self.coord.data = asyncio.run(self.coord._async_update_data())
        return self.coord.data

    def _entity(self, key: str, *, binary: bool = False) -> Any:
        mod, cls, descs = (
            (BINARY_MOD, "UnipolMoveBinarySensorEntity", "BINARY_SENSOR_DESCRIPTIONS")
            if binary
            else (SENSOR_MOD, "UnipolMoveSensorEntity", "SENSOR_DESCRIPTIONS")
        )
        desc = next(d for d in getattr(mod, descs) if d.key == key)
        return getattr(mod, cls)(self.coord, desc)

    def test_expired_session_signs_in_once_per_update(self) -> None:
        self._update()
        self.assertEqual(self.portal.logins, 1)
        self.portal.valid.clear()
        self.assertEqual(self._update().unavailable_sections, [])
        self.assertEqual(self.portal.logins, 2)

    def test_parallel_requests_share_one_new_login(self) -> None:
        api = self.coord.api

        async def _run() -> None:
            await api.async_get_contract_details("P1")
            self.portal.valid.clear()
            await asyncio.gather(*(api.async_get_contract_details("P1") for _ in range(6)))

        asyncio.run(_run())
        self.assertEqual(self.portal.logins, 2)

    def test_changed_password_is_tried_once_per_update(self) -> None:
        self._update()
        self.portal.valid.clear()
        self.portal.password_ok = False
        with self.assertRaises(COORD_MOD.ConfigEntryAuthFailed):
            self._update()
        self.assertEqual(self.portal.logins, 2)

    def test_failed_endpoints_make_only_their_entities_unavailable(self) -> None:
        self.portal.errors = {"costiAggregati": 500, "fatture": 500, "movimentiAnomali": 500}
        data = self._update()
        self.assertEqual(data.unavailable_sections, ["anomalies", "costs", "invoices"])
        for key in ("unbilled_total", "unbilled_tolls", "anomaly_movements_count", "unpaid_balance", "invoice_count"):
            self.assertFalse(self._entity(key).available, key)
        for key in ("anomaly_movements", "unpaid_invoices"):
            self.assertFalse(self._entity(key, binary=True).available, key)
        for key in ("subscription_fee", "yearly_spend", "contract_status"):
            self.assertTrue(self._entity(key).available, key)

        self.portal.errors = {}
        self.assertEqual(self._update().unavailable_sections, [])
        self.assertTrue(self._entity("unbilled_total").available)
        self.assertEqual(self._entity("unbilled_total").native_value, 14.5)

    def test_known_problem_stays_on_when_the_rest_is_missing(self) -> None:
        self.portal.errors = {"fatture": 500}
        data = self._update()
        data.card_unpaid = True
        entity = self._entity("unpaid_invoices", binary=True)
        self.assertTrue(entity.available)
        self.assertTrue(entity.is_on)

    def test_403_on_endpoints_of_other_account_types_is_not_a_failure(self) -> None:
        self.portal.errors = {"fatture-business": 403, "segnalazioni": 403, "/v3/contratti/P1/fatture": 403}
        self.assertEqual(self._update().unavailable_sections, [])
        self.portal.errors = {"fatture": 403}
        self.assertEqual(self._update().unavailable_sections, ["invoices"])

    def test_only_a_refused_password_asks_to_sign_in_again(self) -> None:
        self.portal.password_ok = False
        for answer, error, code in (
            ((403, {"errorCode": 403001, "errorMessage": "Authentication_Failed"}), "AuthError", 403001),
            ((403, {"errorCode": "403002", "errorMessage": "Password is expired"}), "AuthError", 403002),
            ((401, {}), "AuthError", None),
            ((403, {"httpCode": "403", "httpMessage": "Forbidden"}), "ApiError", 403),
            ((403, "<html>blocked</html>"), "ApiError", None),
            ((503, {}), "ApiError", None),
            ((200, "<html>Sito in manutenzione</html>"), "ApiError", None),
        ):
            self.portal.login_error = answer
            with self.subTest(answer=answer):
                with self.assertRaises(API_MOD.UnipolMoveApiError) as ctx:
                    asyncio.run(self.coord.api.async_login())
                self.assertEqual(type(ctx.exception).__name__, f"UnipolMove{error}")
                self.assertEqual(ctx.exception.code, code)
                expected = COORD_MOD.ConfigEntryAuthFailed if error == "AuthError" else COORD_MOD.UpdateFailed
                with self.assertRaises(expected):
                    self._update()

    def test_refusal_after_a_good_login_is_not_a_wrong_password(self) -> None:
        for status in (401, 403):
            with self.subTest(status=status):
                self.portal.errors = {"/profilo": status}
                with self.assertRaises(COORD_MOD.UpdateFailed):
                    self._update()
                self.portal.errors = {"/movimenti": status}
                self.assertIn("movements", self._update().unavailable_sections)

    def test_403_renews_the_session_only_when_it_expired(self) -> None:
        self._update()
        api = self.coord.api
        for body, logins in (
            ({"errorCode": 403003}, 1),
            ({"httpCode": "403", "httpMessage": "Forbidden"}, 1),
            ({}, 1),
            ({"errorCode": 403999}, 0),
        ):
            with self.subTest(body=body):
                api._last_login_monotonic = -1000.0
                self.portal.once = _FakeResponse(403, body)
                before = self.portal.logins
                try:
                    asyncio.run(api.async_get_contract_details("P1"))
                    self.assertEqual(logins, 1)
                except API_MOD.UnipolMoveApiError as err:
                    self.assertEqual((logins, err.code), (0, 403999))
                self.assertEqual(self.portal.logins - before, logins)

    def test_only_a_session_left_from_the_last_poll_is_checked_first(self) -> None:
        self._update()
        self.assertGreater(self.portal.started_before_first_answer, 4)
        self.portal.started.clear()
        self.portal.started_before_first_answer = 0
        self._update()
        self.assertEqual(self.portal.started_before_first_answer, 1)
        self.assertTrue(self.portal.started[0].endswith("/contratti/P1"))

    def test_saved_snapshot_is_restored_unchanged(self) -> None:
        self.assertFalse(asyncio.run(self.coord.async_restore_snapshot()))
        saved = self._update()
        self.assertEqual(saved.next_debit_date, date(2026, 1, 15))
        self.coord.data = None
        self.assertTrue(asyncio.run(self.coord.async_restore_snapshot()))
        self.assertEqual(self.coord.data, saved)
        self.assertTrue(self._entity("unbilled_total").available)

    def test_unusable_snapshot_is_ignored(self) -> None:
        self._update()
        self.coord.data = None
        files = self.coord._store.files
        good = json.loads(files[self.coord._store.key])["snapshot"]
        for bad in ({"snapshot": {**good, "unknown_field": 1}}, {"snapshot": {"next_debit_date": None}}, {"other": 1}):
            files[self.coord._store.key] = json.dumps(bad)
            self.assertFalse(asyncio.run(self.coord.async_restore_snapshot()))
            self.assertIsNone(self.coord.data)

    def test_movements_outage_leaves_the_rest_working(self) -> None:
        self.portal.errors = {"/movimenti": 502}
        with mock.patch.object(API_MOD, "_GATEWAY_RETRY_DELAYS", ()):
            data = self._update()
            self.assertEqual(data.unavailable_sections, ["anomalies", "movements"])
            for key in ("current_month_spend", "yearly_spend", "average_monthly_spend", "monthly_transits",
                        "yearly_transits", "last_movement_amount", "last_movement_route", "last_movement_date"):
                self.assertFalse(self._entity(key).available, key)
            for key in ("subscription_fee", "unbilled_total", "invoice_count", "contract_status"):
                self.assertTrue(self._entity(key).available, key)

            self.portal.errors = {}
            self.assertEqual(len(self._update().raw_movements), 1)
            self.assertTrue(self._entity("yearly_spend").available)

            self.portal.errors = {"/movimenti": 502}
            self.assertEqual(len(self._update().raw_movements), 1)  # not lost from the snapshot
            self.assertFalse(self._entity("yearly_spend").available)

    def test_incomplete_update_is_repeated_slowing_down_to_the_poll_interval(self) -> None:
        poll = self.coord.update_interval
        self.portal.errors = {"fatture": 500}
        minutes = []
        for _ in range(11):
            self._update()
            minutes.append(self.coord.update_interval.total_seconds() / 60)
        self.assertEqual(minutes, [0.5, 1, 2, 4, 8, 16, 32, 64, 128, 180, 180])
        self.portal.errors = {}
        self._update()
        self.assertEqual(self.coord.update_interval, poll)
        self.portal.errors = {"fatture": 500}
        self._update()
        self.assertEqual(self.coord.update_interval, timedelta(seconds=30))

    def test_brief_gateway_error_is_retried_within_the_update(self) -> None:
        self.portal.errors = {"/profilo": 502, "costiAggregati": 503}
        self.portal.failures_left = 2
        with mock.patch.object(API_MOD, "_GATEWAY_RETRY_DELAYS", (0, 0)):
            self.assertEqual(self._update().unavailable_sections, [])
        self.assertEqual(self.portal.logins, 1)

    def test_only_gateway_errors_on_reads_are_retried(self) -> None:
        api = self.coord.api
        for method, status, attempts in (("GET", 502, 3), ("GET", 500, 1), ("POST", 502, 1)):
            self.portal.errors = {"/profilo": status}
            self.portal.started.clear()
            with (
                self.subTest(method=method, status=status),
                mock.patch.object(API_MOD, "_GATEWAY_RETRY_DELAYS", (0, 0)),
            ):
                with self.assertRaisesRegex(API_MOD.UnipolMoveApiError, f"{status} calling /x/profilo"):
                    asyncio.run(api._async_request(method, "/x/profilo"))
                self.assertEqual(len(self.portal.started), attempts)

    def test_failed_update_is_tried_again_soon_until_it_succeeds(self) -> None:
        poll = self.coord.update_interval
        self.portal.errors = {"/profilo": 502}
        seconds = []
        with mock.patch.object(API_MOD, "_GATEWAY_RETRY_DELAYS", ()):
            for _ in range(7):
                with self.assertRaises(COORD_MOD.UpdateFailed):
                    self._update()
                seconds.append(self.coord.update_interval.total_seconds())
        self.assertEqual(seconds, [30, 60, 120, 240, 480, 600, 600])
        self.portal.errors = {}
        self._update()
        self.assertEqual(self.coord.update_interval, poll)


if __name__ == "__main__":
    unittest.main()
