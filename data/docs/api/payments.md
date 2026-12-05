# PayPal Payments API reference

Generated from PayPal's public OpenAPI specification `payments_payment_v2.json`. 8 operations.

## authorizations.get: Show details for authorized payment

`GET /v2/payments/authorizations/{authorization_id}`

Shows details for an authorized payment, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `authorization_id` | path | yes | The ID of the authorized payment for which to show details. |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |

## authorizations.capture: Capture authorized payment

`POST /v2/payments/authorizations/{authorization_id}/capture`

Captures an authorized payment, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `authorization_id` | path | yes | The PayPal-generated ID for the authorized payment to capture. |
| `PayPal-Request-Id` | header | no | A unique ID identifying the request header for idempotency purposes. |
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |

## authorizations.reauthorize: Reauthorize authorized payment

`POST /v2/payments/authorizations/{authorization_id}/reauthorize`

Reauthorizes an authorized PayPal account payment, by ID. To ensure that funds are still available, reauthorize a payment after its initial three-day honor period expires. Within the 29-day authorization period, you can issue multiple re-authorizations after the honor period expires. If 30 days have transpired since the date of the original authorization, you must create an authorized payment instead of reauthorizing the original authorized payment. A reauthorized payment itself has a new honor period of three days. You can reauthorize an authorized payment from 4 to 29 days after the 3-day ho

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `authorization_id` | path | yes | The PayPal-generated ID for the authorized payment to reauthorize. |
| `PayPal-Request-Id` | header | no | A unique ID identifying the request header for idempotency purposes. |
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |

### Request body

- `amount`: 

## authorizations.void: Void authorized payment

`POST /v2/payments/authorizations/{authorization_id}/void`

Voids, or cancels, an authorized payment, by ID. You cannot void an authorized payment that has been fully captured.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `authorization_id` | path | yes | The PayPal-generated ID for the authorized payment to void. |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |
| `PayPal-Request-Id` | header | no | A unique ID identifying the request header for idempotency purposes. |
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |

## captures.get: Show captured payment details

`GET /v2/payments/captures/{capture_id}`

Shows details for a captured payment, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `capture_id` | path | yes | The PayPal-generated ID for the captured payment for which to show details. |

## captures.refund: Refund captured payment

`POST /v2/payments/captures/{capture_id}/refund`

Refunds a captured payment, by ID. For a full refund, include an empty payload in the JSON request body. For a partial refund, include an amount object in the JSON request body.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `capture_id` | path | yes | The PayPal-generated ID for the captured payment to refund. |
| `PayPal-Request-Id` | header | no | A unique ID identifying the request header for idempotency purposes. |
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |

### Request body

- `amount`: 
- `custom_id`: The API caller-provided external ID. Used to reconcile API caller-initiated transactions with PayPal transactions. Appears in transaction and settlement reports. The pattern is defined by an external 
- `invoice_id`: The API caller-provided external invoice ID for this order. The pattern is defined by an external party and supports Unicode.
- `note_to_payer`: The reason for the refund. Appears in both the payer's transaction history and the emails that the payer receives. The pattern is defined by an external party and supports Unicode.
- `payment_instruction`: 

## find.eligible.methods: Find a list of eligible payment methods.

`POST /v2/payments/find-eligible-methods`

Get a list of eligible payment methods based on the input parameters provided.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |
| `User-Agent` | header | no | A characteristic string that lets servers and network peers identify the application, operating system, vendor, and/or version of the requesting user agent. API calls made by PayPal SDKs SHOULD be identified using this r |
| `PayPal-Client-Metadata-Id` | header | no | A GUID value originating from Fraudnet and Dyson passed from external API clients via HTTP header. The value is used by Risk decisions to correlate calls which, in turn, might result in lower decline rates.. |

### Request body

- `customer`: Customer who is making a purchase from the merchant/partner.
- `purchase_units`: Array of purchase units.
- `preferences`: Preferences of merchant/partner consuming the API.

## refunds.get: Show refund details

`GET /v2/payments/refunds/{refund_id}`

Shows details for a refund, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `refund_id` | path | yes | The PayPal-generated ID for the refund for which to show details. |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |
