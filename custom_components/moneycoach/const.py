"""Constants for the MoneyCoach integration."""

from __future__ import annotations

DOMAIN = "moneycoach"

# Config keys (CONF_URL comes from homeassistant.const)
CONF_TOKEN = "token"
CONF_SCAN_INTERVAL = "scan_interval"

# Defaults
DEFAULT_NAME = "MoneyCoach"
DEFAULT_SCAN_INTERVAL = 30  # minutes
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 1440

# HTTP MCP gateway (Streamable HTTP, JSON-RPC 2.0, stateless)
DEFAULT_PORT = 2031
MCP_ENDPOINT = "/mcp"
REQUEST_TIMEOUT = 60  # seconds
BILLS_WINDOW_DAYS = 14

# MCP tool names exposed by the gateway (read-only allowlist)
TOOL_LIST_ACCOUNTS = "list_accounts"
TOOL_GET_NET_WORTH = "get_net_worth"
TOOL_GET_CASH_FLOW = "get_cash_flow"
TOOL_GET_SPENDING_SUMMARY = "get_spending_summary"
TOOL_LIST_BUDGETS = "list_budgets"
TOOL_LIST_GOALS = "list_goals"
TOOL_LIST_SUBSCRIPTIONS = "list_subscriptions"
TOOL_GET_UPCOMING_BILLS = "get_upcoming_bills"
TOOL_SEARCH_TRANSACTIONS = "search_transactions"

# Periods accepted by get_cash_flow / get_spending_summary
PERIOD_THIS_MONTH = "this_month"
PERIOD_LAST_MONTH = "last_month"
