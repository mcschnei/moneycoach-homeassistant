"""Sensor platform for MoneyCoach."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import MoneyCoachConfigEntry
from .const import DEFAULT_NAME, DOMAIN
from .coordinator import MoneyCoachCoordinator

SECTION_NET_WORTH = "net_worth"
SECTION_ACCOUNTS = "accounts"
SECTION_CASH_FLOW = "cash_flow_month"
SECTION_CASH_FLOW_LAST = "cash_flow_last_month"
SECTION_SPENDING = "spending_month"
SECTION_BUDGETS = "budgets"
SECTION_BILLS = "bills"
SECTION_SUBSCRIPTIONS = "subscriptions"
SECTION_GOALS = "goals"
SECTION_LATEST_TX = "latest_transaction"


def _to_number(value: Any) -> float | int | None:
    """Coerce an API value to a number, or None if missing/invalid."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else round(number, 2)


def _to_timestamp(value: Any) -> datetime | None:
    """Parse an ISO datetime string into a timezone-aware datetime."""
    if not value:
        return None
    parsed = dt_util.parse_datetime(str(value))
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.UTC)
    return parsed


@dataclass(frozen=True, kw_only=True)
class MoneyCoachSensorDescription(SensorEntityDescription):
    """Describes a MoneyCoach sensor."""

    section: str
    value_fn: Callable[[dict[str, Any]], Any]
    attrs_fn: Callable[[dict[str, Any]], dict[str, Any] | None] | None = None
    # When set, the sensor's unit is read from that section's "currency" field.
    currency_section: str | None = None


def _section_value(section: str, key: str) -> Callable[[dict[str, Any]], Any]:
    """Build a value function reading a numeric field from a section."""
    return lambda data: _to_number((data.get(section) or {}).get(key))


def _net_worth_attrs(data: dict[str, Any]) -> dict[str, Any] | None:
    """Expose the account breakdown and freshness of the net worth figure."""
    section = data.get(SECTION_NET_WORTH)
    if not isinstance(section, dict):
        return None
    attrs: dict[str, Any] = {
        "account_count": section.get("account_count"),
        "generated_at": section.get("generated_at"),
        "stale_accounts": section.get("stale_accounts") or [],
        "excluded_accounts": section.get("excluded_accounts") or [],
    }
    accounts = data.get(SECTION_ACCOUNTS)
    if isinstance(accounts, dict):
        attrs["accounts"] = accounts.get("accounts") or []
        attrs["by_currency"] = accounts.get("by_currency") or {}
    return attrs


def _cash_flow_attrs(data: dict[str, Any]) -> dict[str, Any] | None:
    """Expose period bounds and last month's cash flow."""
    section = data.get(SECTION_CASH_FLOW)
    if not isinstance(section, dict):
        return None
    last = data.get(SECTION_CASH_FLOW_LAST)
    attrs: dict[str, Any] = {
        "from": section.get("from"),
        "to": section.get("to"),
        "income": section.get("income"),
        "expenses": section.get("expenses"),
        "net": section.get("net"),
        "transaction_count": section.get("transaction_count"),
        "savings_rate": section.get("savings_rate"),
    }
    if isinstance(last, dict):
        attrs["last_month"] = {
            key: last.get(key)
            for key in (
                "from",
                "to",
                "income",
                "expenses",
                "net",
                "transaction_count",
                "savings_rate",
            )
        }
    return attrs


def _spending_attrs(data: dict[str, Any]) -> dict[str, Any] | None:
    """Expose the category breakdown and the previous-period comparison."""
    section = data.get(SECTION_SPENDING)
    if not isinstance(section, dict):
        return None
    return {
        "from": section.get("from"),
        "to": section.get("to"),
        "transaction_count": section.get("transaction_count"),
        "top_category": section.get("top_category"),
        "previous_amount": section.get("previous_amount"),
        "delta_amount": section.get("delta_amount"),
        "delta_percent": section.get("delta_percent"),
        "groups_truncated": section.get("truncated"),
        "groups": section.get("groups") or [],
    }


def _bills_attrs(data: dict[str, Any]) -> dict[str, Any] | None:
    """Expose upcoming-bill details."""
    section = data.get(SECTION_BILLS)
    if not isinstance(section, dict):
        return None
    return {
        "count": section.get("count"),
        "within_days": section.get("within_days"),
        "from": section.get("from"),
        "to": section.get("to"),
        "totals_by_currency": section.get("totals") or {},
        "truncated": section.get("truncated"),
    }


def _subscriptions_attrs(data: dict[str, Any]) -> dict[str, Any] | None:
    """Expose the recurring-cost summary."""
    section = data.get(SECTION_SUBSCRIPTIONS)
    if not isinstance(section, dict):
        return None
    return {
        "active_count": section.get("active_count"),
        "upcoming_30d_count": section.get("upcoming_30d_count"),
        "item_count": section.get("item_count"),
        "excluded_from_total": section.get("excluded") or [],
    }


