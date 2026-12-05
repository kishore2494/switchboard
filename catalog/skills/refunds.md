A refund needs the capture id (a sale's transaction id); every refund carries a PayPal-Request-Id so a retry cannot refund twice.
# Refunds skill
- `captures.refund` with no amount refunds the full capture; with `amount` it is partial. Several partial refunds may follow until the total is used up.
- Refunds move money (R3): approval card, amount limit and idempotency key are mandatory.
- If the capture is older than the refund window, PayPal answers with a business error: explain it, do not retry.
