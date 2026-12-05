# Acme Store month-end close

Sample merchant handbook written for this demo. Not PayPal policy and not accounting advice.

## Sales figures for the month
- Monthly sales volume is the sum of completed sales (transaction status S, positive amount) whose initiation date falls in the month, in the store's time zone.
- Refunds are never netted into sales volume. Report refunds as a separate line, with their count, in each currency.
- Each currency is reported on its own line. Do not convert EUR or GBP sales into USD in the sales report; finance converts at the month-end rate in the ledger.
- Pending (status P) and denied (status D) transactions are excluded from sales volume and listed in the exceptions section.

## Fees
- PayPal fees are recorded as an expense, not deducted from sales volume. The fee for each sale is in the transaction's fee amount.
- When a sale is refunded, the original fee is not returned, so the fee stays in that month's expenses.

## Cut-off and timing
- The books for a month close on the third working day of the next month.
- New transactions can take up to three hours to appear in transaction search, so the close report is pulled after 06:00 on the first day of the next month, never at midnight.
- Transaction search covers at most 31 days per request. A calendar month fits in one request; a quarter needs three.

## Reconciliation
- Reconcile the month's completed sales minus refunds minus fees against the change in PayPal balance plus payouts to the bank.
- A difference above 1.00 USD (or the same amount in another currency) is investigated before sign-off.
- Open disputes at month end are listed with their amounts; the disputed amount is not removed from sales until the dispute is lost.

## Sign-off
- The operator who prepares the report cannot approve it.
- The finance lead signs off the close. A close with an unexplained difference or an open dispute above 500 USD also needs the owner's sign-off.
