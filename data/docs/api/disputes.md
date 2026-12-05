# PayPal Disputes API reference

Generated from PayPal's public OpenAPI specification `customer_disputes_v1.json`. 15 operations.

## disputes.list: List disputes

`GET /v1/customer/disputes`

Lists disputes with a summary set of details, which shows the dispute_id , reason , status , dispute_state , dispute_life_cycle_stage , dispute_channel , dispute_amount , create_time and update_time fields. To filter the disputes in the response, specify one or more optional query parameters. To limit the number of disputes in the response, specify the page_size query parameter. To list multiple disputes, set these query parameters in the request: page_size=2 start_time instead of disputed_transaction_id If the response contains more than two disputes, it lists two disputes and includes a HATE

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `start_time` | query | no | Filters the disputes in the response by a creation date and time. The start time must be within the last 180 days. Value is in Internet date and time format. For example, *`yyyy`*-*`MM`*-*`dd`*`T`*`HH`*:*`mm`*:*`ss`*.*`S |
| `disputed_transaction_id` | query | no | Filters the disputes in the response by a transaction, by ID. You can specify either but not both the `start_time` and `disputed_transaction_id` query parameter. |
| `page_size` | query | no | Limits the number of disputes in the response to this value. |
| `next_page_token` | query | no | The token that describes the next page of results to fetch. The list disputes call returns this token in the HATEOAS links in the response. |
| `dispute_state` | query | no | Filters the disputes in the response by a state. Separate multiple values with a comma (`,`). When you specify more than one dispute_state, the response lists disputes that belong to any of the specified dispute_state. |
| `update_time_before` | query | no | The date and time when the dispute was last updated, in Internet date and time format. For example, *`yyyy`*-*`MM`*-*`dd`*`T`*`HH`*:*`mm`*:*`ss`*.*`SSS`*`Z`. update_time_before must be within the last 180 days and the de |
| `update_time_after` | query | no | The date and time when the dispute was last updated, in Internet date and time format. For example, *`yyyy`*-*`MM`*-*`dd`*`T`*`HH`*:*`mm`*:*`ss`*.*`SSS`*`Z`. update_time_after must be within the last 180 days and the def |

## disputes.get: Show dispute details

`GET /v1/customer/disputes/{id}`

Shows details for a dispute, by ID. Note: The fields that appear in the response depend on the access. For example, if the merchant requests shows dispute details, the customer's email ID does not appear.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

## disputes.patch: Partially update dispute

`PATCH /v1/customer/disputes/{id}`

Partially updates a dispute, by ID. Seller can update the `communication_detail` value or The partner can add the `partner action` information.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

## disputes.provide-evidence: Provide evidence

`POST /v1/customer/disputes/{id}/provide-evidence`

Provides evidence for a dispute, by ID. A merchant can provide evidence for disputes with the WAITING_FOR_SELLER_RESPONSE status while customers can provide evidence for disputes with the WAITING_FOR_BUYER_RESPONSE status. Evidence can be a proof of delivery or proof of refund document or notes, which can include logs. A proof of delivery document includes a tracking number while a proof of refund document includes a refund ID. For other evidence type, notes and documents can be given. Evidences requested from you can be found by checking the type of evidence for the corresponding source under

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `evidence-file`: A file with evidence.

## disputes.appeal: Appeal dispute

`POST /v1/customer/disputes/{id}/appeal`

Appeals a dispute, by ID. To appeal a dispute, use the appeal link in the HATEOAS links from the show dispute details response. If this link does not appear, you cannot appeal the dispute. Submit new evidence as a document or notes in the JSON request body. For constraints and rules regarding documents, see documents . To make this request, specify the dispute ID in the URI and specify the evidence in the JSON request body. For information about dispute reasons, see dispute reasons .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `evidence-file`: A file with evidence.

## disputes.accept-claim: Accept claim

`POST /v1/customer/disputes/{id}/accept-claim`

Accepts liability for a claim, by ID. When you accept liability for a claim, the dispute closes in the customer’s favor and PayPal automatically refunds money to the customer from the merchant's account. Allowed accept_claim_type values for the request is available in dispute details allowed response options object.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `accept-claim-document`: A file with evidence.

## disputes.adjudicate: Settle dispute

`POST /v1/customer/disputes/{id}/adjudicate`

Important: This method is for sandbox use only. Settles a dispute in either the customer's or merchant's favor. Merchants can make this call in the sandbox to complete end-to-end dispute resolution testing, which mimics the dispute resolution that PayPal agents normally complete. To make this call, the dispute status must be UNDER_REVIEW and adjudicate link should be available in the HATEOAS links of the show dispute details response.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `adjudication_outcome` (required): The outcome of the adjudication.

## disputes.require-evidence: Update dispute status

`POST /v1/customer/disputes/{id}/require-evidence`

Important: This method is for sandbox use only. Updates the status of a dispute, by ID, from UNDER_REVIEW to either: WAITING_FOR_BUYER_RESPONSE WAITING_FOR_SELLER_RESPONSE This status change enables either the customer or merchant to submit evidence for the dispute. To make this call, the dispute status must be UNDER_REVIEW and require-evidence link should be available in the HATEOAS links of the show dispute details response. Specify an action value in the JSON request body to indicate whether the status change enables the customer or merchant to submit evidence: If action is The status updat

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `action` (required): The action. Indicates whether the state change enables the customer or merchant to submit evidence.

## disputes.escalate: Escalate dispute to claim

`POST /v1/customer/disputes/{id}/escalate`

Escalates the dispute, by ID, to a PayPal claim. To make this call, the stage in the dispute lifecycle must be `INQUIRY`.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `note`: The notes about the escalation of the dispute to a claim.
- `buyer_escalation_reason`: 

## disputes.send-message: Send message about dispute to other party

`POST /v1/customer/disputes/{id}/send-message`

Sends a message about a dispute, by ID, to the other party in the dispute. Merchants and customers can only send messages if the `dispute_life_cycle_stage` value is `INQUIRY`. For constraints and rules regarding documents that can be attached as part of the message, see documents . To send a message, use the send-message link in the HATEOAS links of the show dispute details response and specify the message in the JSON request body. In case the link is not present in the response you can't send a message on the dispute.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `message_document`: A file that contains any additional info about the message posted.

## disputes.make-offer: Make offer to resolve dispute

`POST /v1/customer/disputes/{id}/make-offer`

Makes an offer to the other party to resolve a dispute, by ID. To make this call, the stage in the dispute lifecycle must be `INQUIRY`. If the customer accepts the offer, PayPal automatically makes a refund. Allowed offer_type values for the request is available in dispute details allowed response options object.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `note` (required): The merchant's notes about the offer.
- `offer_amount`: The currency and amount for a financial transaction, such as a balance or payment due.
- `return_shipping_address`: The portable international postal address. Maps to [AddressValidationMetadata](https://github.com/googlei18n/libaddressinput/wiki/AddressValidationMetadata) and HTML 5.1 [Autofilling form controls: th
- `invoice_id`: The merchant-provided ID of the invoice for the refund. This optional value maps the refund to an invoice ID in the merchant's system.
- `offer_type` (required): The merchant-proposed offer type for the dispute.

## disputes.accept-offer: Accept offer to resolve dispute

`POST /v1/customer/disputes/{id}/accept-offer`

The customer accepts the offer from merchant to resolve a dispute, by ID. PayPal automatically refunds the amount proposed by merchant to the customer.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `note`: The customer notes about accepting of offer. PayPal can but the merchant cannot view these notes.

## disputes.deny-offer: Deny offer to resolve dispute

`POST /v1/customer/disputes/{id}/deny-offer`

Denies an offer that the merchant proposes for a dispute, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `note` (required): The customer notes about the denial of offer. PayPal can but the merchant cannot view these notes.

## disputes.acknowledge-return-item: Acknowledge returned item

`POST /v1/customer/disputes/{id}/acknowledge-return-item`

Acknowledges that the customer returned an item for a dispute, by ID. A merchant can make this request for disputes with the `MERCHANDISE_OR_SERVICE_NOT_AS_DESCRIBED` reason. Allowed acknowledgement_type values for the request is available in dispute details allowed response options object. For constraints and rules regarding documents, see documents .

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `acknowledgement_document`: A file with evidence.

## disputes.provide-supporting-info: Provide supporting information for dispute

`POST /v1/customer/disputes/{id}/provide-supporting-info`

Provides supporting information for a dispute, by ID. A merchant or buyer can make this request for disputes if they find the `provide-supporting-info` link in the HATEOAS links in the list disputes response. The party can provide the supporting information to PayPal to defend themselves only when the `dispute_life_cycle_stage` is `CHARGEBACK`, `PRE_ARBITRATION`, or `ARBITRATION`. They can provide a note that describes their part with details or upload any supporting documents to support their side. For constraints and rules regarding documents, see documents . To make this request, specify th

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the dispute for which to provide the supporting information. |

### Request body

- `supporting document`: A file with evidence.
