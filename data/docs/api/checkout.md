# PayPal Checkout API reference

Generated from PayPal's public OpenAPI specification `checkout_orders_v2.json`. 9 operations.

## orders.create: Create order

`POST /v2/checkout/orders`

Creates an order. Merchants and partners can add Level 2 and 3 data to payments to reduce risk and payment processing costs. For more information about processing payments, see checkout or multiparty checkout . Note: For error handling and troubleshooting, see Orders v2 errors .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `PayPal-Request-Id` | header | no | The server stores keys for 6 hours. The API callers can request the times to up to 72 hours by speaking to their Account Manager. It is mandatory for all single-step create order calls (E.g. Create Order Request with pay |
| `PayPal-Partner-Attribution-Id` | header | no | PayPal Partner can send a PayPal-Partner-Attribution-Id request header with the value that they have been assigned by the PayPal Partner program. This value is known as a BN Code. In order to reward such partners (throug |
| `PayPal-Client-Metadata-Id` | header | no | A GUID value originating from Fraudnet and Dyson passed from external API clients via HTTP header. The value is used by Risk decisions to correlate calls which, in turn, might result in lower decline rates.. |
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |

### Request body

- `intent` (required): The intent to either capture payment immediately or authorize a payment for an order after order creation.
- `payer`: 
- `purchase_units` (required): An array of purchase units. Each purchase unit establishes a contract between a payer and the payee. Each purchase unit represents either a full or partial order that the payer intends to purchase fro
- `payment_source`: The payment source definition.
- `application_context`: 

## orders.get: Show order details

`GET /v2/checkout/orders/{id}`

Shows details for an order, by ID. Note: For error handling and troubleshooting, see Orders v2 errors .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the order for which to show details. |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |
| `fields` | query | no | A comma-separated list of fields that should be returned for the order. Valid filter field is `payment_source`. |

## orders.patch: Update order

`PATCH /v2/checkout/orders/{id}`

Updates an order with a `CREATED` or `APPROVED` status. You cannot update an order with the `COMPLETED` status. To make an update, you must provide a `reference_id`. If you omit this value with an order that contains only one purchase unit, PayPal sets the value to `default` which enables you to use the path: \"/purchase_units/@reference_id=='default'/{attribute-or-object}\" . Merchants and partners can add Level 2 and 3 data to payments to reduce risk and payment processing costs. For more information about processing payments, see checkout or multiparty checkout . Note: For error handling an

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the order to update. |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |

## orders.confirm: Confirm the Order

`POST /v2/checkout/orders/{id}/confirm-payment-source`

Payer confirms their intent to pay for the the Order with the given payment source.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `PayPal-Client-Metadata-Id` | header | no | A GUID value originating from Fraudnet and Dyson passed from external API clients via HTTP header. The value is used by Risk decisions to correlate calls which, in turn, might result in lower decline rates.. |
| `id` | path | yes | The ID of the order for which the payer confirms their intent to pay. |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |

### Request body

- `payment_source` (required): The payment source definition.
- `application_context`: Customizes the payer confirmation experience.

## orders.authorize: Authorize payment for order

`POST /v2/checkout/orders/{id}/authorize`

Authorizes payment for an order. To successfully authorize payment for an order, the buyer must first approve the order or a valid payment_source must be provided in the request. A buyer can approve the order upon being redirected to the rel:approve URL that was returned in the HATEOAS links in the create order response. Note: For error handling and troubleshooting, see Orders v2 errors .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `PayPal-Request-Id` | header | no | The server stores keys for 6 hours. The API callers can request the times to up to 72 hours by speaking to their Account Manager. It is mandatory for all single-step create order calls (E.g. Create Order Request with pay |
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |
| `PayPal-Client-Metadata-Id` | header | no | A GUID value originating from Fraudnet and Dyson passed from external API clients via HTTP header. The value is used by Risk decisions to correlate calls which, in turn, might result in lower decline rates.. |
| `id` | path | yes | The ID of the order for which to authorize. |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |

### Request body

- `payment_source`: 

## orders.capture: Capture payment for order

`POST /v2/checkout/orders/{id}/capture`

Captures payment for an order. To successfully capture payment for an order, the buyer must first approve the order or a valid payment_source must be provided in the request. A buyer can approve the order upon being redirected to the rel:approve URL that was returned in the HATEOAS links in the create order response. Note: For error handling and troubleshooting, see Orders v2 errors .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `PayPal-Request-Id` | header | no | The server stores keys for 6 hours. The API callers can request the times to up to 72 hours by speaking to their Account Manager. It is mandatory for all single-step create order calls (E.g. Create Order Request with pay |
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |
| `PayPal-Client-Metadata-Id` | header | no | A GUID value originating from Fraudnet and Dyson passed from external API clients via HTTP header. The value is used by Risk decisions to correlate calls which, in turn, might result in lower decline rates.. |
| `id` | path | yes | The ID of the order for which to capture a payment. |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |

### Request body

- `payment_source`: 

## orders.track.create: Add tracking information for an Order.

`POST /v2/checkout/orders/{id}/track`

Adds tracking information for an Order.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the order that the tracking information is associated with. |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |

## orders.trackers.patch: Update or cancel tracking information for an order

`PATCH /v2/checkout/orders/{id}/trackers/{tracker_id}`

Updates or cancels the tracking information for a PayPal order, by ID. Updatable attributes or objects: Attribute Op Notes items replace Using replace op for items will replace the entire items object with the value sent in request. notify_payer replace, add status replace Only patching status to CANCELLED is currently supported.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the order that the tracking information is associated with. |
| `tracker_id` | path | yes | The order tracking ID. |
| `PayPal-Auth-Assertion` | header | no | Header for an API client-provided JWT assertion that identifies the merchant. Establishing the consent to act-on-behalf of a merchant is a prerequisite for using this header. |

## server.callback: Receive updated order information via callback URL

`POST /v2/checkout/orders/order-update-callback`

The documentation for this 'endpoint' is different from the other endpoints under v2 Orders. For this endpoint the role of client and server is reversed. The client sending the request is PayPal, and the server sending the response is the merchant. In the request, PayPal will send the buyer's redacted shipping address and selected shipping option to the callback URL defined the create order request. The response from the merchant will update the Orders resource.

### Request body

- `id`: The ID of the order.
- `shipping_address`: 
- `shipping_option`: 
- `purchase_units` (required): An array of purchase units. At present only 1 purchase_unit is supported. Each purchase unit establishes a contract between a payer and the payee. Each purchase unit represents either a full or partia