def _transaction_attrs(data: dict[str, Any]) -> dict[str, Any] | None:
    """Expose the newest transaction (freshness of the MoneyCoach data)."""
    section = data.get(SECTION_LATEST_TX)
    if not isinstance(section, dict):
        return None
    return {
        "description": section.get("description"),
        "amount": section.get("amount"),
        "currency": section.get("currency"),
        "account": section.get("account"),
        "category": section.get("category"),
        "is_expense": section.get("is_expense"),
        "total_matches": section.get("total_matches"),
    }


SENSORS: tuple[MoneyCoachSensorDescription, ...] = (
    # --- Net worth (required section) ---
    MoneyCoachSensorDescription(
        key="net_worth",
        translation_key="net_worth",
        name="Net Worth",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        icon="mdi:cash-multiple",
        suggested_display_precision=2,
        section=SECTION_NET_WORTH,
        currency_section=SECTION_NET_WORTH,
        value_fn=_section_value(SECTION_NET_WORTH, "amount"),
        attrs_fn=_net_worth_attrs,
    ),
    # --- Cash flow (this month) ---
    MoneyCoachSensorDescription(
        key="cash_flow_income",
        translation_key="cash_flow_income",
        name="Income This Month",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        icon="mdi:arrow-down-bold-circle-outline",
        suggested_display_precision=2,
        section=SECTION_CASH_FLOW,
        currency_section=SECTION_CASH_FLOW,
        value_fn=_section_value(SECTION_CASH_FLOW, "income"),
        attrs_fn=_cash_flow_attrs,
    ),
    MoneyCoachSensorDescription(
        key="cash_flow_net",
        translation_key="cash_flow_net",
        name="Cash Flow This Month",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        icon="mdi:scale-balance",
        suggested_display_precision=2,
        section=SECTION_CASH_FLOW,
        currency_section=SECTION_CASH_FLOW,
        value_fn=_section_value(SECTION_CASH_FLOW, "net"),
        attrs_fn=_cash_flow_attrs,
    ),
    MoneyCoachSensorDescription(
        key="savings_rate",
        translation_key="savings_rate",
        name="Savings Rate",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:percent",
        suggested_display_precision=1,
        section=SECTION_CASH_FLOW,
        value_fn=_section_value(SECTION_CASH_FLOW, "savings_rate"),
    ),
    # --- Spending (this month, by category) ---
    MoneyCoachSensorDescription(
        key="spending",
        translation_key="spending",
        name="Spending This Month",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        icon="mdi:cart-outline",
        suggested_display_precision=2,
        section=SECTION_SPENDING,
        currency_section=SECTION_SPENDING,
        value_fn=_section_value(SECTION_SPENDING, "total"),
        attrs_fn=_spending_attrs,
    ),
    # --- Budgets (summary sensors; per-budget sensors are added dynamically) ---
    MoneyCoachSensorDescription(
        key="budgets_over",
        translation_key="budgets_over",
        name="Budgets Over Limit",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:alert-circle-outline",
        section=SECTION_BUDGETS,
        value_fn=_section_value(SECTION_BUDGETS, "over_budget_count"),
    ),
    # --- Upcoming bills ---
    MoneyCoachSensorDescription(
        key="upcoming_bills_total",
        translation_key="upcoming_bills_total",
        name="Upcoming Bills Total",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        icon="mdi:calendar-alert",
        suggested_display_precision=2,
        section=SECTION_BILLS,
        currency_section=SECTION_BILLS,
        value_fn=_section_value(SECTION_BILLS, "total"),
        attrs_fn=_bills_attrs,
    ),
    MoneyCoachSensorDescription(
        key="upcoming_bills_count",
        translation_key="upcoming_bills_count",
        name="Upcoming Bills",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:calendar-clock",
        section=SECTION_BILLS,
        value_fn=_section_value(SECTION_BILLS, "count"),
    ),
    # --- Subscriptions / recurring costs ---
    MoneyCoachSensorDescription(
        key="subscriptions_upcoming_30d",
        translation_key="subscriptions_upcoming_30d",
        name="Subscriptions Next 30 Days",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        icon="mdi:calendar-month-outline",
        suggested_display_precision=2,
        section=SECTION_SUBSCRIPTIONS,
        currency_section=SECTION_SUBSCRIPTIONS,
        value_fn=_section_value(SECTION_SUBSCRIPTIONS, "upcoming_30d_total"),
        attrs_fn=_subscriptions_attrs,
    ),
    MoneyCoachSensorDescription(
        key="subscriptions_active",
        translation_key="subscriptions_active",
        name="Active Subscriptions",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:repeat",
        section=SECTION_SUBSCRIPTIONS,
        value_fn=_section_value(SECTION_SUBSCRIPTIONS, "active_count"),
        attrs_fn=_subscriptions_attrs,
    ),
    # --- Goals ---
    MoneyCoachSensorDescription(
        key="goals_count",
        translation_key="goals_count",
        name="Goals",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:flag-outline",
        section=SECTION_GOALS,
        value_fn=_section_value(SECTION_GOALS, "count"),
    ),
    # --- Data freshness: newest transaction ---
    MoneyCoachSensorDescription(
        key="last_transaction",
        translation_key="last_transaction",
        name="Last Transaction",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:receipt-text-clock-outline",
        section=SECTION_LATEST_TX,
        value_fn=lambda data: _to_timestamp(
            (data.get(SECTION_LATEST_TX) or {}).get("date")
        ),
        attrs_fn=_transaction_attrs,
    ),
)


