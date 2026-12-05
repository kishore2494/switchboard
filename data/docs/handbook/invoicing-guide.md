# Acme Store invoicing guide

Sample merchant handbook written for this demo. Not PayPal policy.

## Life of an invoice
An invoice is created as a DRAFT. Sending it emails the customer and moves it to SENT. It then becomes PAID, PARTIALLY_PAID, UNPAID (past due) or CANCELLED.

## Rules
- Only a sent invoice can be reminded. Reminding a draft fails with INVALID_INVOICE_STATUS.
- A sent invoice cannot be sent again: PayPal answers INVOICE_ALREADY_SENT. Use a reminder instead.
- Only drafts can be deleted (CANNOT_DELETE_INVOICE otherwise). A sent invoice is cancelled, which notifies the customer.
- An invoice needs a recipient email before it can be sent (RECIPIENT_REQUIRED).
- Default currency is USD. Use another currency only when the customer asks.

## Cash and bank payments
When a customer pays outside PayPal, record the payment against the invoice so it shows as PAID. This does not move money, but it changes the books, so it needs approval.
