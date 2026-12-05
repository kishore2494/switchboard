# PayPal Referrals API reference

Generated from PayPal's public OpenAPI specification `customer_partner_referrals_v2.json`. 2 operations.

## partner-referrals.create: Create partner referral

`POST /v2/customer/partner-referrals`

Creates a partner referral that is shared by the partner or API caller. The partner referral is used to onboard the seller, and contains the seller's personal, business, financial and operations.

## partner-referrals.read: Show referral data

`GET /v2/customer/partner-referrals/{partner_referral_id}`

Shows details by ID for referral data that was shared by the partner or API caller.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `partner_referral_id` | path | yes | The ID of the partner-referrals data for which to show details. |
