"""DataUpdateCoordinator for MoneyCoach."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .aggregate import (
    summarize_accounts,
    summarize_bills,
    summarize_budgets,
    summarize_cash_flow,
    summarize_goals,
    summarize_latest_transaction,
    summarize_net_worth,
    summarize_spending,
    summarize_subscriptions,
)
from .api import MoneyCoachApiError, MoneyCoachAuthError, MoneyCoachClient
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


class MoneyCoachCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator that polls the MoneyCoach MCP gateway."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: MoneyCoachClient,
        scan_interval: int,
    ) -> None:
        """Initialise the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=scan_interval),
            config_entry=entry,
        )
        self.client = client
        self._warned: set[str] = set()

    async def _async_optional(self, label: str, coroutine: Any) -> Any:
        """Await an optional tool call; failures degrade that section only."""
        try:
            return await coroutine
        except MoneyCoachAuthError:
            if label not in self._warned:
                _LOGGER.warning(
                    "MoneyCoach tool '%s' rejected the gateway token. Sections "
                    "that depend on it will be unavailable.",
                    label,
                )
                self._warned.add(label)
            return None
        except MoneyCoachApiError as err:
            _LOGGER.debug("Could not fetch MoneyCoach %s: %s", label, err)
            return None

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch net worth (required) and every optional section."""
        try:
            net_worth_raw = await self.client.async_get_net_worth()
        except MoneyCoachAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except MoneyCoachApiError as err:
            raise UpdateFailed(str(err)) from err

        net_worth = summarize_net_worth(net_worth_raw)
        if net_worth is None:
            raise UpdateFailed("MoneyCoach returned no net worth value.")
        currency = net_worth.get("currency")

        accounts_raw = await self._async_optional(
            "list_accounts", self.client.async_list_accounts()
        )
        cash_flow_raw = await self._async_optional(
            "get_cash_flow", self.client.async_get_cash_flow()
        )
        cash_flow_last_raw = await self._async_optional(
            "get_cash_flow_last_month", self.client.async_get_cash_flow_last_month()
        )
        spending_raw = await self._async_optional(
            "get_spending_summary", self.client.async_get_spending_summary()
        )
        budgets_raw = await self._async_optional(
            "list_budgets", self.client.async_list_budgets()
        )
        bills_raw = await self._async_optional(
            "get_upcoming_bills", self.client.async_get_upcoming_bills()
        )
        subs_raw = await self._async_optional(
            "list_subscriptions", self.client.async_list_subscriptions()
        )
        goals_raw = await self._async_optional(
            "list_goals", self.client.async_list_goals()
        )
        latest_raw = await self._async_optional(
            "search_transactions", self.client.async_get_latest_transaction()
        )

        return {
            "net_worth": net_worth,
            "accounts": summarize_accounts(accounts_raw),
            "cash_flow_month": summarize_cash_flow(cash_flow_raw),
            "cash_flow_last_month": summarize_cash_flow(cash_flow_last_raw),
            "spending_month": summarize_spending(spending_raw),
            "budgets": summarize_budgets(budgets_raw),
            "bills": summarize_bills(bills_raw, currency=currency),
            "subscriptions": summarize_subscriptions(subs_raw),
            "goals": summarize_goals(goals_raw),
            "latest_transaction": summarize_latest_transaction(latest_raw),
        }
