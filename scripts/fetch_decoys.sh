#!/usr/bin/env bash
# Download the public specs used as decoys (not redistributed in this repo), then rebuild the catalog.
set -euo pipefail
cd "$(dirname "$0")/../data/sources" && mkdir -p decoys && cd decoys
dl() { curl -sSfL --max-time 120 -o "$1" "$2" && echo "$1 ok"; }
dl stripe.json         https://raw.githubusercontent.com/stripe/openapi/master/openapi/spec3.json
dl square.json         https://raw.githubusercontent.com/square/connect-api-specification/master/api.json
dl xero-accounting.yml https://raw.githubusercontent.com/XeroAPI/Xero-OpenAPI/master/xero_accounting.yaml
dl plaid.yml           https://raw.githubusercontent.com/plaid/plaid-openapi/master/2020-09-14.yml
dl polygon.json        https://api.polygon.io/openapi
dl finnhub.json        https://finnhub.io/static/swagger.json
dl alpaca-trading.yml  https://raw.githubusercontent.com/alpacahq/alpaca-docs/master/oas/trading/openapi.yaml
cd ../../.. && python -m switchboard.catalog.build
