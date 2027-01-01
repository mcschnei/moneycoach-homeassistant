"""API client for the MoneyCoach HTTP MCP gateway."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import aiohttp

from .const import (
    BILLS_WINDOW_DAYS,
    MCP_ENDPOINT,
    PERIOD_LAST_MONTH,
    PERIOD_THIS_MONTH,
    REQUEST_TIMEOUT,
    TOOL_GET_CASH_FLOW,
    TOOL_GET_NET_WORTH,
    TOOL_GET_SPENDING_SUMMARY,
    TOOL_GET_UPCOMING_BILLS,
    TOOL_LIST_ACCOUNTS,
    TOOL_LIST_BUDGETS,
    TOOL_LIST_GOALS,
    TOOL_LIST_SUBSCRIPTIONS,
    TOOL_SEARCH_TRANSACTIONS,
)

_LOGGER = logging.getLogger(__name__)


class MoneyCoachApiError(Exception):
    """Generic MoneyCoach gateway error (connection / unexpected response)."""


class MoneyCoachAuthError(MoneyCoachApiError):
    """Raised when the bearer token is missing, invalid or rejected."""


def _decode_message(text: str) -> dict[str, Any] | None:
    """Decode a JSON-RPC response body.

    The gateway answers with a plain JSON object. A Streamable HTTP server may
    also wrap the answer in a server-sent-events stream (`data: {...}` lines),
    so both shapes are accepted.
    """
    stripped = text.lstrip()
    if stripped.startswith("{"):
        try:
            value = json.loads(stripped)
        except ValueError:
            return None
        return value if isinstance(value, dict) else None

    message: dict[str, Any] | None = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[len("data:") :].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            value = json.loads(payload)
        except ValueError:
            continue
        if isinstance(value, dict) and ("result" in value or "error" in value):
            message = value
    return message


class MoneyCoachClient:
    """Small async JSON-RPC client for the MoneyCoach MCP gateway."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        token: str,
    ) -> None:
        """Initialise the client."""
        self._session = session
        self._base_url = base_url.rstrip("/")
        if self._base_url.endswith(MCP_ENDPOINT):
            self._base_url = self._base_url[: -len(MCP_ENDPOINT)]
        self._token = token

    @property
    def _url(self) -> str:
        """Full URL of the JSON-RPC endpoint."""
        return f"{self._base_url}{MCP_ENDPOINT}"

    @property
    def _headers(self) -> dict[str, str]:
        """Auth and content headers."""
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }

    async def _async_call_tool(
        self, name: str, arguments: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Call one MCP tool and return its structured (JSON) result."""
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        }
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                response = await self._session.post(
                    self._url, json=payload, headers=self._headers
                )
                text = await response.text()
        except asyncio.TimeoutError as err:
            raise MoneyCoachApiError(
                f"Timeout talking to the MoneyCoach gateway at {self._url}"
            ) from err
        except aiohttp.ClientError as err:
            raise MoneyCoachApiError(
                f"Error connecting to the MoneyCoach gateway: {err}"
            ) from err

        if response.status in (401, 403):
            raise MoneyCoachAuthError(
                "Authentication failed. Check the gateway token."
            )
        if response.status != 200:
            raise MoneyCoachApiError(
                f"Unexpected response {response.status} from the MoneyCoach "
                f"gateway: {text[:200]}"
            )

        message = _decode_message(text)
        if message is None:
            raise MoneyCoachApiError(
                "The MoneyCoach gateway returned a non-JSON response. Check the "
                "URL points at the MCP gateway (port 2031), not a web page."
            )
        if message.get("error"):
            error = message["error"]
            detail = error.get("message", error) if isinstance(error, dict) else error
            raise MoneyCoachApiError(f"MoneyCoach tool '{name}' failed: {detail}")

        result = message.get("result")
        if not isinstance(result, dict):
            raise MoneyCoachApiError(
                f"MoneyCoach tool '{name}' returned no result object."
            )

        structured = result.get("structuredContent")
        if isinstance(structured, dict):
            return structured

        # Fallback: some MCP servers return the JSON payload as text content only.
        for item in result.get("content") or []:
            if not isinstance(item, dict) or item.get("type") != "text":
                continue
            try:
                value = json.loads(item.get("text") or "")
            except ValueError:
                continue
            if isinstance(value, dict):
                return value

        raise MoneyCoachApiError(
            f"MoneyCoach tool '{name}' returned no structured result."
        )

    async def async_get_net_worth(self) -> dict[str, Any]:
        """Fetch total net worth in the app currency."""
        return await self._async_call_tool(TOOL_GET_NET_WORTH)

    async def async_list_accounts(self) -> dict[str, Any]:
        """Fetch all accounts with balances."""
        return await self._async_call_tool(TOOL_LIST_ACCOUNTS)

    async def async_get_cash_flow(
        self, period: str = PERIOD_THIS_MONTH
    ) -> dict[str, Any]:
        """Fetch income, expenses and net for a period."""
        return await self._async_call_tool(
            TOOL_GET_CASH_FLOW, {"period": period}
        )

    async def async_get_spending_summary(
        self,
        period: str = PERIOD_THIS_MONTH,
        group_by: str = "category",
        compare: bool = True,
    ) -> dict[str, Any]:
        """Fetch total spending for a period, grouped and compared."""
        return await self._async_call_tool(
            TOOL_GET_SPENDING_SUMMARY,
            {
                "period": period,
                "groupBy": group_by,
                "compareToPreviousPeriod": compare,
            },
        )

    async def async_list_budgets(self) -> dict[str, Any]:
        """Fetch budget summaries (limit, spent, remaining)."""
        return await self._async_call_tool(TOOL_LIST_BUDGETS)

    async def async_list_goals(self) -> dict[str, Any]:
        """Fetch goal summaries."""
        return await self._async_call_tool(TOOL_LIST_GOALS)

    async def async_list_subscriptions(self) -> dict[str, Any]:
        """Fetch recurring costs and their 30-day summary."""
        return await self._async_call_tool(TOOL_LIST_SUBSCRIPTIONS)

    async def async_get_upcoming_bills(
        self, within_days: int = BILLS_WINDOW_DAYS
    ) -> dict[str, Any]:
        """Fetch due dates of recurring expenses within the next days."""
        return await self._async_call_tool(
            TOOL_GET_UPCOMING_BILLS, {"withinDays": within_days}
        )

    async def async_get_latest_transaction(self) -> dict[str, Any]:
        """Fetch the newest transaction (freshness check)."""
        return await self._async_call_tool(
            TOOL_SEARCH_TRANSACTIONS, {"limit": 1}
        )

    async def async_get_cash_flow_last_month(self) -> dict[str, Any]:
        """Fetch cash flow for last month."""
        return await self.async_get_cash_flow(PERIOD_LAST_MONTH)
