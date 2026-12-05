# PayPal Subscriptions API reference

Generated from PayPal's public OpenAPI specification `billing_subscriptions_v1.json`. 16 operations.

## plans.list: List plans

`GET /v1/billing/plans`

Lists billing plans.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |
| `product_id` | query | no | Filters the response by a Product ID. |
| `page_size` | query | no | The number of items to return in the response. |
| `page` | query | no | A non-zero integer which is the start index of the entire list of items to return in the response. The combination of `page=1` and `page_size=20` returns the first 20 items. The combination of `page=2` and `page_size=20` |
| `total_required` | query | no | Indicates whether to show the total count in the response. |

## plans.create: Create plan

`POST /v1/billing/plans`

Creates a plan that defines pricing and billing cycle details for subscriptions.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |
| `PayPal-Request-Id` | header | no | The server stores keys for 72 hours. |

### Request body

- `product_id` (required): The ID of the product created through Catalog Products API.
- `name` (required): The plan name.
- `status`: The initial state of the plan. Allowed input values are CREATED and ACTIVE.
- `description`: The detailed description of the plan.
- `billing_cycles` (required): An array of billing cycles for trial billing and regular billing. A plan can have at most two trial cycles and only one regular cycle.
- `payment_preferences` (required): The payment preferences for a subscription.
- `taxes`: The tax details.
- `quantity_supported`: Indicates whether you can subscribe to this plan by providing a quantity for the goods or service.

## plans.get: Show plan details

`GET /v1/billing/plans/{id}`

Shows details for a plan, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |

## plans.patch: Update plan

`PATCH /v1/billing/plans/{id}`

Updates a plan with the `CREATED` or `ACTIVE` status. For an `INACTIVE` plan, you can make only status updates. You can patch these attributes and objects: Attribute or object Operations description replace payment_preferences.auto_bill_outstanding replace taxes.percentage replace payment_preferences.payment_failure_threshold replace payment_preferences.setup_fee replace payment_preferences.setup_fee_failure_action replace name replace

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |

## plans.activate: Activate plan

`POST /v1/billing/plans/{id}/activate`

Activates a plan, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |

## plans.deactivate: Deactivate plan

`POST /v1/billing/plans/{id}/deactivate`

Deactivates a plan, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |

## plans.update-pricing-schemes: Update pricing

`POST /v1/billing/plans/{id}/update-pricing-schemes`

Updates pricing for a plan. For example, you can update a regular billing cycle from $5 per month to $7 per month.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |

### Request body

- `pricing_schemes` (required): An array of pricing schemes.

## subscriptions.create: Create subscription

`POST /v1/billing/subscriptions`

Creates a subscription.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |
| `PayPal-Request-Id` | header | no | The server stores keys for 72 hours. |

### Request body

- `plan_id` (required): The ID of the plan.
- `start_time`: The date and time, in [Internet date and time format](https://tools.ietf.org/html/rfc3339#section-5.6). Seconds are required while fractional seconds are optional.<blockquote><strong>Note:</strong> Th
- `quantity`: The quantity of the product in the subscription.
- `shipping_amount`: The currency and amount for a financial transaction, such as a balance or payment due.
- `subscriber`: 
- `auto_renewal`: DEPRECATED. Indicates whether the subscription auto-renews after the billing cycles complete.
- `application_context`: The application context, which customizes the payer experience during the subscription approval process with PayPal.
- `custom_id`: The custom id for the subscription. Can be invoice id.
- `plan`: An inline plan object to customise the subscription. You can override plan level default attributes by providing customised values for the subscription in this object.
- `merchant_inventory`: 

## subscriptions.get: Show subscription details

`GET /v1/billing/subscriptions/{id}`

Shows details for a subscription, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |
| `fields` | query | no | List of fields that are to be returned in the response. Possible value for fields are last_failed_payment and plan. |

## subscriptions.patch: Update subscription

`PATCH /v1/billing/subscriptions/{id}`

Updates a subscription which could be in ACTIVE or SUSPENDED status. You can override plan level default attributes by providing customised values for plan path in the patch request. You cannot update attributes that have already completed (Example - trial cycles can’t be updated if completed). Once overridden, changes to plan resource will not impact subscription. Any price update will not impact billing cycles within next 10 days (Applicable only for subscriptions funded by PayPal account). Following are the fields eligible for patch. Attribute or object Operations billing_info.outstanding_b

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |

## subscriptions.revise: Revise plan or quantity of subscription

`POST /v1/billing/subscriptions/{id}/revise`

Updates the quantity of the product or service in a subscription. You can also use this method to switch the plan and update the `shipping_amount`, `shipping_address` values for the subscription. This type of update requires the buyer's consent.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |

### Request body

- `plan_id`: The unique PayPal-generated ID for the plan.
- `quantity`: The quantity of the product or service in the subscription.
- `shipping_amount`: The currency and amount for a financial transaction, such as a balance or payment due.
- `shipping_address`: The shipping details.
- `application_context`: The application context, which customizes the payer experience during the subscription approval process with PayPal.
- `plan`: An inline plan object to customise the subscription. You can override plan level default attributes by providing customised values for the subscription in this object.

## subscriptions.suspend: Suspend subscription

`POST /v1/billing/subscriptions/{id}/suspend`

Suspends the subscription.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |

### Request body

- `reason` (required): The reason for suspension of the Subscription.

## subscriptions.cancel: Cancel subscription

`POST /v1/billing/subscriptions/{id}/cancel`

Cancels the subscription.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |

### Request body

- `reason` (required): The reason for the cancellation of a subscription.

## subscriptions.activate: Activate subscription

`POST /v1/billing/subscriptions/{id}/activate`

Activates the subscription.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |

### Request body

- `reason`: The reason for activation of a subscription. Required to reactivate the subscription.

## subscriptions.capture: Capture authorized payment on subscription

`POST /v1/billing/subscriptions/{id}/capture`

Captures an authorized payment from the subscriber on the subscription.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `PayPal-Request-Id` | header | no | The server stores keys for 72 hours. |
| `id` | path | yes | The ID of the subscription. |

### Request body

- `note` (required): The reason or note for the subscription charge.
- `capture_type` (required): The type of capture.
- `amount` (required): The currency and amount for a financial transaction, such as a balance or payment due.

## subscriptions.transactions: List transactions for subscription

`GET /v1/billing/subscriptions/{id}/transactions`

Lists transactions for a subscription.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the subscription. |
| `start_time` | query | yes | The start time of the range of transactions to list. |
| `end_time` | query | yes | The end time of the range of transactions to list. |
