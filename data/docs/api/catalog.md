# PayPal Catalog API reference

Generated from PayPal's public OpenAPI specification `catalogs_products_v1.json`. 4 operations.

## products.list: List products

`GET /v1/catalogs/products`

Lists products.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `page_size` | query | no | The number of items to return in the response. |
| `page` | query | no | A non-zero integer which is the start index of the entire list of items that are returned in the response. So, the combination of `page=1` and `page_size=20` returns the first 20 items. The combination of `page=2` and `p |
| `total_required` | query | no | Indicates whether to show the total items and total pages in the response. |

## products.create: Create product

`POST /v1/catalogs/products`

Creates a product.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `Prefer` | header | no | The preferred server response upon successful completion of the request. Value is: return=minimal . The server returns a minimal response to optimize communication between the API caller and the server. A minimal respons |
| `PayPal-Request-Id` | header | no | The server stores keys for 72 hours. |

### Request body

- `id`: The ID of the product. You can specify the SKU for the product. If you omit the ID, the system generates it. System-generated IDs have the `PROD-` prefix.
- `name` (required): The product name.
- `description`: The product description.
- `type` (required): The product type. Indicates whether the product is physical or digital goods, or a service.
- `category`: The product category.
- `image_url`: The image URL for the product.
- `home_url`: The home page URL for the product.

## products.get: Show product details

`GET /v1/catalogs/products/{product_id}`

Shows details for a product, by ID.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `product_id` | path | yes | The product ID. |

## products.patch: Update product

`PATCH /v1/catalogs/products/{product_id}`

Updates a product, by ID. You can patch these attributes and objects: Attribute or object Operations description add, replace, remove category add, replace, remove image_url add, replace, remove home_url add, replace, remove

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `product_id` | path | yes | The product ID. |
