# Acme Store disputes playbook

Sample merchant handbook written for this demo. Not PayPal policy.

## Dispute states
| State | Meaning | What we do |
|---|---|---|
| OPEN_INQUIRIES | The buyer and seller can still talk it through | Reply within 3 days with tracking or an offer |
| REQUIRED_ACTION | PayPal is waiting for the seller | Respond before `seller_response_due_date` |
| UNDER_PAYPAL_REVIEW | PayPal is deciding | Wait; send extra evidence only if asked |
| RESOLVED | Closed | Nothing; note the outcome |

## Finding a customer's disputes
The list call cannot filter by buyer. List the open disputes, fetch each one, and match the buyer name, email or our own customer reference (stored in the `custom` field at checkout, for example `user_123`).

## Item not received
Send the tracking number with `provide-evidence`. If there is no tracking, offer a refund with `make-offer` rather than letting it escalate.

## Item not as described
Ask for photos with `send-message` first. Accepting the claim (`accept-claim`) refunds the buyer in full and closes the case: it cannot be undone.

## Deadlines
Missing `seller_response_due_date` means PayPal decides for the buyer. The assistant lists disputes with a due date in the next 3 days first.
