An invoice starts as a DRAFT; it must be sent before it can be reminded, paid or cancelled.
# Invoicing skill
- `invoices.create` makes a DRAFT. Nothing reaches the customer until `invoices.send`.
- `invoices.remind` only works on an invoice that was already sent (status SENT, PARTIALLY_PAID or UNPAID).
- `invoices.cancel` is for a sent invoice and notifies the payer; `invoices.delete` removes a draft for good.
- Minimum create body: `detail.currency_code`, one item in `items[]` with `name`, `quantity`, `unit_amount`, and `primary_recipients[0].billing_info.email_address` to send by email.
- Amounts are strings with two decimals: "50.00". Currency comes from the account default unless the user names one.
- `search-invoices` filters by recipient email, status and dates; `list` just pages through everything.
