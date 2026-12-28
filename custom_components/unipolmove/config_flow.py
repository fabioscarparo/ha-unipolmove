"""Config flow and options flow for the UnipolMove integration."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    ERROR_CODE_PASSWORD_EXPIRED,
    UnipolMoveApiClient,
    UnipolMoveApiError,
    UnipolMoveAuthError,
    UnipolMoveConnectionError,
)
from .const import (
    CONF_CONTRACT_ID,
    CONF_INVOICE_LIMIT,
    CONF_MOVEMENT_INTERVAL,
    CONF_SCAN_INTERVAL,
    DEFAULT_INVOICE_LIMIT,
    DEFAULT_MOVEMENT_INTERVAL,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    MAX_INVOICE_LIMIT,
    MAX_SCAN_INTERVAL_HOURS,
    MIN_INVOICE_LIMIT,
    MIN_SCAN_INTERVAL_HOURS,
    MOVEMENT_INTERVALS,
)

_LOGGER = logging.getLogger(__name__)


def _credentials_schema(default_username: str = "") -> vol.Schema:
    """Return the credentials form schema."""
    return vol.Schema(
        {
            vol.Required(CONF_USERNAME, default=default_username): TextSelector(
                TextSelectorConfig(
                    type=TextSelectorType.EMAIL,
                    autocomplete="username",
                )
            ),
            vol.Required(CONF_PASSWORD): TextSelector(
                TextSelectorConfig(
                    type=TextSelectorType.PASSWORD,
                    autocomplete="current-password",
                )
            ),
        }
    )


def _credentials_error(err: UnipolMoveAuthError) -> str:
    """Log why the portal refused the credentials and return the matching form error."""
    _LOGGER.warning("UnipolMove: %s", err)
    return "password_expired" if err.code == ERROR_CODE_PASSWORD_EXPIRED else "invalid_auth"


def _format_contract_label(contract: dict[str, Any]) -> str:
    """Build a readable dropdown label for a discovered contract."""
    cid = str(contract.get("idContratto") or "")
    offer = str(contract.get("nomeOfferta") or "").strip()
    plates = [
        str(t.get("targa")).strip()
        for t in (contract.get("targhe") or [])
        if isinstance(t, dict) and t.get("targa")
    ]
    details = [part for part in (offer, ", ".join(plates[:2])) if part]
    return f"{cid} ({' - '.join(details)})" if details else cid


class UnipolMoveConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for UnipolMove."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow state."""
        self._username: str = ""
        self._password: str = ""
        self._contracts: list[dict[str, Any]] = []
        self._reauth_entry: ConfigEntry | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return UnipolMoveOptionsFlow()

    async def _async_validate_login(
        self, username: str, password: str
    ) -> tuple[list[dict[str, Any]], dict[str, str]]:
        """Validate credentials and discover linked contracts."""
        errors: dict[str, str] = {}
        session = async_create_clientsession(
            self.hass, auto_cleanup=False, cookie_jar=aiohttp.CookieJar()
        )
        client = UnipolMoveApiClient(
            username=username,
            password=password,
            session=session,
            language=self.hass.config.language or "en-US",
        )
        try:
            await client.async_login()
            contracts = await client.async_get_contracts()
        except UnipolMoveAuthError as err:
            errors["base"] = _credentials_error(err)
            return [], errors
        except UnipolMoveConnectionError:
            errors["base"] = "cannot_connect"
            return [], errors
        except UnipolMoveApiError as err:
            _LOGGER.error("UnipolMove API error during config flow: %s", err)
            errors["base"] = "portal_error"
            return [], errors
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error during UnipolMove config flow")
            errors["base"] = "unknown"
            return [], errors
        finally:
            session.detach()

        return contracts, errors

    async def _async_validate_manual_contract(
        self, contract_id: str
    ) -> dict[str, str]:
        """Validate a manually entered contract ID against the UnipolMove API."""
        errors: dict[str, str] = {}
        session = async_create_clientsession(
            self.hass, auto_cleanup=False, cookie_jar=aiohttp.CookieJar()
        )
        client = UnipolMoveApiClient(
            username=self._username,
            password=self._password,
            session=session,
            language=self.hass.config.language or "en-US",
        )
        try:
            await client.async_login()
            details = await client.async_get_contract_details(contract_id)
            if not details:
                errors["base"] = "invalid_contract"
        except UnipolMoveAuthError as err:
            errors["base"] = _credentials_error(err)
        except UnipolMoveConnectionError:
            errors["base"] = "cannot_connect"
        except UnipolMoveApiError:
            errors["base"] = "invalid_contract"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error validating UnipolMove contract ID")
            errors["base"] = "unknown"
        finally:
            session.detach()
        return errors

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial credentials step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]
            contracts, errors = await self._async_validate_login(username, password)
            if not errors:
                self._username = username
                self._password = password
                self._contracts = contracts
                if len(contracts) == 1:
                    return await self._async_create_for_contract(
                        str(contracts[0]["idContratto"])
                    )
                if len(contracts) > 1:
                    return await self.async_step_select_contract()
                return await self.async_step_manual_contract()

        return self.async_show_form(
            step_id="user",
            data_schema=_credentials_schema(
                user_input.get(CONF_USERNAME, "") if user_input else ""
            ),
            errors=errors,
        )

    async def async_step_select_contract(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose a contract when multiple are linked to the account."""
        if user_input is not None:
            return await self._async_create_for_contract(
                str(user_input[CONF_CONTRACT_ID]).strip()
            )

        options = [
            SelectOptionDict(
                value=str(c["idContratto"]),
                label=_format_contract_label(c),
            )
            for c in self._contracts
            if c.get("idContratto")
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_CONTRACT_ID): SelectSelector(
                    SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
                )
            }
        )
        return self.async_show_form(step_id="select_contract", data_schema=schema)

    async def async_step_manual_contract(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Fallback step to enter the contract ID manually if automatic discovery returned none."""
        errors: dict[str, str] = {}
        if user_input is not None:
            contract_id = user_input[CONF_CONTRACT_ID].strip().upper()
            errors = await self._async_validate_manual_contract(contract_id)
            if not errors:
                return await self._async_create_for_contract(contract_id)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_CONTRACT_ID,
                    default=user_input.get(CONF_CONTRACT_ID, "") if user_input else "",
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT))
            }
        )
        return self.async_show_form(
            step_id="manual_contract", data_schema=schema, errors=errors
        )

    async def _async_create_for_contract(self, contract_id: str) -> ConfigFlowResult:
        """Create the config entry for a selected UnipolMove contract."""
        await self.async_set_unique_id(contract_id)
        self._abort_if_unique_id_configured()

        return self.async_create_entry(
            title=f"UnipolMove ({contract_id})",
            data={
                CONF_USERNAME: self._username,
                CONF_PASSWORD: self._password,
                CONF_CONTRACT_ID: contract_id,
            },
            options={
                CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL_HOURS,
                CONF_MOVEMENT_INTERVAL: DEFAULT_MOVEMENT_INTERVAL,
                CONF_INVOICE_LIMIT: DEFAULT_INVOICE_LIMIT,
            },
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication when credentials change or session expires."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm updated credentials for an existing entry."""
        errors: dict[str, str] = {}
        existing_username = (
            self._reauth_entry.data.get(CONF_USERNAME, "")
            if self._reauth_entry
            else ""
        )

        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]
            _, errors = await self._async_validate_login(username, password)
            if not errors and self._reauth_entry:
                return self.async_update_reload_and_abort(
                    self._reauth_entry,
                    data_updates={
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                    },
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=_credentials_schema(
                user_input.get(CONF_USERNAME, existing_username)
                if user_input
                else existing_username
            ),
            errors=errors,
        )


