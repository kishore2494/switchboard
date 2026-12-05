Transaction search covers at most 31 days per call, and new transactions can take up to 3 hours to appear.
# Reporting skill
- `GET /v1/reporting/transactions` needs `start_date` and `end_date` (ISO 8601 with time zone). Longer periods: split into 31-day windows.
- Sales volume = sum of completed (`transaction_status = S`) incoming payments. Refunds and reversals carry negative amounts: report them separately, never net them silently.
- Event codes: T00xx are payments received; T11xx are reversals such as refunds (T1107).
- Always state the date range and the number of transactions a total was computed from.
