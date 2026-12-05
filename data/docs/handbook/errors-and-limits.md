# Errors, limits and what to do

Sample merchant handbook written for this demo. PayPal error names as returned by the API or the mock.

## Errors the assistant fixes by itself
| Error | Cause | Fix |
|---|---|---|
| INVALID_DATE_RANGE | Transaction search over more than 31 days | Split the period into 31-day windows |
| MISSING_REQUIRED_PARAMETER | A required field was not sent | Add the field from the user's request, or ask |
| INVALID_PARAMETER_SYNTAX | A date without seconds or time zone | Send ISO 8601 with seconds, for example 2026-11-01T00:00:00-0000 |
| RATE_LIMIT_REACHED (429) | Too many calls | Wait and retry, at most three times, with the same PayPal-Request-Id |

## Errors that need a person
| Error | Meaning | Next step |
|---|---|---|
| INVOICE_ALREADY_SENT | The invoice went out before | Offer a reminder |
| REFUND_AMOUNT_EXCEEDED | Refund larger than what is left of the capture | Show the remaining refundable amount |
| INSTRUMENT_DECLINED | The buyer's card or bank refused | Ask the buyer for another payment method |
| RESOURCE_NOT_FOUND | Wrong id, or an id from another account | Check the id with the user |

## Transaction search timing
New transactions can take up to three hours to appear in transaction search. A total for "today" may be incomplete; say so.
