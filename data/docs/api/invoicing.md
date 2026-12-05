# PayPal Invoicing API reference

Generated from PayPal's public OpenAPI specification `invoicing_v2.json`. 22 operations.

## invoices.list: List invoices

`GET /v2/invoicing/invoices`

Lists invoices. To filter the invoices that appear in the response, you can specify one or more optional query parameters.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `page` | query | no | The page number to be retrieved, for the list of templates. So, a combination of `page=1` and `page_size=20` returns the first 20 templates. A combination of `page=2` and `page_size=20` returns the next 20 templates. |
| `page_size` | query | no | The maximum number of templates to return in the response. |
| `total_required` | query | no | Indicates whether the to show total_pages and total_items in the response. |
| `fields` | query | no | The fields to return in the response. Value is `all` or `none`. To return only the template name, ID, and default attributes, specify `none`. |

## invoices.create: Create draft invoice

`POST /v2/invoicing/invoices`

Creates a draft invoice. To move the invoice from a draft to payable state, you must send the invoice . In the JSON request body, include invoice details including merchant information. The invoice object must include an items array. Note: The merchant that you specify in an invoice must have a PayPal account in good standing. .

### Request body

- `id`: The ID of the invoice.
- `parent_id`: The parent ID to an invoice that defines the group invoice to which the invoice is related.
- `status`: The status of the invoice.
- `detail` (required): The details of the invoice. Includes invoice number, date, payment terms, and audit metadata.
- `invoicer`: The invoicer business information that appears on the invoice.
- `primary_recipients`: The billing and shipping information. Includes name, email, address, phone and language.
- `additional_recipients`: An array of one or more CC: emails to which notifications are sent. If you omit this parameter, a notification is sent to all CC: email addresses that are part of the invoice.<blockquote><strong>Note:
- `items`: An array of invoice line item information.
- `configuration`: The invoice configuration details. Includes partial payment, tip, and tax calculated after discount.
- `amount`: The invoice amount summary of item total, discount, tax total, and shipping.
- `due_amount`: The currency and amount for a financial transaction, such as a balance or payment due.
- `gratuity`: The currency and amount for a financial transaction, such as a balance or payment due.
- `payments`: An array of payments registered against the invoice.
- `refunds`: The invoicing refund details. Includes the refund type, date, amount, and method.

## invoices.send: Send invoice

`POST /v2/invoicing/invoices/{invoice_id}/send`

Sends or schedules an invoice, by ID, to be sent to a customer. The action depends on the invoice issue date: If the invoice issue date is current or in the past, sends the invoice immediately. If the invoice issue date is in the future, schedules the invoice to be sent on that date. To suppress the merchant's email notification, set the `send_to_invoicer` body parameter to `false`. To send the invoice through a share link and not through PayPal, set the send_to_recipient parameter to false in the notification object. The send_to_recipient parameter does not apply to a future issue date becaus

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |

### Request body

- `subject`: The subject of the email that is sent as a notification to the recipient.<blockquote><strong>Note:</strong> User-provided values for this field will not be honored and the subject will always be defau
- `note`: A note to the payer.<blockquote><strong>Note:</strong> User-provided values for this field will not be honored and the note will always be defaulted to a system-defined value.</blockquote>
- `send_to_invoicer`: Indicates whether to send a copy of the email to the merchant.
- `send_to_recipient`: Indicates whether to send a copy of the email to the recipient.
- `additional_recipients`: An array of one or more CC: emails to which notifications are sent. If you omit this parameter, a notification is sent to all CC: email addresses that are part of the invoice.<blockquote><strong>Note:

## invoices.remind: Send invoice reminder

`POST /v2/invoicing/invoices/{invoice_id}/remind`

Sends a reminder to the payer about an invoice, by ID. In the JSON request body, include a `notification` object that defines the subject of the reminder and other details. Notes: API caller can send only 2 reminders in a day. .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |

### Request body

- `subject`: The subject of the email that is sent as a notification to the recipient.<blockquote><strong>Note:</strong> User-provided values for this field will not be honored and the subject will always be defau
- `note`: A note to the payer.<blockquote><strong>Note:</strong> User-provided values for this field will not be honored and the note will always be defaulted to a system-defined value.</blockquote>
- `send_to_invoicer`: Indicates whether to send a copy of the email to the merchant.
- `send_to_recipient`: Indicates whether to send a copy of the email to the recipient.
- `additional_recipients`: An array of one or more CC: emails to which notifications are sent. If you omit this parameter, a notification is sent to all CC: email addresses that are part of the invoice.<blockquote><strong>Note:

## invoices.cancel: Cancel sent invoice

`POST /v2/invoicing/invoices/{invoice_id}/cancel`

Cancels a sent invoice, by ID, and, optionally, sends a notification about the cancellation to the payer, merchant, and CC: emails.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |

### Request body

- `subject`: The subject of the email that is sent as a notification to the recipient.<blockquote><strong>Note:</strong> User-provided values for this field will not be honored and the subject will always be defau
- `note`: A note to the payer.<blockquote><strong>Note:</strong> User-provided values for this field will not be honored and the note will always be defaulted to a system-defined value.</blockquote>
- `send_to_invoicer`: Indicates whether to send a copy of the email to the merchant.
- `send_to_recipient`: Indicates whether to send a copy of the email to the recipient.
- `additional_recipients`: An array of one or more CC: emails to which notifications are sent. If you omit this parameter, a notification is sent to all CC: email addresses that are part of the invoice.<blockquote><strong>Note:

## invoices.payments: Record payment for invoice

`POST /v2/invoicing/invoices/{invoice_id}/payments`

Records a payment for the invoice. If no payment is due, the invoice is marked as `PAID`. Otherwise, the invoice is marked as `PARTIALLY PAID`.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |

### Request body