def _device_info(entry: MoneyCoachConfigEntry) -> DeviceInfo:
    """Shared device info for all entities of the entry."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=DEFAULT_NAME,
        manufacturer="MoneyCoach",
        model="Mac app gateway",
        configuration_url=entry.data.get("url"),
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MoneyCoachConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MoneyCoach sensors from a config entry."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        MoneyCoachSensor(coordinator, entry, description)
        for description in SENSORS
    ]

    # One sensor per budget discovered on the first refresh.
    budgets = ((coordinator.data or {}).get(SECTION_BUDGETS) or {}).get(
        "budgets"
    ) or {}
    for budget_id, info in budgets.items():
        entities.append(
            MoneyCoachBudgetSensor(coordinator, entry, budget_id, info)
        )

    async_add_entities(entities)


class MoneyCoachSensor(
    CoordinatorEntity[MoneyCoachCoordinator], SensorEntity
):
    """A single MoneyCoach sensor."""

    entity_description: MoneyCoachSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: MoneyCoachCoordinator,
        entry: MoneyCoachConfigEntry,
        description: MoneyCoachSensorDescription,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = _device_info(entry)

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the unit; monetary sensors read their currency from data."""
        section_key = self.entity_description.currency_section
        if section_key:
            data = self.coordinator.data
            if isinstance(data, dict):
                section = data.get(section_key)
                if isinstance(section, dict) and section.get("currency"):
                    return str(section["currency"])
        return self.entity_description.native_unit_of_measurement

    @property
    def native_value(self) -> float | int | datetime | None:
        """Return the current value of the sensor."""
        if not isinstance(self.coordinator.data, dict):
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the optional detail attributes for this sensor."""
        attrs_fn = self.entity_description.attrs_fn
        if attrs_fn is None or not isinstance(self.coordinator.data, dict):
            return None
        return attrs_fn(self.coordinator.data)

    @property
    def available(self) -> bool:
        """Return True only if the relevant data section is present."""
        if not super().available or not isinstance(self.coordinator.data, dict):
            return False
        section = self.coordinator.data.get(self.entity_description.section)
        return isinstance(section, dict)


class MoneyCoachBudgetSensor(
    CoordinatorEntity[MoneyCoachCoordinator], SensorEntity
):
    """A sensor for one MoneyCoach budget (remaining amount)."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_icon = "mdi:wallet-bifold"
    _attr_suggested_display_precision = 2

    def __init__(
        self,
        coordinator: MoneyCoachCoordinator,
        entry: MoneyCoachConfigEntry,
        budget_id: str,
        info: dict[str, Any],
    ) -> None:
        """Initialise the budget sensor."""
        super().__init__(coordinator)
        self._budget_id = budget_id
        self._attr_unique_id = f"{entry.entry_id}_budget_{budget_id}"
        self._attr_name = info.get("name") or budget_id
        if info.get("currency"):
            self._attr_native_unit_of_measurement = str(info["currency"])
        self._attr_device_info = _device_info(entry)

    def _entry(self) -> dict[str, Any] | None:
        """Return this budget's current summary, if present."""
        if not isinstance(self.coordinator.data, dict):
            return None
        section = self.coordinator.data.get(SECTION_BUDGETS)
        if not isinstance(section, dict):
            return None
        return (section.get("budgets") or {}).get(self._budget_id)

    @property
    def native_value(self) -> float | int | None:
        """Return the remaining budget amount."""
        entry = self._entry()
        if entry is None:
            return None
        return _to_number(entry.get("remaining"))

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return limit, spent and daily budget details."""
        entry = self._entry()
        if entry is None:
            return None
        return {
            "limit": entry.get("limit"),
            "spent": entry.get("spent"),
            "remaining": entry.get("remaining"),
            "daily_budget": entry.get("daily_budget"),
            "status": entry.get("status"),
            "kind": entry.get("kind"),
            "over_budget": entry.get("over_budget"),
        }

    @property
    def available(self) -> bool:
        """Return True if this budget still has data."""
        return super().available and self._entry() is not None
