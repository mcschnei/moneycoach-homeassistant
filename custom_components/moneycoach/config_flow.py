"""Config flow for the MoneyCoach integration."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import MoneyCoachApiError, MoneyCoachAuthError, MoneyCoachClient
from .const import (
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_PORT,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

DEFAULT_URL = f"http://127.0.0.1:{DEFAULT_PORT}"


def _normalize_url(url: str) -> str:
    """Trim whitespace and trailing slashes from the URL."""
    return url.strip().rstrip("/")


async def _async_validate(hass, url: str, token: str) -> None:
    """Validate connection + token by fetching the net worth.

    Raises MoneyCoachAuthError or MoneyCoachApiError on failure.
    """
    session = async_get_clientsession(hass)
    client = MoneyCoachClient(session, url, token)
    await client.async_get_net_worth()


class MoneyCoachConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for MoneyCoach."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            url = _normalize_url(user_input[CONF_URL])
            token = user_input[CONF_TOKEN].strip()

            if not urlparse(url).scheme:
                errors[CONF_URL] = "invalid_url"
            else:
                try:
                    await _async_validate(self.hass, url, token)
                except MoneyCoachAuthError:
                    errors["base"] = "invalid_auth"
                except MoneyCoachApiError:
                    errors["base"] = "cannot_connect"
                else:
                    await self.async_set_unique_id(url)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=DEFAULT_NAME,
                        data={CONF_URL: url, CONF_TOKEN: token},
                    )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_URL,
                    default=(user_input or {}).get(CONF_URL, DEFAULT_URL),
                ): str,
                vol.Required(CONF_TOKEN): str,
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle reauth when the gateway token becomes invalid."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm reauth with a fresh token."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            try:
                await _async_validate(self.hass, entry.data[CONF_URL], token)
            except MoneyCoachAuthError:
                errors["base"] = "invalid_auth"
            except MoneyCoachApiError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    entry, data={**entry.data, CONF_TOKEN: token}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): str}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> MoneyCoachOptionsFlow:
        """Return the options flow handler."""
        return MoneyCoachOptionsFlow()


class MoneyCoachOptionsFlow(OptionsFlow):
    """Handle MoneyCoach options (polling interval)."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=current): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
