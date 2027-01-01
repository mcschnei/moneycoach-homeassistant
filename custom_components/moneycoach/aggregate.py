"""Pure aggregation helpers for the MoneyCoach integration.

No Home Assistant imports here on purpose: these functions are plain
dict -> dict transformations and can be tested against real gateway payloads.
"""

from __future__ import annotations

from typing import Any


def _num(value: Any) -> float | None:
    """Coerce a JSON value to a rounded float, or None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, 2)


def _name_of(item: Any) -> str | None:
    """Extract a readable name from a string or a small dict."""
    if isinstance(item, str):
        return item or None
    if isinstance(item, dict):
        for key in ("name", "accountName", "label", "currencyCode", "id"):
            value = item.get(key)
            if isinstance(value, str) and value:
                return value
    return None


def summarize_net_worth(payload: Any) -> dict[str, Any] | None:
    """Reduce the get_net_worth tool result."""
    if not isinstance(payload, dict):
        return None
    amount = _num(payload.get("amount"))
    if amount is None:
        return None
    return {
        "amount": amount,
        "currency": payload.get("currencyCode") or None,
        "account_count": payload.get("accountCount"),
        "generated_at": payload.get("generatedAt"),
        "stale_accounts": [
            name
            for name in (_name_of(item) for item in payload.get("staleAccounts") or [])
            if name
        ],
        "excluded_accounts": [
            name
            for name in (
                _name_of(item) for item in payload.get("excludedAccounts") or []
            )
            if name
        ],
    }


def summarize_accounts(payload: Any) -> dict[str, Any] | None:
    """Reduce the list_accounts tool result."""
    if not isinstance(payload, dict):
        return None
    rows = [item for item in payload.get("accounts") or [] if isinstance(item, dict)]
    accounts: list[dict[str, Any]] = []
    by_currency: dict[str, float] = {}
    for item in rows:
        balance = _num(item.get("balance"))
        currency = item.get("currencyCode")
        accounts.append(
            {
                "name": item.get("name"),
                "balance": balance,
                "currency": currency,
                "account_type": item.get("accountType"),
                "in_net_worth": bool(item.get("isInNetWorth")),
                "archived": bool(item.get("isArchived")),
            }
        )
        if currency and balance is not None:
            by_currency[str(currency)] = round(
                by_currency.get(str(currency), 0.0) + balance, 2
            )
    accounts.sort(key=lambda row: row.get("balance") or 0.0, reverse=True)
    return {
        "count": len(accounts),
        "accounts": accounts,
        "by_currency": by_currency,
    }


def summarize_cash_flow(payload: Any) -> dict[str, Any] | None:
    """Reduce the get_cash_flow tool result."""
    if not isinstance(payload, dict):
        return None
    income = _num(payload.get("income"))
    expenses = _num(payload.get("expenses"))
    net = _num(payload.get("net"))
    if income is None and expenses is None and net is None:
        return None
    savings_rate = None
    if income and net is not None and income > 0:
        savings_rate = round(net / income * 100, 1)
    return {
        "income": income,
        "expenses": expenses,
        "net": net,
        "currency": payload.get("currencyCode") or None,
        "from": payload.get("from"),
        "to": payload.get("to"),
        "transaction_count": payload.get("transactionCount"),
        "savings_rate": savings_rate,
    }


def summarize_spending(payload: Any) -> dict[str, Any] | None:
    """Reduce the get_spending_summary tool result."""
    if not isinstance(payload, dict):
        return None
    total = _num(payload.get("totalAmount"))
    if total is None:
        return None
    groups: list[dict[str, Any]] = []
    for group in payload.get("groups") or []:
        if not isinstance(group, dict):
            continue
        groups.append(
            {
                "name": group.get("name"),
                "amount": _num(group.get("amount")),
                "transaction_count": group.get("transactionCount"),
            }
        )
    comparison = payload.get("comparison")
    if not isinstance(comparison, dict):
        comparison = {}
    delta_ratio = comparison.get("deltaPercent")
    delta_percent = None
    if isinstance(delta_ratio, (int, float)) and not isinstance(delta_ratio, bool):
        delta_percent = round(delta_ratio * 100, 1)
    return {
        "total": total,
        "currency": payload.get("currencyCode") or None,
        "from": payload.get("from"),
        "to": payload.get("to"),
        "transaction_count": payload.get("transactionCount"),
        "groups": groups,
        "truncated": bool(payload.get("groupsTruncated")),
        "previous_amount": _num(comparison.get("previousAmount")),
        "delta_amount": _num(comparison.get("deltaAmount")),
        "delta_percent": delta_percent,
        "top_category": groups[0]["name"] if groups else None,
    }


def summarize_budgets(payload: Any) -> dict[str, Any] | None:
    """Reduce the list_budgets tool result."""
    if not isinstance(payload, dict):
        return None
    rows = [item for item in payload.get("budgets") or [] if isinstance(item, dict)]
    budgets: dict[str, dict[str, Any]] = {}
    total_limit = total_spent = total_remaining = 0.0
    over_budget: list[str] = []
    for item in rows:
        limit = _num(item.get("limit"))
        spent = _num(item.get("spent"))
        remaining = _num(item.get("remaining"))
        key = str(item.get("id") or item.get("name") or "")
        if not key:
            continue
        name = item.get("name") or key
        is_over = limit is not None and spent is not None and spent > limit
        budgets[key] = {
            "name": name,
            "limit": limit,
            "spent": spent,
            "remaining": remaining,
            "daily_budget": _num(item.get("dailyBudget")),
            "currency": item.get("currencyCode") or None,
            "status": item.get("status"),
            "kind": item.get("budgetKind"),
            "over_budget": is_over,
        }
        if limit is not None:
            total_limit += limit
        if spent is not None:
            total_spent += spent
        if remaining is not None:
            total_remaining += remaining
        if is_over:
            over_budget.append(str(name))
    return {
        "count": len(budgets),
        "budgets": budgets,
        "total_limit": round(total_limit, 2),
        "total_spent": round(total_spent, 2),
        "total_remaining": round(total_remaining, 2),
        "over_budget": over_budget,
        "over_budget_count": len(over_budget),
    }


def _currency_totals(raw: Any) -> dict[str, float]:
    """Normalise totalsByCurrency (list of objects or mapping) to {code: amount}."""
    totals: dict[str, float] = {}
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            code = item.get("currencyCode") or item.get("currency") or item.get("code")
            amount = _num(item.get("amount") if item.get("amount") is not None else item.get("total"))
            if code and amount is not None:
                totals[str(code)] = round(totals.get(str(code), 0.0) + amount, 2)
    elif isinstance(raw, dict):
        for code, value in raw.items():
            if isinstance(value, dict):
                amount = _num(value.get("amount") if value.get("amount") is not None else value.get("total"))
            else:
                amount = _num(value)
            if amount is not None:
                totals[str(code)] = round(totals.get(str(code), 0.0) + amount, 2)
    return totals


def summarize_bills(payload: Any, currency: str | None = None) -> dict[str, Any] | None:
    """Reduce the get_upcoming_bills tool result."""
    if not isinstance(payload, dict):
        return None
    occurrences = payload.get("occurrences")
    totals = _currency_totals(payload.get("totalsByCurrency"))
    total = totals.get(currency) if currency else None
    if total is None and len(totals) == 1:
        total = next(iter(totals.values()))
    return {
        "count": len(occurrences) if isinstance(occurrences, list) else None,
        "total": total,
        "totals": totals,
        "currency": currency or (next(iter(totals)) if len(totals) == 1 else None),
        "within_days": payload.get("withinDays"),
        "from": payload.get("from"),
        "to": payload.get("to"),
        "truncated": bool(payload.get("truncated")),
    }


def summarize_subscriptions(payload: Any) -> dict[str, Any] | None:
    """Reduce the list_subscriptions tool result."""
    if not isinstance(payload, dict):
        return None
    summary = payload.get("summary")
    if not isinstance(summary, dict):
        summary = {}
    items = payload.get("items")
    return {
        "active_count": summary.get("activeCount"),
        "upcoming_30d_total": _num(summary.get("upcoming30DaysTotal")),
        "upcoming_30d_count": summary.get("upcoming30DaysCount"),
        "currency": summary.get("currencyCode") or None,
        "item_count": len(items) if isinstance(items, list) else 0,
        "excluded": [
            name
            for name in (
                _name_of(item) for item in summary.get("excludedFromTotal") or []
            )
            if name
        ],
    }


def summarize_goals(payload: Any) -> dict[str, Any] | None:
    """Reduce the list_goals tool result."""
    if not isinstance(payload, dict):
        return None
    goals = payload.get("goals")
    return {"count": len(goals) if isinstance(goals, list) else 0}


def summarize_latest_transaction(payload: Any) -> dict[str, Any] | None:
    """Reduce a search_transactions result to the newest transaction."""
    if not isinstance(payload, dict):
        return None
    matches = [item for item in payload.get("matches") or [] if isinstance(item, dict)]
    if not matches:
        return None
    newest = max(matches, key=lambda item: str(item.get("transactionDate") or ""))
    return {
        "date": newest.get("transactionDate"),
        "description": newest.get("transactionDescription"),
        "amount": _num(newest.get("amount")),
        "currency": newest.get("appCurrencyCode") or newest.get("currencyCode"),
        "account": newest.get("accountName"),
        "category": newest.get("categoryName"),
        "is_expense": newest.get("isExpense"),
        "total_matches": payload.get("totalMatches"),
    }
