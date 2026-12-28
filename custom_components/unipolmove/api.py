"""Async REST API client for the UnipolMove Customer Portal (unipolmove.it)."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import time
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from http.cookies import SimpleCookie
from typing import Any
from urllib.parse import quote

import aiohttp

from .const import BASE_URL, ENVIRONMENT_CONFIG_PATH, LOGIN_PATH

try:
    from yarl import URL as _YarlURL
except ImportError:  # pragma: no cover - stdlib-only unit test environment
    _YarlURL = None  # type: ignore[assignment,misc]

_LOGGER = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = aiohttp.ClientTimeout(total=30)
_OPTIONAL_TIMEOUT = aiohttp.ClientTimeout(total=15)
_MOVEMENTS_CONCURRENCY = 4
# Statuses the portal gateway returns while a service behind it is briefly unreachable, and
# the seconds to wait before each new attempt
_GATEWAY_ERROR_STATUSES = (502, 503, 504)
_GATEWAY_RETRY_DELAYS = (1, 3)
# Error codes the portal web app tells apart; it returns all of them with HTTP 403
_ERROR_CODE_WRONG_CREDENTIALS = 403001
ERROR_CODE_PASSWORD_EXPIRED = 403002
_ERROR_CODE_SESSION_EXPIRED = 403003
_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# API route templates matching the production UnipolMove web portal
_USER_CONTEXT_PATH = "/api/us/prv/tpd/telepedaggio-us/vendita/v1/contesto-utente"
_CATALOG_WIDGET_PATH = "/api/us/prv/tpd/telepedaggio-us/vendita/v3/catalogo/widget"
_CONTRACT_DETAILS_PATH = "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}"
_CONTRACT_PROFILE_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/profilo"
)
_AGGREGATE_COSTS_PATH = (
    "/api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v1/contratti/{contract_id}/costiAggregati"
)
_MOVEMENTS_V7_PATH = (
    "/api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v7/contratti/{contract_id}/movimenti"
)
_MOVEMENTS_V6_PATH = (
    "/api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v6/contratti/{contract_id}/movimenti"
)
_ANOMALY_MOVEMENTS_PATH = (
    "/api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v7/contratti/{contract_id}/movimentiAnomali"
)
_ANOMALY_MOVEMENTS_V6_PATH = (
    "/api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v6/contratti/{contract_id}/movimentiAnomali"
)
_ACTIVE_SERVICES_PATH = (
    "/api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v3/web/contratti/{contract_id}/servizi"
)
_ACTIVE_SERVICES_V4_PATH = (
    "/api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v4/web/contratti/{contract_id}/servizi"
)
_ACTIVE_SERVICES_BUSINESS_PATH = (
    "/api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v3/web/contratti/{contract_id}/servizi/business"
)
_INVOICES_V3_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v3/contratti/{contract_id}/fatture"
)
_INVOICES_BUSINESS_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v2/contratti/{contract_id}/fatture-business"
)
_INVOICES_V2_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v2/contratti/{contract_id}/fatture"
)
_INVOICE_PDF_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/fatture/id/{doc_id}"
)
_MOVEMENTS_PDF_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/movimenti/stampa"
)
_MOVEMENTS_EXCEL_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/movimenti/esporta"
)
_CARD_UNPAID_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/cartaDiCredito/carteConInsoluti"
)
_CARD_EXPIRED_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/cartaDiCredito/carteScaduteOInScadenza"
)
_CARD_LIST_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/cartaDiCredito/listaCarte"
)
_SUPPORT_TICKETS_V1_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/segnalazioni"
)
_SUPPORT_TICKETS_V2_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v2/contratti/{contract_id}/segnalazioni"
)
_DEVICE_TRACKING_PATH = (
    "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1/contratti/{contract_id}/dispositivi/{encrypted_code}/tracking"
)


class UnipolMoveApiError(Exception):
    """Base exception for UnipolMove API errors."""

    def __init__(
        self, message: str, status: int | None = None, code: int | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


class UnipolMoveAuthError(UnipolMoveApiError):
    """The portal refused the credentials. Other refusals are plain UnipolMoveApiError."""


class UnipolMoveConnectionError(UnipolMoveApiError):
    """Network or transport failure."""


class UnipolMoveNotFoundError(UnipolMoveApiError):
    """Resource not found (HTTP 404)."""


@dataclass
class GatewayConfig:
    """IBM API Connect client headers fetched from UnipolMove environment.json."""

    us_client_id: str
    us_client_secret: str
    ut_prv_client_id: str
    ut_prv_client_secret: str
    mobility_client_id: str
    mobility_client_secret: str
    channel: str = "WEB"
    tenant: str = ""

    def credentials_for_path(self, path: str) -> tuple[str, str]:
        """Select the IBM API Connect client ID and secret matching the portal interceptor."""
        if "/us/" in path:
            return self.us_client_id, self.us_client_secret
        if "/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/" in path:
            return self.mobility_client_id, self.mobility_client_secret
        if "/ut/prv/" in path:
            return self.ut_prv_client_id, self.ut_prv_client_secret
        if "vendita/" in path:
            return self.us_client_id, self.us_client_secret
        return "", ""


@dataclass
class SessionCookies:
    """In-memory F5 APM session cookies issued by POST /login."""

    mrh_session: str
    last_mrh_session: str


def _extract_cookies_from_response(resp: aiohttp.ClientResponse) -> dict[str, str]:
    """Extract session cookies from aiohttp response cookies and raw Set-Cookie headers."""
    found: dict[str, str] = {}
    if getattr(resp, "cookies", None):
        for name, morsel in resp.cookies.items():
            val = getattr(morsel, "value", None)
            if val:
                found[name] = str(val)

    headers = getattr(resp, "headers", None)
    if headers is not None:
        getall = getattr(headers, "getall", None)
        raw_headers = getall("Set-Cookie", []) if callable(getall) else []
        for raw in raw_headers:
            jar = SimpleCookie()
            try:
                jar.load(raw)
            except Exception:  # noqa: BLE001
                continue
            for name, morsel in jar.items():
                if morsel.value:
                    found[name] = morsel.value
    return found


def _parse_json(raw_text: str) -> Any:
    """Return the decoded JSON body, or the text itself when it is not JSON."""
    if not raw_text:
        return None
    try:
        return json.loads(raw_text)
    except ValueError:
        return raw_text


def _extract_error_code(payload: Any) -> int | None:
    """Return the portal's own error code from an API error body."""
    if isinstance(payload, dict):
        for key in ("codice", "errorCode", "code", "httpCode"):
            try:
                return int(payload[key])
            except (KeyError, TypeError, ValueError):
                continue
    return None


