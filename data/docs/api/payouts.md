# PayPal Payouts API reference

Generated from PayPal's public OpenAPI specification `payments_payouts_batch_v1.json`. 4 operations.

## payouts.post: Create batch payout

`POST /v1/payments/payouts`

Creates a batch payout. In the JSON request body, pass a `sender_batch_header` and an `items` array. The `sender_batch_header` defines how to handle the payout. The `items` array defines the payout items. You can make payouts to one or more recipients. Notes: PayPal does not process duplicate payouts. If you specify a sender_batch_id that was used in the last 30 days, the API rejects the request with an error message that shows the duplicate sender_batch_id and includes a HATEOAS link to the original payout with the same sender_batch_id . If you receive an HTTP 5 nn status code, you can safely

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `PayPal-Request-Id` | header | no | The server stores keys for 30 days. |

### Request body

- `sender_batch_header` (required): The sender-provided payout header for a payout request.
- `items` (required): An array of individual payout items.

## payouts.get: Show payout batch details

`GET /v1/payments/payouts/{id}`

Shows the latest status of a batch payout. Includes the transaction status and other data for individual payout items.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the payout for which to show details. |
| `fields` | query | no | Shows details for only the specified fields. |
| `page` | query | no | A non-zero integer representing the page of the results. |
| `page_size` | query | no | The maximum number of results to return at one time. Value is a non-negative, non-zero integer. If the user chooses pagination, the maximum page is `1000`. |
| `total_required` | query | no | Indicates whether to show the total items and total pages count in the response. |

## payouts-item.get: Show payout item details

`GET /v1/payments/payouts-item/{payout_item_id}`

Shows details for a payout item, by ID. A payout_item_id helps you identify denied payments. If a payment is denied, you can use the payout_item_id to identify the payment even if it lacks a transaction_id .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `payout_item_id` | path | yes | The ID of the payout item to cancel. |

## payouts-item.cancel: Cancel unclaimed payout item

`POST /v1/payments/payouts-item/{payout_item_id}/cancel`

Cancels an unclaimed payout item, by ID. If no one claims the unclaimed item within 30 days, the API automatically returns the funds to the sender. Use this call to cancel the unclaimed item before the automatic 30-day refund. You can cancel payout items with a transaction_status of UNCLAIMED .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `payout_item_id` | path | yes | The ID of the payout item to cancel. |
