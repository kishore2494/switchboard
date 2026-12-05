# PayPal Reporting API reference

Generated from PayPal's public OpenAPI specification `reporting_transactions_v1.json`. 2 operations.

## search.get: List transactions

`GET /v1/reporting/transactions`

Lists transactions. Specify one or more query parameters to filter the transaction that appear in the response. Notes: If you specify one or more optional query parameters, the ending_balance response field is empty. It takes a maximum of three hours for executed transactions to appear in the list transactions call. This call lists transaction for the previous three years.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `transaction_id` | query | no | Filters the transactions in the response by a PayPal transaction ID. A valid transaction ID is 17 characters long, except for an order ID , which is 19 characters long. Note: A transaction ID is not unique in the reporti |
| `transaction_type` | query | no | Filters the transactions in the response by a PayPal transaction event code. See Transaction event codes. |
| `transaction_status` | query | no | Filters the transactions in the response by a PayPal transaction status code. Value is: Status&nbsp;code Description D PayPal or merchant rules denied the transaction. P The transaction is pending. The transaction was cr |
| `transaction_amount` | query | no | Filters the transactions in the response by a gross transaction amount range. Specify the range as ` TO `, where ` ` is the lower limit of the gross PayPal transaction amount and ` ` is the upper limit of the gross trans |
| `transaction_currency` | query | no | Filters the transactions in the response by a three-character ISO-4217 currency code for the PayPal transaction currency. |
| `start_date` | query | yes | Filters the transactions in the response by a start date and time, in Internet date and time format. Seconds are required. Fractional seconds are optional. |
| `end_date` | query | yes | Filters the transactions in the response by an end date and time, in Internet date and time format. Seconds are required. Fractional seconds are optional. The maximum supported range is 31 days. |
| `payment_instrument_type` | query | no | Filters the transactions in the response by a payment instrument type. Value is either: CREDITCARD . Returns a direct credit card transaction with a corresponding value. DEBITCARD . Returns a debit card transaction with  |
| `store_id` | query | no | Filters the transactions in the response by a store ID. |
| `terminal_id` | query | no | Filters the transactions in the response by a terminal ID. |
| `fields` | query | no | Indicates which fields appear in the response. Value is a single field or a comma-separated list of fields. The transaction_info value returns only the transaction details in the response. To include all fields in the re |
| `balance_affecting_records_only` | query | no | Indicates whether the response includes only balance-impacting transactions or all transactions. Value is either: Y . The default. The response includes only balance transactions. N . The response includes all transactio |
| `page_size` | query | no | The number of items to return in the response. So, the combination of `page=1` and `page_size=20` returns the first 20 items. The combination of `page=2` and `page_size=20` returns the next 20 items. |
| `page` | query | no | The zero-relative start index of the entire list of items that are returned in the response. So, the combination of `page=1` and `page_size=20` returns the first 20 items. |

## balances.get: List all balances

`GET /v1/reporting/balances`

List all balances. Specify date time to list balances for that time that appear in the response. Notes: It takes a maximum of three hours for balances to appear in the list balances call. This call lists balances upto the previous three years.

### Parameters

| Name | In | Required | Description |
|---|---|---|---|
| `as_of_time` | query | no | List balances in the response at the date time provided, will return the last refreshed balance in the system when not provided. |
| `currency_code` | query | no | Filters the transactions in the response by a three-character ISO-4217 currency code for the PayPal transaction currency. |
