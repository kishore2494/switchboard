# Acme Store refunds policy

Sample merchant handbook written for this demo. Not PayPal policy.

## Who can approve a refund
- Refunds up to 500 USD can be approved by any operator in the assistant. The assistant shows an approval card and waits.
- Refunds above 500 USD need the finance lead. The assistant blocks them rather than asking.
- Every refund is recorded in the audit ledger with the approver's name.

## Full and partial refunds
- A refund without an amount returns the full captured payment.
- Partial refunds are allowed until the captured amount is used up. The original PayPal fee is not returned to the merchant.
- Refunds need the capture id. For a sale found through transaction search, the transaction id is the capture id.

## When not to refund
- If the buyer has opened a dispute for the same payment, do not refund directly. Answer the dispute instead (see the disputes playbook): a direct refund plus a lost dispute can pay the buyer twice.
- Payments older than 180 days cannot be refunded through PayPal; arrange a bank transfer.

## Retries
Every refund carries a PayPal-Request-Id header. If a refund call times out, it is retried with the same id, and PayPal returns the first result instead of refunding twice.
