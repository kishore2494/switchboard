# PayPal Notifications API reference

Generated from PayPal's public OpenAPI specification `notifications_webhooks_v1.json`. 16 operations.

## webhooks.list: List webhooks

`GET /v1/notifications/webhooks`

Lists webhooks for an app.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `anchor_type` | query | no | Filters the webhooks in the response by an `anchor_id` entity type. One of: APPLICATION, ACCOUNT. |

## webhooks.post: Create webhook

`POST /v1/notifications/webhooks`

Subscribes your webhook listener to events.

### Request body

- `id`: The ID of the webhook.
- `url` (required): The URL that is configured to listen on `localhost` for incoming `POST` notification messages that contain event information.
- `event_types` (required): An array of events to which to subscribe your webhook. To subscribe to all events, including events as they are added, specify the asterisk wild card. To replace the `event_types` array, specify the a
- `links`: An array of request-related [HATEOAS links](/docs/api/reference/api-responses/#hateoas-links/).

## webhooks.get: Show webhook details

`GET /v1/notifications/webhooks/{webhook_id}`

Shows details for a webhook, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `webhook_id` | path | yes | The ID of the webhook for which to list subscriptions. |

## webhooks.update: Update webhook

`PATCH /v1/notifications/webhooks/{webhook_id}`

Updates a webhook to replace webhook fields with new values. Supports only the `replace` operation. Pass a `json_patch` object with `replace` operation and `path`, which is `/url` for a URL or `/event_types` for events. The `value` is either the URL or a list of events.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `webhook_id` | path | yes | The ID of the webhook for which to list subscriptions. |

## webhooks.delete: Delete webhook

`DELETE /v1/notifications/webhooks/{webhook_id}`

Deletes a webhook, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `webhook_id` | path | yes | The ID of the webhook for which to list subscriptions. |

## event-types.list: List event subscriptions for webhook

`GET /v1/notifications/webhooks/{webhook_id}/event-types`

Lists event subscriptions for a webhook, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `webhook_id` | path | yes | The ID of the webhook for which to list subscriptions. |

## webhooks-lookup.list: List webhook lookups

`GET /v1/notifications/webhooks-lookup`

Lists webhook lookups.

## webhooks-lookup.post: Create webhook lookup

`POST /v1/notifications/webhooks-lookup`

Creates a webhook lookup. A webhook lookup ties the API caller's REST API app to the subject account (or, if no subject is specified, to the API caller's account). If a webhook event is generated for an event that is tied to the account but not to a particular REST API app (for example, payments initiated with the NVP/SOAP APIs or through the user interface on PayPal.com), those webhook events will treated as if they were intended for the REST API app registered in the webhook lookup instead. Webhook events will then be delivered to any webhooks registered to that REST API app.

## webhooks-lookup.get: Show webhook lookup details

`GET /v1/notifications/webhooks-lookup/{webhook_lookup_id}`

Shows details for a webhook lookup, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `webhook_lookup_id` | path | yes | The ID of the webhook lookup to delete. |

## webhooks-lookup.delete: Delete webhook lookup

`DELETE /v1/notifications/webhooks-lookup/{webhook_lookup_id}`

Deletes a webhook lookup, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `webhook_lookup_id` | path | yes | The ID of the webhook lookup to delete. |

## verify-webhook-signature.post: Verify webhook signature

`POST /v1/notifications/verify-webhook-signature`

Verifies a webhook signature.

### Request body

- `auth_algo` (required): The algorithm that PayPal uses to generate the signature and that you can use to verify the signature. Extract this value from the `PAYPAL-AUTH-ALGO` response header, which is received with the webhoo
- `cert_url` (required): The X.509 public key certificate. Download the certificate from this URL and use it to verify the signature. Extract this value from the `PAYPAL-CERT-URL` response header, which is received with the w
- `transmission_id` (required): The ID of the HTTP transmission. Contained in the `PAYPAL-TRANSMISSION-ID` header of the notification message.
- `transmission_sig` (required): The PayPal-generated asymmetric signature. Appears in the `PAYPAL-TRANSMISSION-SIG` header of the notification message.
- `transmission_time` (required): The date and time of the HTTP transmission, in [Internet date and time format](https://tools.ietf.org/html/rfc3339#section-5.6). Appears in the `PAYPAL-TRANSMISSION-TIME` header of the notification me
- `webhook_id` (required): The ID of the webhook as configured in your Developer Portal account.
- `webhook_event` (required): A webhook event notification.

## webhooks-event-types.list: List available events

`GET /v1/notifications/webhooks-event-types`

Lists available events to which any webhook can subscribe. For a list of supported events, see Webhook event names.

## webhooks-events.list: List event notifications

`GET /v1/notifications/webhooks-events`

Lists webhooks event notifications. Use query parameters to filter the response.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `page_size` | query | no | The number of webhook event notifications to return in the response. |
| `start_time` | query | no | Filters the webhook event notifications in the response to those created on or after this date and time and on or before the `end_time` value. Both values are in Internet date and time format format. Example: `start_time |
| `end_time` | query | no | Filters the webhook event notifications in the response to those created on or after the `start_time` and on or before this date and time. Both values are in Internet date and time format format. Example: `end_time=2013- |
| `transaction_id` | query | no | Filters the response to a single transaction, by ID. |
| `event_type` | query | no | Filters the response to a single event. |

## webhooks-events.get: Show event notification details

`GET /v1/notifications/webhooks-events/{event_id}`

Shows details for a webhooks event notification, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `event_id` | path | yes | The ID of the webhook event notification to resend. |

## webhooks-events.resend: Resend event notification

`POST /v1/notifications/webhooks-events/{event_id}/resend`

Resends a webhook event notification, by ID. Any pending notifications are not resent.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `event_id` | path | yes | The ID of the webhook event notification to resend. |

### Request body

- `webhook_ids`: An array of webhook account IDs.

## simulate-event.post: Simulate webhook event

`POST /v1/notifications/simulate-event`

Simulates a webhook event. In the JSON request body, specify a sample payload. You need to subscribe to the following webhook events for Pay upon Invoice: Event Trigger PAYMENT.CAPTURE.COMPLETED A payment capture completes. PAYMENT.CAPTURE.DENIED A payment capture is denied. CHECKOUT.PAYMENT-APPROVAL.REVERSED PayPal reverses a payment capture.

### Request body

- `webhook_id`: The ID of the webhook. If omitted, the URL is required.
- `url`: The URL for the webhook endpoint. If omitted, the webhook ID is required.
- `event_type` (required): The event name. Specify one of the subscribed events. For each request, provide only one event.
- `resource_version`: The identifier for event type ex: 1.0/2.0 etc.