- `type`: The payment type. Can be PayPal or an external payment. Includes cash or a check.
- `payment_id`: The ID for a PayPal payment transaction. Required for the `PAYPAL` payment type.
- `payment_date`: The stand-alone date, in [Internet date and time format](https://tools.ietf.org/html/rfc3339#section-5.6). To represent special legal values, such as a date of birth, you should use dates with no asso
- `method` (required): The payment mode or method through which the invoicer can accept the payments.
- `note`: A note associated with an external cash or check payment.
- `amount`: The currency and amount for a financial transaction, such as a balance or payment due.
- `shipping_info`: The contact information of the user. Includes name and address.

## invoices.payments-delete: Delete external payment

`DELETE /v2/invoicing/invoices/{invoice_id}/payments/{transaction_id}`

Deletes an external payment, by invoice ID and transaction ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |
| `transaction_id` | path | yes | The ID of the external refund transaction to delete. |

## invoices.refunds: Record refund for invoice

`POST /v2/invoicing/invoices/{invoice_id}/refunds`

Records a refund for the invoice. If all payments are refunded, the invoice is marked as `REFUNDED`. Otherwise, the invoice is marked as `PARTIALLY REFUNDED`.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |

### Request body

- `type`: The payment type. Can be PayPal or an external payment. Includes cash or a check.
- `refund_id`: The ID for a PayPal payment transaction. Required for the `PAYPAL` payment type.
- `refund_date`: The stand-alone date, in [Internet date and time format](https://tools.ietf.org/html/rfc3339#section-5.6). To represent special legal values, such as a date of birth, you should use dates with no asso
- `amount`: The currency and amount for a financial transaction, such as a balance or payment due.
- `method` (required): The payment mode or method through which the invoicer can accept the payments.

## invoices.refunds-delete: Delete external refund

`DELETE /v2/invoicing/invoices/{invoice_id}/refunds/{transaction_id}`

Deletes an external refund, by invoice ID and transaction ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |
| `transaction_id` | path | yes | The ID of the external refund transaction to delete. |

## invoices.generate-qr-code: Generate QR code

`POST /v2/invoicing/invoices/{invoice_id}/generate-qr-code`

Generates a QR code for an invoice, by ID. The QR code is a PNG image in Base64-encoded format that corresponds to the invoice ID. You can generate a QR code for an invoice and add it to a paper or PDF invoice. When customers use their mobile devices to scan the QR code, they are redirected to the PayPal mobile payment flow where they can view the invoice and pay online with PayPal or a credit card. Before you get a QR code, you must create an invoice and send an invoice to move the invoice from a draft to payable state. Do not include an email address if you do not want the invoice emailed.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |

### Request body

- `width`: The width, in pixels, of the QR code image. Value is from `150` to `500`.
- `height`: The height, in pixels, of the QR code image. Value is from `150` to `500`.
- `action`: The type of URL for which to generate a QR code. Valid values are `pay` and `details`.

## invoicing.generate-next-invoice-number: Generate invoice number

`POST /v2/invoicing/generate-next-invoice-number`

Generates the next invoice number that is available to the merchant. The next invoice number uses the prefix and suffix from the last invoice number and increments the number by one. For example, the next invoice number after `INVOICE-1234` is `INVOICE-1235`.

### Request body

- `fetch_id`: Optional to decide the number or ID.

## invoices.get: Show invoice details

`GET /v2/invoicing/invoices/{invoice_id}`

Shows details for an invoice, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |

## invoices.update: Fully update invoice

`PUT /v2/invoicing/invoices/{invoice_id}`

Fully updates an invoice, by ID. In the JSON request body, include a complete `invoice` object. This call does not support partial updates. Notes: API caller can change/modify recipient only 2 times in 72 hours. .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |
| `send_to_recipient` | query | no | Indicates whether to send the invoice update notification to the recipient. |
| `send_to_invoicer` | query | no | Indicates whether to send the invoice update notification to the merchant. |

### Request body

- `id`: The ID of the invoice.
- `parent_id`: The parent ID to an invoice that defines the group invoice to which the invoice is related.
- `status`: The status of the invoice.
- `detail` (required): The details of the invoice. Includes invoice number, date, payment terms, and audit metadata.
- `invoicer`: The invoicer business information that appears on the invoice.
- `primary_recipients`: The billing and shipping information. Includes name, email, address, phone and language.
- `additional_recipients`: An array of one or more CC: emails to which notifications are sent. If you omit this parameter, a notification is sent to all CC: email addresses that are part of the invoice.<blockquote><strong>Note:
- `items`: An array of invoice line item information.
- `configuration`: The invoice configuration details. Includes partial payment, tip, and tax calculated after discount.
- `amount`: The invoice amount summary of item total, discount, tax total, and shipping.
- `due_amount`: The currency and amount for a financial transaction, such as a balance or payment due.
- `gratuity`: The currency and amount for a financial transaction, such as a balance or payment due.
- `payments`: An array of payments registered against the invoice.
- `refunds`: The invoicing refund details. Includes the refund type, date, amount, and method.

## invoices.delete: Delete invoice

`DELETE /v2/invoicing/invoices/{invoice_id}`

Deletes a draft or scheduled invoice, by ID. Deletes invoices in the draft or scheduled state only. For invoices that have already been sent, you can cancel the invoice . After you delete a draft or scheduled invoice, you can no longer use it or show its details. However, you can reuse its invoice number.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `invoice_id` | path | yes | The ID of the draft invoice to delete. |

## invoices.search-invoices: Search for invoices

`POST /v2/invoicing/search-invoices`

Searches for and lists invoices that match search criteria. If you pass multiple criteria, the response lists invoices that match all criteria.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `page` | query | no | The page number to be retrieved, for the list of templates. So, a combination of `page=1` and `page_size=20` returns the first 20 templates. A combination of `page=2` and `page_size=20` returns the next 20 templates. |
| `page_size` | query | no | The maximum number of templates to return in the response. |
| `total_required` | query | no | Indicates whether the to show total_pages and total_items in the response. |

### Request body

- `recipient_email`: Filters the search by the email address.
- `recipient_first_name`: Filters the search by the recipient first name.
- `recipient_last_name`: Filters the search by the recipient last name.
- `recipient_business_name`: Filters the search by the recipient business name.
- `invoice_number`: Filters the search by the invoice number.
- `status`: An array of status values.
- `reference`: The reference data. Includes a Purchase Order (PO) number.
- `currency_code`: The [three-character ISO-4217 currency code](/api/rest/reference/currency-codes/) that identifies the currency.
- `memo`: A private bookkeeping memo for the user.
- `total_amount_range`: The amount range.
- `invoice_date_range`: The date range. Filters invoices by creation date, invoice date, due date, and payment date.
- `due_date_range`: The date range. Filters invoices by creation date, invoice date, due date, and payment date.
- `payment_date_range`: The date and time range. Filters invoices by creation date, invoice date, due date, and payment date.
- `creation_date_range`: The date and time range. Filters invoices by creation date, invoice date, due date, and payment date.

## templates.list: List templates

`GET /v2/invoicing/templates`

Lists merchant-created templates with associated details. The associated details include the emails, addresses, and phone numbers from the user's PayPal profile. The user can select which values to show in the business information section of their template.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `fields` | query | no | The fields to return in the response. Value is `all` or `none`. To return only the template name, ID, and default attributes, specify `none`. |
| `page` | query | no | The page number to be retrieved, for the list of templates. So, a combination of `page=1` and `page_size=20` returns the first 20 templates. A combination of `page=2` and `page_size=20` returns the next 20 templates. |
| `page_size` | query | no | The maximum number of templates to return in the response. |

## templates.create: Create template

`POST /v2/invoicing/templates`

Creates an invoice template. You can use details from this template to create an invoice. You can create up to 50 templates. Note: Every merchant starts with three PayPal system templates that are optimized for the unit type billed. The template includes `Quantity`, `Hours`, and `Amount`.

### Request body

- `id`: The ID of the template.
- `name`: The template name.<blockquote><strong>Note:</strong> The template name must be unique.</blockquote>
- `default_template`: Indicates whether this template is the default template. A invoicer can have one default template.
- `template_info`: The template details. Includes invoicer business information, invoice recipients, items, and configuration.
- `settings`: The template settings. Sets a template as the default template or edit template.
- `unit_of_measure`: The unit of measure for the invoiced item.
- `standard_template`: Indicates whether this template is a invoicer-created custom template. The system generates non-custom templates.
- `links`: An array of request-related [HATEOAS links](/docs/api/reference/api-responses/#hateoas-links).

## templates.get: Show template details

`GET /v2/invoicing/templates/{template_id}`

Shows details for a template, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `template_id` | path | yes | The ID of the template to delete. |

## templates.update: Fully update template

`PUT /v2/invoicing/templates/{template_id}`

Fully updates a template, by ID. In the JSON request body, include a complete `template` object. This call does not support partial updates.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `template_id` | path | yes | The ID of the template to delete. |

### Request body

- `id`: The ID of the template.
- `name`: The template name.<blockquote><strong>Note:</strong> The template name must be unique.</blockquote>
- `default_template`: Indicates whether this template is the default template. A invoicer can have one default template.
- `template_info`: The template details. Includes invoicer business information, invoice recipients, items, and configuration.
- `settings`: The template settings. Sets a template as the default template or edit template.
- `unit_of_measure`: The unit of measure for the invoiced item.
- `standard_template`: Indicates whether this template is a invoicer-created custom template. The system generates non-custom templates.
- `links`: An array of request-related [HATEOAS links](/docs/api/reference/api-responses/#hateoas-links).

## templates.delete: Delete template

`DELETE /v2/invoicing/templates/{template_id}`

Deletes a template, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `template_id` | path | yes | The ID of the template to delete. |

## connections.get: List Connections.

`GET /v2/invoicing/accounting-sync/merchant/connections`

Lists connections to accounting platforms per merchant.

## invoice_connection_details.get: List Connection Status for an Invoice.

`GET /v2/invoicing/accounting-sync/invoices/{id}/connections`

Lists connections to accounting platforms per invoice.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The invoice id of the account. |
