# PayPal Tracking API reference

Generated from PayPal's public OpenAPI specification `shipping_shipment_tracking_v1.json`. 5 operations.

## trackers-batch.post: Add tracking information for multiple PayPal transactions

`POST /v1/shipping/trackers-batch`

Deprecation notice: Adding tracking details for an order through /v1/shipping/trackers-batch is deprecated as its a legacy way of integration. Use the new Orders v2 API to share tracking details with PayPal. Adds tracking information, with or without tracking numbers, for multiple PayPal transactions. Accepts up to 20 tracking IDs. For more information, see Add tracking information with tracking numbers and Add tracking information without tracking numbers .

### Request body

- `trackers`: (nested schema trimmed)
- `links`: (nested schema trimmed)

## trackers-batch.get: List tracking information

`GET /v1/shipping/trackers`

Lists tracking information that meet search criteria. The tracking ID is required but the tracking number is optional.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `transaction_id` | query | yes | Filters the tracking information that appears in the response by a PayPal transaction ID. |
| `tracking_number` | query | no | Filters the tracking information that appears in the response by a tracking number. |
| `account_id` | query | no | Encrypted PayPal Account ID of the buyer or seller. |

## trackers.post: Add tracking information for PayPal transaction

`POST /v1/shipping/trackers`

Adds tracking information for a PayPal transaction.

### Request body

- `trackers`: (nested schema trimmed)
- `links`: (nested schema trimmed)

## trackers.get: Show tracking information

`GET /v1/shipping/trackers/{id}`

Shows tracking information, by tracker ID, for a PayPal transaction.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the tracker in the transaction_id - tracking_number format. |
| `account_id` | query | no | Encrypted PayPal Account ID of the buyer or seller. |

## trackers.put: Update or cancel tracking information for PayPal transaction

`PUT /v1/shipping/trackers/{id}`

Updates or cancels the tracking information for a PayPal transaction, by ID. To cancel tracking information, call this method and set the status to CANCELLED. For more information, see Update or cancel tracking information .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the tracker in the transaction_id - tracking_number format. |

### Request body

- `transaction_id` (required): The PayPal transaction ID.
- `tracking_number`: The tracking number for the shipment. Carrier information, `carrier` is required if tracking_number is provided.
- `tracking_number_type`: The tracking number type.
- `status` (required): The status of the item shipment. For allowed values, see <a href="/docs/tracking/reference/shipping-status/">Shipping Statuses</a>.
- `shipment_date`: The stand-alone date, in [Internet date and time format](https://tools.ietf.org/html/rfc3339#section-5.6). To represent special legal values, such as a date of birth, you should use dates with no asso
- `carrier`: The carrier for the shipment. Carrier information is required when tracking_number is provided. Some carriers have a global version as well as local subsidiaries. The subsidiaries are repeated over ma
- `carrier_name_other`: The name of the carrier for the shipment. Provide this value only if the carrier parameter is OTHER.
- `postage_payment_id`: The postage payment ID.
- `notify_buyer`: If true , sends an email notification to the buyer of the PayPal transaction. The email contains the tracking information that was uploaded through the API.
- `quantity`: The quantity of items shipped.
- `tracking_number_validated`: Indicates whether the carrier validated the tracking number.
- `last_updated_time`: The date and time, in [Internet date and time format](https://tools.ietf.org/html/rfc3339#section-5.6). Seconds are required while fractional seconds are optional.<blockquote><strong>Note:</strong> Th
- `shipment_direction`: To denote whether the shipment is sent forward to the receiver or returned back.
- `shipment_uploader`: To denote which party uploaded the shipment tracking info.
