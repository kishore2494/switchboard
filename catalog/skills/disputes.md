disputes.list filters by state, dates and transaction id, never by buyer; buyer details are only in disputes.get.
# Disputes skill
- Open states to check: `OPEN_INQUIRIES` and `REQUIRED_ACTION` (also `UNDER_PAYPAL_REVIEW` when asked about "anything open").
- To find a buyer's disputes: list open disputes, `disputes.get` each, and match `disputed_transactions[].buyer` (name, email) or the merchant's `custom` field.
- `accept-claim` refunds the buyer and closes the case in their favour: it cannot be undone (R4).
- `provide-evidence` and `send-message` reach the buyer or PayPal (R2). `make-offer` and `accept-offer` move money (R3).