def _extract_error_message(payload: Any, status: int) -> str:
    """Extract a readable error message from an API error body."""
    if isinstance(payload, dict):
        for key in ("message", "messaggio", "errorMessage", "httpMessage", "descrizione", "detail", "error"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
            if isinstance(val, dict):
                nested = val.get("message") or val.get("descrizione")
                if isinstance(nested, str) and nested.strip():
                    return nested.strip()
    return f"Request failed with status {status}"


def _looks_like_login_redirect(resp: aiohttp.ClientResponse, raw_text: str) -> bool:
    """Detect F5 APM / portal session expiry redirects returning HTML instead of JSON."""
    url_str = str(getattr(resp, "url", "") or "").lower()
    if any(token in url_str for token in ("/my.policy", "/app/login", "/login")):
        return True
    ctype = (resp.headers.get("Content-Type") or "").lower() if getattr(resp, "headers", None) else ""
    return "text/html" in ctype and ("login" in raw_text.lower() or "f5" in raw_text.lower())


class UnipolMoveApiClient:
    """Async client for UnipolMove's Private Area REST API."""

    def __init__(
        self,
        username: str,
        password: str,
        session: aiohttp.ClientSession,
        *,
        base_url: str = BASE_URL,
        language: str = "en-US",
    ) -> None:
        """Initialize the API client."""
        self._username = username
        self._password = password
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._language = language
        self._session_id = str(uuid.uuid4())
        self._gateway: GatewayConfig | None = None
        self._cookies: SessionCookies | None = None
        self._last_login_monotonic: float = 0.0
        self._auth_lock = asyncio.Lock()
        # Optional sections that failed (not merely empty) since the caller last cleared it
        self.failed_sections: set[str] = set()

    async def _async_ensure_gateway_config(self) -> GatewayConfig:
        """Load public IBM API Connect headers from /app/config/environment.json once."""
        if self._gateway is not None:
            return self._gateway

        url = f"{self._base_url}{ENVIRONMENT_CONFIG_PATH}"
        try:
            async with self._session.get(
                url,
                headers={"Accept": "application/json", "User-Agent": _USER_AGENT},
                timeout=_DEFAULT_TIMEOUT,
            ) as resp:
                if not resp.ok:
                    raise UnipolMoveApiError(
                        f"Failed to load UnipolMove gateway configuration (HTTP {resp.status})",
                        status=resp.status,
                    )
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UnipolMoveConnectionError(
                f"Connection error loading gateway configuration: {err}"
            ) from err

        if not isinstance(data, dict):
            raise UnipolMoveApiError("Invalid gateway configuration payload")

        apic = data.get("apiConnect") or {}
        h_us = apic.get("headers_us") or {}
        h_ut_prv = apic.get("headers_ut_prv") or {}
        h_mob = apic.get("headers_ut_prv_mobility_service") or h_ut_prv

        self._gateway = GatewayConfig(
            us_client_id=str(h_us.get("x-ibm-client-id") or ""),
            us_client_secret=str(h_us.get("x-ibm-client-secret") or ""),
            ut_prv_client_id=str(h_ut_prv.get("x-ibm-client-id") or ""),
            ut_prv_client_secret=str(h_ut_prv.get("x-ibm-client-secret") or ""),
            mobility_client_id=str(h_mob.get("x-ibm-client-id") or ""),
            mobility_client_secret=str(h_mob.get("x-ibm-client-secret") or ""),
            channel=str(data.get("x-unipol-canale") or "WEB"),
            tenant=str(data.get("x-unipolTech-tenant") or ""),
        )
        return self._gateway

    def _build_api_headers(
        self,
        path: str,
        gateway: GatewayConfig,
        *,
        accept: str = "application/json",
        referer: str = "https://www.unipolmove.it/app/post-vendita/homepage",
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Build headers required by UnipolMove's IBM API Gateway."""
        client_id, client_secret = gateway.credentials_for_path(path)
        headers: dict[str, str] = {
            "Accept": accept,
            "Accept-Language": f"{self._language},it-IT;q=0.8,en;q=0.6",
            "X-UNIPOL-REQUESTID": str(uuid.uuid4()),
            "X-UNIPOL-SEQUENCEID": "0",
            "X-UNIPOL-SESSIONID": self._session_id,
            "X-UNIPOL-CANALE": gateway.channel,
            "User-Agent": _USER_AGENT,
            "Referer": referer,
        }
        if client_id:
            headers["x-ibm-client-id"] = client_id
        if client_secret:
            headers["x-ibm-client-secret"] = client_secret
        if extra_headers:
            headers.update(extra_headers)
        return headers

    def _cookie_dict(self) -> dict[str, str]:
        """Return active session cookies for authenticated requests."""
        if not self._cookies:
            return {}
        cookies = {
            "MRHSession": self._cookies.mrh_session,
            "isLogged": "true",
        }
        if self._cookies.last_mrh_session:
            cookies["LastMRH_Session"] = self._cookies.last_mrh_session
        return cookies

    async def async_login(self) -> SessionCookies:
        """Authenticate against UnipolMove, loading the gateway headers at the same time."""
        _, cookies = await asyncio.gather(
            self._async_ensure_gateway_config(), self._async_post_login()
        )
        return cookies

    async def async_open_session(self) -> bool:
        """Sign in unless a session is already open. Return True if it was opened just now."""
        if self._cookies is not None:
            return False
        await self._async_ensure_session()
        return True

    async def _async_post_login(self) -> SessionCookies:
        """Submit the credentials and keep the session cookies they return."""
        url = f"{self._base_url}{LOGIN_PATH}"
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": f"{self._language},it-IT;q=0.8,en;q=0.6",
            "Content-Type": "application/x-www-form-urlencoded",
            "X-UNIPOL-REQUESTID": str(uuid.uuid4()),
            "X-UNIPOL-SEQUENCEID": "0",
            "X-UNIPOL-SESSIONID": self._session_id,
            "User-Agent": _USER_AGENT,
            "Origin": self._base_url,
            "Referer": f"{self._base_url}/app/login",
        }
        form_data = {
            "username": self._username,
            "password": self._password,
        }

        try:
            async with self._session.post(
                url,
                data=form_data,
                headers=headers,
                timeout=_DEFAULT_TIMEOUT,
            ) as resp:
                cookies: dict[str, str] = {}
                for hist_resp in getattr(resp, "history", None) or ():
                    cookies.update(_extract_cookies_from_response(hist_resp))
                cookies.update(_extract_cookies_from_response(resp))
                raw_text = await resp.text()

                if not resp.ok:
                    payload = _parse_json(raw_text)
                    code = _extract_error_code(payload)
                    msg = f"Login refused: {_extract_error_message(payload, resp.status)}"
                    if code is not None:
                        msg = f"{msg} (code {code})"
                    if resp.status in (400, 401) or code in (
                        _ERROR_CODE_WRONG_CREDENTIALS,
                        ERROR_CODE_PASSWORD_EXPIRED,
                    ):
                        raise UnipolMoveAuthError(msg, status=resp.status, code=code)
                    raise UnipolMoveApiError(msg, status=resp.status, code=code)

                mrh = cookies.get("MRHSession", "")
                last_mrh = cookies.get("LastMRH_Session", "")
                if not mrh or not last_mrh:
                    jar = getattr(self._session, "cookie_jar", None)
                    if jar is not None:
                        try:
                            jar_target = _YarlURL(self._base_url) if _YarlURL else self._base_url
                            jar_cookies = jar.filter_cookies(jar_target)
                            if not mrh and "MRHSession" in jar_cookies:
                                mrh = jar_cookies["MRHSession"].value
                            if not last_mrh and "LastMRH_Session" in jar_cookies:
                                last_mrh = jar_cookies["LastMRH_Session"].value
                        except Exception:  # noqa: BLE001
                            pass

                if not mrh:
                    # Wrong credentials get an error status: this is the maintenance page
                    raise UnipolMoveApiError(
                        "The portal did not open a session at login, it may be under maintenance",
                        status=resp.status,
                    )

                self._cookies = SessionCookies(
                    mrh_session=mrh,
                    last_mrh_session=last_mrh,
                )
                self._last_login_monotonic = time.monotonic()
                return self._cookies
        except UnipolMoveApiError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UnipolMoveConnectionError(f"Connection error during login: {err}") from err

    async def _async_ensure_session(
        self, *, expired: SessionCookies | None = None
    ) -> tuple[GatewayConfig, SessionCookies]:
        """Ensure gateway headers and authenticated cookies are loaded.

        Pass the cookies a rejected request was sent with as `expired`: only the first
        caller signs in again, the others reuse the session it obtained.
        """
        async with self._auth_lock:
            if self._cookies is None or self._cookies is expired:
                cookies = await self.async_login()
            else:
                cookies = self._cookies
            return await self._async_ensure_gateway_config(), cookies

    async def _async_request(self, method: str, path: str, **kwargs: Any) -> Any:
        """Perform an authenticated API request, repeating reads the gateway did not answer."""
        for delay in _GATEWAY_RETRY_DELAYS if method == "GET" else ():
            try:
                return await self._async_request_once(method, path, **kwargs)
            except UnipolMoveApiError as err:
                if err.status not in _GATEWAY_ERROR_STATUSES:
                    raise
                _LOGGER.debug("%s; trying again in %ss", err, delay)
            await asyncio.sleep(delay)
        return await self._async_request_once(method, path, **kwargs)

    async def _async_request_once(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        accept: str = "application/json",
        referer: str = "https://www.unipolmove.it/app/post-vendita/homepage",
        extra_headers: dict[str, str] | None = None,
        expect_bytes: bool = False,
        retry_on_auth: bool = True,
        retry_on_403: bool = True,
        timeout: aiohttp.ClientTimeout = _DEFAULT_TIMEOUT,
    ) -> Any:
        """Send one authenticated API request, signing in again if the session expired."""
        gateway, used_cookies = await self._async_ensure_session()
        url = f"{self._base_url}{path}"
        headers = self._build_api_headers(
            path, gateway, accept=accept, referer=referer, extra_headers=extra_headers
        )

        try:
            async with self._session.request(
                method,
                url,
                params=params,
                json=json_body,
                headers=headers,
                cookies=self._cookie_dict(),
                timeout=timeout,
            ) as resp:
                code: int | None = None
                if resp.status == 403:
                    code = _extract_error_code(_parse_json(await resp.text()))
                should_relogin = retry_on_auth and (
                    resp.status == 401
                    or code == _ERROR_CODE_SESSION_EXPIRED
                    or (
                        resp.status == 403
                        and code in (None, 403)  # no reason given
                        and retry_on_403
                        and (time.monotonic() - self._last_login_monotonic) > 60.0
                    )
                )
                if should_relogin:
                    _LOGGER.debug(
                        "Received HTTP %s on %s %s; refreshing UnipolMove session",
                        resp.status,
                        method,
                        path,
                    )
                    await self._async_ensure_session(expired=used_cookies)
                    return await self._async_request_once(
                        method,
                        path,
                        params=params,
                        json_body=json_body,
                        accept=accept,
                        referer=referer,
                        extra_headers=extra_headers,
                        expect_bytes=expect_bytes,
                        retry_on_auth=False,
                        retry_on_403=False,
                        timeout=timeout,
                    )

                if resp.status == 204:
                    return b"" if expect_bytes else None

                if expect_bytes:
                    raw_bytes = await resp.read()
                    if resp.status == 404:
                        raise UnipolMoveNotFoundError("Requested document not found", status=404)
                    if not resp.ok:
                        raise UnipolMoveApiError(
                            f"Document request failed with status {resp.status}",
                            status=resp.status,
                        )
                    if raw_bytes.lstrip().startswith(b"<") and retry_on_auth:
                        await self._async_ensure_session(expired=used_cookies)
                        return await self._async_request_once(
                            method,
                            path,
                            params=params,
                            json_body=json_body,
                            accept=accept,
                            referer=referer,
                            extra_headers=extra_headers,
                            expect_bytes=expect_bytes,
                            retry_on_auth=False,
                        )
                    return raw_bytes

                raw_text = await resp.text()
                if _looks_like_login_redirect(resp, raw_text):
                    if retry_on_auth:
                        _LOGGER.debug(
                            "Detected session redirect on %s %s; signing in again",
                            method,
                            path,
                        )
                        await self._async_ensure_session(expired=used_cookies)
                        return await self._async_request_once(
                            method,
                            path,
                            params=params,
                            json_body=json_body,
                            accept=accept,
                            referer=referer,
                            extra_headers=extra_headers,
                            expect_bytes=expect_bytes,
                            retry_on_auth=False,
                        )
                    raise UnipolMoveApiError(
                        f"The portal asked to sign in again right after a login calling {path}",
                        status=401,
                    )

                data = _parse_json(raw_text)
                if resp.status == 404:
                    raise UnipolMoveNotFoundError(
                        _extract_error_message(data, 404), status=404
                    )
                if not resp.ok:
                    msg = _extract_error_message(data, resp.status)
                    if resp.status in (401, 403) or resp.status >= 500:
                        msg = f"{msg} calling {path}"
                    raise UnipolMoveApiError(msg, status=resp.status, code=code)
                return data
        except UnipolMoveApiError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UnipolMoveConnectionError(
                f"Connection error calling {path}: {err}"
            ) from err

    # --- Contract Discovery & Details ---

    async def async_get_user_context(self) -> dict[str, Any]:
        """Fetch user context (PF vs PG account type) matching the portal login flow."""
        gateway = await self._async_ensure_gateway_config()
        extra = {"x-unipol-tenant": gateway.tenant} if gateway.tenant else None
        try:
            data = await self._async_request(
                "GET",
                _USER_CONTEXT_PATH,
                extra_headers=extra,
                referer="https://www.unipolmove.it/app/login",
            )
        except UnipolMoveAuthError:
            raise
        except UnipolMoveApiError as err:
            _LOGGER.debug("User context unavailable: %s", err)
            return {}
        return data if isinstance(data, dict) else {}

    async def async_get_contracts(self) -> list[dict[str, Any]]:
        """Discover active/valid UnipolMove contracts linked to the signed-in account.

        Mirrors the portal login flow: inspects /vendita/v1/contesto-utente to determine
        PF (personal) vs PG (business), then calls /vendita/v3/catalogo/widget?isCompany=<PF|PG>.
        """
        context = await self.async_get_user_context()
        tipo = str(context.get("tipo") or "").strip().upper()
        if tipo in ("PF", "PG"):
            candidate_params: list[dict[str, str] | None] = [
                {"isCompany": tipo},
                {"isCompany": "PG" if tipo == "PF" else "PF"},
            ]
        else:
            candidate_params = [{"isCompany": "PF"}, {"isCompany": "PG"}, None]

        ignored_states = {"proposto", "sospeso", ""}
        contracts: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        last_err: UnipolMoveApiError | None = None

        for params in candidate_params:
            try:
                data = await self._async_request("GET", _CATALOG_WIDGET_PATH, params=params)
            except UnipolMoveAuthError:
                raise
            except UnipolMoveApiError as err:
                last_err = err
                _LOGGER.debug("Catalog widget with params=%s failed: %s", params, err)
                continue

            if not isinstance(data, dict):
                continue
            raw_list = data.get("contratti")
            if raw_list is None and isinstance(data.get("catalog_widget"), dict):
                raw_list = data["catalog_widget"].get("contratti")
            if not isinstance(raw_list, list):
                continue

            for item in raw_list:
                if not isinstance(item, dict):
                    continue
                cid = str(item.get("idContratto") or "").strip()
                state = str(item.get("stato") or "").strip().lower()
                if cid and state not in ignored_states and cid not in seen_ids:
                    seen_ids.add(cid)
                    contracts.append(item)
            if contracts:
                break

        if not contracts and last_err is not None:
            _LOGGER.warning("Automatic contract discovery failed: %s", last_err)
        return contracts

    async def async_get_contract_details(self, contract_id: str) -> dict[str, Any]:
        """Fetch billing balance, last invoice summary, and devices for a contract."""
        cid = quote(str(contract_id), safe="")
        data = await self._async_request(
            "GET", _CONTRACT_DETAILS_PATH.format(contract_id=cid)
        )
        return data if isinstance(data, dict) else {}

    async def async_get_contract_profile(self, contract_id: str) -> dict[str, Any]:
        """Fetch contract offer, payment method metadata, and OBU device roster."""
        cid = quote(str(contract_id), safe="")
        data = await self._async_request(
            "GET", _CONTRACT_PROFILE_PATH.format(contract_id=cid)
        )
        return data if isinstance(data, dict) else {}

    # --- Movements, Anomalies & Aggregated Costs ---

    async def async_get_aggregate_costs(self, contract_id: str) -> dict[str, Any]:
        """Fetch accrued unbilled charges grouped by mobility category."""
        cid = quote(str(contract_id), safe="")
        try:
            data = await self._async_request(
                "GET",
                _AGGREGATE_COSTS_PATH.format(contract_id=cid),
                referer="https://www.unipolmove.it/app/post-vendita/homepage/movements",
                retry_on_403=False,
                timeout=_OPTIONAL_TIMEOUT,
            )
        except (UnipolMoveNotFoundError, UnipolMoveApiError) as err:
            _LOGGER.debug("Aggregate costs unavailable for %s: %s", contract_id, err)
            if not isinstance(err, UnipolMoveNotFoundError):
                self.failed_sections.add("costs")
            return {}
        return data if isinstance(data, dict) else {}

    async def async_get_movements_page(
        self,
        contract_id: str,
        *,
        offset: int = 1,
        limit: int = 100,
        interval: str = "ULTIMO_ANNO",
        data_inizio: str | None = None,
        data_fine: str | None = None,
        order_by: str = "date-D",
        payment_status: str = "0,1,3,4",
    ) -> dict[str, Any]:
        """Fetch one 1-based page of toll and mobility movements (v7 with v6 fallback)."""
        cid = quote(str(contract_id), safe="")
        params: dict[str, str] = {
            "offset": str(offset),
            "limite": str(limit),
            "intervallo": str(interval).strip().upper(),
            "ordinaPer": order_by,
            "statoPagamento": payment_status,
        }
        if data_inizio:
            params["dataInizio"] = data_inizio
        if data_fine:
            params["dataFine"] = data_fine
        referer = "https://www.unipolmove.it/app/post-vendita/homepage/movements"
        try:
            data = await self._async_request(
                "GET",
                _MOVEMENTS_V7_PATH.format(contract_id=cid),
                params=params,
                referer=referer,
            )
        except UnipolMoveNotFoundError:
            data = await self._async_request(
                "GET",
                _MOVEMENTS_V6_PATH.format(contract_id=cid),
                params=params,
                referer=referer,
            )
        return data if isinstance(data, dict) else {}

    async def _async_fetch_movements_window(
        self,
        contract_id: str,
        *,
        interval: str,
        data_inizio: str | None = None,
        data_fine: str | None = None,
        batch_size: int = 100,
        max_pages: int = 30,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Paginate through all 1-based pages for a single movements query window.

        Page 1 is fetched first to learn `paginazione.totaleElementi` and the
        server's effective page size; remaining pages are then fetched concurrently
        with bounded parallelism while preserving chronological page order.
        """
        first_page = await self.async_get_movements_page(
            contract_id,
            offset=1,
            limit=batch_size,
            interval=interval,
            data_inizio=data_inizio,
            data_fine=data_fine,
        )
        totals_from_movements: dict[str, Any] = {}
        if isinstance(first_page.get("importoTotaleDaAddebitare"), dict):
            totals_from_movements = first_page["importoTotaleDaAddebitare"]

        total_expected = 0
        pag = first_page.get("paginazione")
        if isinstance(pag, dict):
            try:
                total_expected = int(pag.get("totaleElementi") or 0)
            except (TypeError, ValueError):
                total_expected = 0

        first_items = first_page.get("listaMovimenti") or []
        if not isinstance(first_items, list) or not first_items:
            return [], totals_from_movements

        collected: list[dict[str, Any]] = [
            item for item in first_items if isinstance(item, dict)
        ]

        if total_expected > 0:
            if len(collected) >= total_expected:
                return collected, totals_from_movements
            page_size = max(1, len(first_items))
            total_pages = min(max_pages, math.ceil(total_expected / page_size))
            if total_pages <= 1:
                return collected, totals_from_movements

            sem = asyncio.Semaphore(_MOVEMENTS_CONCURRENCY)

            async def _fetch_page(pnum: int) -> list[dict[str, Any]]:
                async with sem:
                    pg = await self.async_get_movements_page(
                        contract_id,
                        offset=pnum,
                        limit=batch_size,
                        interval=interval,
                        data_inizio=data_inizio,
                        data_fine=data_fine,
                    )
                pg_items = pg.get("listaMovimenti") or []
                return [item for item in pg_items if isinstance(item, dict)]

            extra_pages = await asyncio.gather(
                *(_fetch_page(p) for p in range(2, total_pages + 1))
            )
            for pg_items in extra_pages:
                if not pg_items:
                    break
                collected.extend(pg_items)
            return collected, totals_from_movements

        if len(first_items) < batch_size:
            return collected, totals_from_movements

        for page_num in range(2, max_pages + 1):
            page = await self.async_get_movements_page(
                contract_id,
                offset=page_num,
                limit=batch_size,
                interval=interval,
                data_inizio=data_inizio,
                data_fine=data_fine,
            )
            items = page.get("listaMovimenti") or []
            if not isinstance(items, list) or not items:
                break
            collected.extend(item for item in items if isinstance(item, dict))
            if len(items) < batch_size:
                break

        return collected, totals_from_movements

    async def async_get_all_movements(
        self,
        contract_id: str,
        *,
        interval: str = "ULTIMO_ANNO",
        batch_size: int = 100,
        max_pages: int = 30,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Fetch all toll and mobility movements using UnipolMove's 1-based page pagination.

        Automatically splits ULTIMO_ANNO into two concurrent 6-month CUSTOM slices if the
        portal returns HTTP 413 / error 413000 (too many movements for a single yearly window).
        Returns (movements_list, aggregate_totals_if_present).
        """
        norm_interval = str(interval).strip().upper()
        try:
            return await self._async_fetch_movements_window(
                contract_id,
                interval=norm_interval,
                batch_size=batch_size,
                max_pages=max_pages,
            )
        except UnipolMoveApiError as err:
            is_too_large = err.status == 413 or "413000" in str(err)
            if not is_too_large or norm_interval != "ULTIMO_ANNO":
                raise

        _LOGGER.debug(
            "Yearly movements window returned 413 for %s; splitting into 6-month slices",
            contract_id,
        )
        today = date.today()
        mid = today - timedelta(days=182)
        year_ago = today - timedelta(days=365)
        (recent, totals), (older, older_totals) = await asyncio.gather(
            self._async_fetch_movements_window(
                contract_id,
                interval="CUSTOM",
                data_inizio=mid.isoformat(),
                data_fine=today.isoformat(),
                batch_size=batch_size,
                max_pages=max_pages,
            ),
            self._async_fetch_movements_window(
                contract_id,
                interval="CUSTOM",
                data_inizio=year_ago.isoformat(),
                data_fine=(mid - timedelta(days=1)).isoformat(),
                batch_size=batch_size,
                max_pages=max_pages,
            ),
        )
        return recent + older, (totals or older_totals)

    async def async_get_anomaly_movements(
        self,
        contract_id: str,
        *,
        today: date | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch anomalous transits over the last 9 months (matches portal query)."""
        cid = quote(str(contract_id), safe="")
        ref = today or date.today()
        start = ref - timedelta(days=275)
        params = {
            "offset": "1",
            "limite": "999",
            "intervallo": "CUSTOM",
            "dataInizio": start.isoformat(),
            "dataFine": ref.isoformat(),
            "onlyAnomalyTransits": "true",
            "statoPagamento": "0",
        }
        referer = "https://www.unipolmove.it/app/post-vendita/homepage/movements"
        data: Any = None
        for template in (_ANOMALY_MOVEMENTS_PATH, _ANOMALY_MOVEMENTS_V6_PATH):
            try:
                data = await self._async_request(
                    "GET",
                    template.format(contract_id=cid),
                    params=params,
                    referer=referer,
                    retry_on_403=False,
                    timeout=_OPTIONAL_TIMEOUT,
                )
                break
            except UnipolMoveNotFoundError:
                continue
            except UnipolMoveApiError as err:
                _LOGGER.debug("Anomaly movements unavailable for %s: %s", contract_id, err)
                self.failed_sections.add("anomalies")
                return []
        if isinstance(data, dict):
            items = data.get("listaMovimenti") or []
            return [m for m in items if isinstance(m, dict)]
        return []

    # --- Invoices, Services, Support Tickets & Cards ---

    async def async_get_invoices(
        self,
        contract_id: str,
        *,
        limit: int = 24,
        interval: str = "TUTTO",
    ) -> dict[str, Any] | list[Any]:
        """Fetch invoice history (v3 with Business FNC and v2 fallbacks)."""
        cid = quote(str(contract_id), safe="")
        params = {
            "intervallo": interval,
            "limite": str(max(1, limit)),
        }
        referer = "https://www.unipolmove.it/app/post-vendita/homepage/invoices"
        last_valid: dict[str, Any] | list[Any] = {}
        answered = False
        early_errors: list[int | None] = []
        for template in (_INVOICES_V3_PATH, _INVOICES_BUSINESS_PATH, _INVOICES_V2_PATH):
            try:
                data = await self._async_request(
                    "GET",
                    template.format(contract_id=cid),
                    params=params,
                    referer=referer,
                    retry_on_403=False,
                    timeout=_OPTIONAL_TIMEOUT,
                )
            except UnipolMoveNotFoundError:
                continue
            except UnipolMoveApiError as err:
                _LOGGER.debug("Invoices endpoint %s unavailable for %s: %s", template, contract_id, err)
                if not answered:
                    early_errors.append(err.status)
                continue
            answered = True
            if isinstance(data, list) and data:
                return data
            if isinstance(data, dict):
                has_items = any(
                    isinstance(data.get(k), list) and data.get(k)
                    for k in ("listaFatture", "fatture", "invoices", "fattureFNCAnnoList")
                )
                if has_items:
                    return data
                if not last_valid:
                    last_valid = data
        # An empty list is only trusted if no endpoint failed before one answered. HTTP 403 is
        # expected on the endpoint of the other account type, unless all of them refuse
        if any(status != 403 for status in early_errors) or (early_errors and not answered):
            self.failed_sections.add("invoices")
        return last_valid

    async def async_get_activated_services(
        self,
        contract_id: str,
        plates: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch active mobility services and toll conventions (v3 with v4/business fallback)."""
        cid = quote(str(contract_id), safe="")
        params: dict[str, Any] = {}
        clean_plates = [p.strip() for p in (plates or []) if p and p.strip()]
        if clean_plates:
            params["targhe"] = ",".join(clean_plates)
        referer = "https://www.unipolmove.it/app/post-vendita/homepage"
        data: Any = None
        for template in (
            _ACTIVE_SERVICES_PATH,
            _ACTIVE_SERVICES_V4_PATH,
            _ACTIVE_SERVICES_BUSINESS_PATH,
        ):
            try:
                data = await self._async_request(
                    "GET",
                    template.format(contract_id=cid),
                    params=params or None,
                    referer=referer,
                    retry_on_403=False,
                    timeout=_OPTIONAL_TIMEOUT,
                )
                break
            except UnipolMoveNotFoundError:
                continue
            except UnipolMoveApiError as err:
                _LOGGER.debug("Activated services unavailable for %s: %s", contract_id, err)
                return []
        if isinstance(data, list):
            return [s for s in data if isinstance(s, dict)]
        if isinstance(data, dict):
            for key in ("servizi", "listaServizi", "items"):
                val = data.get(key)
                if isinstance(val, list):
                    return [s for s in val if isinstance(s, dict)]
        return []

    async def async_get_card_alerts(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Fetch unpaid and expired/expiring payment card lists concurrently."""

        async def _fetch_list(path: str) -> list[dict[str, Any]]:
            try:
                data = await self._async_request(
                    "GET",
                    path,
                    retry_on_403=False,
                    timeout=_OPTIONAL_TIMEOUT,
                )
                if isinstance(data, list):
                    return [item for item in data if isinstance(item, dict)]
            except (UnipolMoveNotFoundError, UnipolMoveApiError) as err:
                _LOGGER.debug("Card check %s unavailable: %s", path, err)
                if err.status not in (403, 404):  # not offered to every account type
                    self.failed_sections.add("card_alerts")
            return []

        unpaid, expired = await asyncio.gather(
            _fetch_list(_CARD_UNPAID_PATH),
            _fetch_list(_CARD_EXPIRED_PATH),
        )
        return unpaid, expired

    async def async_get_payment_cards(self) -> list[dict[str, Any]]:
        """Fetch saved payment card metadata (graceful empty list for SDD accounts)."""
        try:
            data = await self._async_request(
                "GET",
                _CARD_LIST_PATH,
                referer="https://www.unipolmove.it/app/post-vendita/homepage/profile/payment-data",
                retry_on_403=False,
                timeout=_OPTIONAL_TIMEOUT,
            )
        except (UnipolMoveNotFoundError, UnipolMoveApiError) as err:
            _LOGGER.debug("Saved payment cards unavailable: %s", err)
            return []
        if isinstance(data, list):
            return [c for c in data if isinstance(c, dict)]
        if isinstance(data, dict):
            cards = data.get("listaCarte") or data.get("carte") or []
            if isinstance(cards, list):
                return [c for c in cards if isinstance(c, dict)]
        return []

    async def async_get_support_tickets(
        self,
        contract_id: str,
        *,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Fetch customer support tickets and reports (v1 with Business v2 fallback)."""
        cid = quote(str(contract_id), safe="")
        params = {
            "categoria": "TUTTI",
            "tipologia": "TUTTI",
            "offset": "0",
            "limite": str(max(1, limit)),
        }
        referer = "https://www.unipolmove.it/app/post-vendita/homepage/assistance-and-reports"
        data: Any = None
        for template in (_SUPPORT_TICKETS_V1_PATH, _SUPPORT_TICKETS_V2_PATH):
            try:
                data = await self._async_request(
                    "GET",
                    template.format(contract_id=cid),
                    params=params,
                    referer=referer,
                    retry_on_403=False,
                    timeout=_OPTIONAL_TIMEOUT,
                )
                break
            except UnipolMoveNotFoundError:
                continue
            except UnipolMoveApiError as err:
                _LOGGER.debug("Support tickets unavailable for %s: %s", contract_id, err)
                if err.status != 403:  # not offered to every account type
                    self.failed_sections.add("tickets")
                return []
        if isinstance(data, list):
            return [t for t in data if isinstance(t, dict)]
        if isinstance(data, dict):
            items = data.get("segnalazioni") or data.get("listaSegnalazioni") or []
            if isinstance(items, list):
                return [t for t in items if isinstance(t, dict)]
        return []

    async def async_get_device_tracking(
        self,
        contract_id: str,
        encrypted_device_code: str,
    ) -> list[dict[str, Any]]:
        """Fetch shipment tracking steps for a pending or in-transit OBU device."""
        cid = quote(str(contract_id), safe="")
        enc = quote(str(encrypted_device_code), safe="")
        try:
            data = await self._async_request(
                "GET",
                _DEVICE_TRACKING_PATH.format(contract_id=cid, encrypted_code=enc),
                referer="https://www.unipolmove.it/app/post-vendita/homepage/tracking-device",
                retry_on_403=False,
                timeout=_OPTIONAL_TIMEOUT,
            )
        except (UnipolMoveNotFoundError, UnipolMoveApiError) as err:
            _LOGGER.debug("Device tracking unavailable for %s: %s", contract_id, err)
            return []
        if isinstance(data, dict):
            steps = data.get("stepTracciamento") or data.get("steps") or []
            if isinstance(steps, list):
                return [s for s in steps if isinstance(s, dict)]
        return []

    # --- Document & Report Downloads (Read-Only) ---

    async def async_download_invoice_pdf(
        self, contract_id: str, document_id: str
    ) -> bytes:
        """Download an official invoice PDF by its document identifier."""
        cid = quote(str(contract_id), safe="")
        did = quote(str(document_id), safe="")
        raw = await self._async_request(
            "GET",
            _INVOICE_PDF_PATH.format(contract_id=cid, doc_id=did),
            accept="*/*",
            referer="https://www.unipolmove.it/app/post-vendita/homepage/invoices",
            expect_bytes=True,
        )
        if not isinstance(raw, bytes) or not raw:
            raise UnipolMoveApiError("Empty invoice PDF response")
        return raw

    def _prepare_movements_export_payload(
        self,
        movements: list[dict[str, Any]],
        holder_name: str,
    ) -> dict[str, Any]:
        """Build the portal request body for movements PDF and Excel exports."""
        prepared: list[dict[str, Any]] = []
        for idx, mov in enumerate(movements):
            item = dict(mov)
            item["checked"] = True
            item["id"] = str(idx)
            prepared.append(item)
        return {
            "intestatario": holder_name or "UnipolMove",
            "listaMovimenti": prepared,
        }

    async def async_generate_movements_pdf(
        self,
        contract_id: str,
        movements: list[dict[str, Any]],
        holder_name: str,
    ) -> bytes:
        """Generate an official UnipolMove PDF expense report for selected movements."""
        cid = quote(str(contract_id), safe="")
        payload = self._prepare_movements_export_payload(movements, holder_name)
        raw = await self._async_request(
            "POST",
            _MOVEMENTS_PDF_PATH.format(contract_id=cid),
            json_body=payload,
            accept="*/*",
            referer="https://www.unipolmove.it/app/post-vendita/homepage/movements",
            expect_bytes=True,
        )
        if not isinstance(raw, bytes) or not raw:
            raise UnipolMoveApiError("Empty movements PDF response")
        return raw

    async def async_generate_movements_excel(
        self,
        contract_id: str,
        movements: list[dict[str, Any]],
        holder_name: str,
    ) -> bytes:
        """Generate an official UnipolMove Excel spreadsheet for selected movements."""
        cid = quote(str(contract_id), safe="")
        payload = self._prepare_movements_export_payload(movements, holder_name)
        raw = await self._async_request(
            "POST",
            _MOVEMENTS_EXCEL_PATH.format(contract_id=cid),
            json_body=payload,
            accept="*/*",
            referer="https://www.unipolmove.it/app/post-vendita/homepage/movements",
            expect_bytes=True,
        )
        if not isinstance(raw, bytes) or not raw:
            raise UnipolMoveApiError("Empty movements Excel response")
        return raw
