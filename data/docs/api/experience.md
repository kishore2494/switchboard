# PayPal Experience API reference

Generated from PayPal's public OpenAPI specification `payment-experience_web_experience_profiles_v1.json`. 6 operations.

## web-profile.get-list: List web experience profiles

`GET /v1/payment-experience/web-profiles`

Lists the latest 20 web experience profiles for a merchant or subject. To show details for these or additional profiles, you can show web experience profile details by ID.

## web-profile.create: Create web experience profile

`POST /v1/payment-experience/web-profiles`

Creates a web experience profile. In the JSON request body, specify the profile name and details.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `PayPal-Request-Id` | header | yes | The server stores keys for three hours. |

### Request body

- `id`: The ID of the web experience profile.
- `name` (required): The web experience profile name. Must be unique for a set of profiles for a merchant.
- `temporary`: Indicates whether the profile persists for three hours or permanently. To persist the profile permanently, set to `false`. To persist the profile for three hours, set to `true`.
- `flow_config`: (nested schema trimmed)
- `input_fields`: (nested schema trimmed)
- `presentation`: (nested schema trimmed)

## web-profile.get: Show web experience profile details by ID

`GET /v1/payment-experience/web-profiles/{id}`

Shows details for a web experience profile, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the profile to delete. |

## web-profile.update: Update web experience profile

`PUT /v1/payment-experience/web-profiles/{id}`

Updates a web experience profile, by ID. In the JSON request body, specify the profile details. If your request omits any profile parameters, any previously set values for those parameters are removed.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the profile to delete. |

### Request body

- `id`: The ID of the web experience profile.
- `name` (required): The web experience profile name. Must be unique for a set of profiles for a merchant.
- `temporary`: Indicates whether the profile persists for three hours or permanently. To persist the profile permanently, set to `false`. To persist the profile for three hours, set to `true`.
- `flow_config`: (nested schema trimmed)
- `input_fields`: (nested schema trimmed)
- `presentation`: (nested schema trimmed)

## web-profile.partial-update: Partially update web experience profile

`PATCH /v1/payment-experience/web-profiles/{id}`

Partially-updates a web experience profile, by ID. In the JSON request body, specify a patch object, the path of the profile location to update, and a new value.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the profile to delete. |

## web-profile.delete: Delete web experience profile

`DELETE /v1/payment-experience/web-profiles/{id}`

Deletes a web experience profile, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `id` | path | yes | The ID of the profile to delete. |