class UnipolMoveOptionsFlow(OptionsFlow):
    """Handle options for the UnipolMove integration."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage polling frequency and history depth."""
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data={
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_MOVEMENT_INTERVAL: str(user_input[CONF_MOVEMENT_INTERVAL]),
                    CONF_INVOICE_LIMIT: int(user_input[CONF_INVOICE_LIMIT]),
                },
            )

        current_scan = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_HOURS
        )
        current_interval = str(
            self.config_entry.options.get(
                CONF_MOVEMENT_INTERVAL, DEFAULT_MOVEMENT_INTERVAL
            )
        ).lower()
        if current_interval not in MOVEMENT_INTERVALS:
            current_interval = DEFAULT_MOVEMENT_INTERVAL
        current_limit = self.config_entry.options.get(
            CONF_INVOICE_LIMIT, DEFAULT_INVOICE_LIMIT
        )

        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=current_scan): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_SCAN_INTERVAL_HOURS,
                        max=MAX_SCAN_INTERVAL_HOURS,
                        step=1,
                        unit_of_measurement="h",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_MOVEMENT_INTERVAL, default=current_interval
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=MOVEMENT_INTERVALS,
                        translation_key="movement_interval",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(CONF_INVOICE_LIMIT, default=current_limit): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_INVOICE_LIMIT,
                        max=MAX_INVOICE_LIMIT,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
