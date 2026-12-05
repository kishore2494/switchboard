# Proof, part 1: search as the catalog grows (no model calls)

72 single-tool requests and 8 multi-step requests. Every catalog size holds all 115 PayPal tools plus real decoy APIs (Stripe, Square, Xero, Plaid, Polygon, Finnhub, Alpaca).

| Catalog size | Set-up | Right tool #1 | In top 5 | In top 30 |
|---:|---|---:|---:|---:|
| 115 | B · vector top-k | 69% | 92% | 99% |
| 115 | keyword (BM25) only | 57% | 86% | 99% |
| 115 | hybrid (BM25 + vector) | 74% | 90% | 100% |
| 115 | Switchboard search, cold (no account context) | 74% | 90% | 100% |
| 115 | Switchboard search + account context (PayPal is the default service) | 74% | 90% | 100% |
| 500 | B · vector top-k | 56% | 86% | 99% |
| 500 | keyword (BM25) only | 46% | 75% | 94% |
| 500 | hybrid (BM25 + vector) | 64% | 88% | 96% |
| 500 | Switchboard search, cold (no account context) | 64% | 88% | 96% |
| 500 | Switchboard search + account context (PayPal is the default service) | 69% | 92% | 100% |
| 1000 | B · vector top-k | 49% | 81% | 94% |
| 1000 | keyword (BM25) only | 42% | 69% | 93% |
| 1000 | hybrid (BM25 + vector) | 53% | 86% | 94% |
| 1000 | Switchboard search, cold (no account context) | 53% | 86% | 94% |
| 1000 | Switchboard search + account context (PayPal is the default service) | 68% | 93% | 99% |
| 1947 | B · vector top-k | 40% | 72% | 89% |
| 1947 | keyword (BM25) only | 36% | 62% | 89% |
| 1947 | hybrid (BM25 + vector) | 40% | 79% | 93% |
| 1947 | Switchboard search, cold (no account context) | 40% | 79% | 93% |
| 1947 | Switchboard search + account context (PayPal is the default service) | 67% | 90% | 94% |

| Catalog size | Multi-step: whole chain in shortlist (cold / context) | Search + rule chooser picks a right tool, set-up C (cold / context) |
|---:|---:|---:|
| 115 | 100% / 100% | 76% / 76% |
| 500 | 100% / 100% | 69% / 75% |
| 1000 | 100% / 100% | 60% / 75% |
| 1947 | 100% / 100% | 47% / 72% |

| Catalog size | A: every tool in the prompt | D: Orchestrator's six abilities | D: Finder context | D: Executor schemas |
|---:|---:|---:|---:|---:|
| 115 | 100,562 | 707 | 1,873 | 1,748 |
| 500 | 297,892 | 707 | 1,873 | 1,748 |
| 1000 | 529,492 | 707 | 1,873 | 1,748 |
| 1947 | 987,518 | 707 | 1,873 | 1,748 |

Tokens counted with cl100k_base (tiktoken). Other models' tokenizers differ by roughly ±15%.
