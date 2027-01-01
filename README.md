# MoneyCoach for Home Assistant

A custom integration that exposes your [MoneyCoach](https://moneycoach.ai) data as
Home Assistant sensors. It talks to a small **MoneyCoach MCP gateway**: a local HTTP
endpoint (Streamable HTTP, JSON-RPC 2.0) that forwards read-only requests to the
MoneyCoach app on your Mac.

```
Home Assistant  ──HTTP──►  MoneyCoach MCP gateway  ──stdio──►  MoneyCoach app
```

The gateway is expected to require a bearer token on every request and to answer
`POST /mcp` with JSON-RPC 2.0 (`tools/call`). This integration never writes to
MoneyCoach; it only reads.

## Installation

1. HACS → Integrations → ⋮ → **Custom repositories** → add this repository as
   *Integration*.
2. Install **MoneyCoach**.
3. Settings → Devices & services → **Add integration** → **MoneyCoach**.
4. Enter the gateway base URL (e.g. `http://192.168.1.10:2031`; the integration
   appends `/mcp`) and the gateway bearer token.

Requires Home Assistant 2024.6.0 or newer.

The MoneyCoach app has to be running and able to reach your bank sync for the
numbers to be fresh; the integration shows the newest transaction date as a
sensor so you can see how old the data is.

## Options

| Option | Default | Range |
| --- | --- | --- |
| Polling interval (minutes) | 30 | 5 – 1440 |

## Sensors

All monetary sensors use the app currency reported by MoneyCoach (e.g. `EUR`)
as their unit.

| Sensor | What it shows | Details (attributes) |
| --- | --- | --- |
| **Net Worth** | Total net worth across all accounts MoneyCoach includes | `account_count`, `generated_at`, `stale_accounts`, `excluded_accounts`, `accounts` (name, balance, currency, type), `by_currency` |
| **Income This Month** | Income of the current month | `from`, `to`, `income`, `expenses`, `net`, `transaction_count`, `savings_rate`, `last_month` (same fields for the previous month) |
| **Cash Flow This Month** | Income minus expenses of the current month | same as above |
| **Savings Rate** | Net divided by income, in percent (current month) | – |
| **Spending This Month** | Total spending of the current month, grouped by category | `groups` (name, amount, transaction_count), `top_category`, `previous_amount`, `delta_amount`, `delta_percent`, `from`, `to`, `transaction_count`, `groups_truncated` |
| **Budgets Over Limit** | Number of budgets whose spending exceeds the limit | – |
| **Budget: \<name\>** | Remaining amount of one budget (one sensor per budget) | `limit`, `spent`, `remaining`, `daily_budget`, `status`, `kind`, `over_budget` |
| **Upcoming Bills Total** | Sum of bills due within the next 14 days, in the app currency | `count`, `within_days`, `from`, `to`, `totals_by_currency`, `truncated` |
| **Upcoming Bills** | Number of bill due dates within the next 14 days | – |
| **Subscriptions Next 30 Days** | Total of recurring costs due within 30 days | `active_count`, `upcoming_30d_count`, `item_count`, `excluded_from_total` |
| **Active Subscriptions** | Number of active recurring costs | same as above |
| **Goals** | Number of MoneyCoach goals | – |
| **Last Transaction** | Timestamp of the newest transaction (data freshness) | `description`, `amount`, `currency`, `account`, `category`, `is_expense`, `total_matches` |

Budget sensors are created for the budgets present on the first refresh; new
budgets show up after the integration is reloaded.

## Gateway contract

The integration calls these MCP tools on the gateway:

| Tool | Arguments used | Used for |
| --- | --- | --- |
| `get_net_worth` | – | Net Worth (required — its failure marks the update failed) |
| `list_accounts` | – | Account breakdown on Net Worth |
| `get_cash_flow` | `{"period": "this_month"}` / `{"period": "last_month"}` | Income, Cash Flow, Savings Rate |
| `get_spending_summary` | `{"period": "this_month", "groupBy": "category", "compareToPreviousPeriod": true}` | Spending + category breakdown + previous month |
| `list_budgets` | – | Budgets Over Limit + per-budget sensors |
| `get_upcoming_bills` | `{"withinDays": 14}` | Upcoming Bills Total / Count |
| `list_subscriptions` | – | Subscriptions sensors |
| `list_goals` | – | Goals |
| `search_transactions` | `{"limit": 1}` | Last Transaction |

Answers are read from the JSON-RPC `result.structuredContent` object (falling
back to the JSON payload in `result.content[0].text`).

## Notes

- Monetary sensors have `device_class: monetary` and `state_class: total`; the
  unit is read from the currency reported for that tool result.
- **Net Worth** is required: if the gateway or the MoneyCoach app is unreachable
  the coordinator marks the update failed and all sensors become unavailable.
  The other sections degrade individually when one tool fails.
- **Last Transaction** is the freshness check: a stale timestamp means the
  MoneyCoach app has not synced with the bank recently, not that the gateway is
  broken.
- The daily amounts reset at the start of each month/day in the MoneyCoach data;
  that is why all monetary sensors use `state_class: total` (no long-term
  statistics jumps from a `total_increasing` counter).
