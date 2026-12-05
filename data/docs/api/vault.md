# PayPal Vault API reference

Generated from PayPal's public OpenAPI specification `vault_payment_tokens_v3.json`. 6 operations.

## customer.payment-tokens.get: List all payment tokens

`GET /v3/vault/payment-tokens`

Returns all payment tokens for a customer.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `customer_id` | query | yes | A unique identifier representing a specific customer in merchant's/partner's system or records. |
| `page_size` | query | no | A non-negative, non-zero integer indicating the maximum number of results to return at one time. |
| `page` | query | no | A non-negative, non-zero integer representing the page of the results. |
| `total_required` | query | no | A boolean indicating total number of items (total_items) and pages (total_pages) are expected to be returned in the response. |

## payment-tokens.create: Create payment token for a given payment source

`POST /v3/vault/payment-tokens`

Creates a Payment Token from the given payment source and adds it to the Vault of the associated customer.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `PayPal-Request-Id` | header | no | The server stores keys for 3 hours. |

### Request body

- `customer`: This object defines a customer in your system. Use it to manage customer profiles, save payment methods and contact details.
- `payment_source` (required): The payment method to vault with the instrument details.

## payment-tokens.get: Retrieve a payment token

`GET /v3/vault/payment-tokens/{id}`

Returns a readable representation of vaulted payment source associated with the payment token id.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | ID of the setup token. |

## payment-tokens.delete: Delete payment token

`DELETE /v3/vault/payment-tokens/{id}`

Delete the payment token associated with the payment token id.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | ID of the setup token. |

## setup-tokens.create: Create a setup token

`POST /v3/vault/setup-tokens`

Creates a Setup Token from the given payment source and adds it to the Vault of the associated customer.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `PayPal-Request-Id` | header | no | The server stores keys for 3 hours. |

### Request body

- `customer`: This object defines a customer in your system. Use it to manage customer profiles, save payment methods and contact details.
- `payment_source` (required): The payment method to vault with the instrument details.

## setup-tokens.get: Retrieve a setup token

`GET /v3/vault/setup-tokens/{id}`

Returns a readable representation of temporarily vaulted payment source associated with the setup token id.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | ID of the setup token. |
