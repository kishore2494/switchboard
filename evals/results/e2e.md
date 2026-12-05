# Proof, part 2: with free models

Models: {"orchestrator": "nvidia/nemotron-3-ultra-550b-a55b:free", "finder": "nvidia/nemotron-3.5-super-vl:free", "executor": "nvidia/nemotron-3.5-super-vl:free", "knowledge": "nvidia/nemotron-3.5-super-vl:free", "baseline_all_tools": "nvidia/nemotron-3.5-super-vl:free", "weak": "liquid/lfm-3-1.7b:free"}

| Catalog | Set-up | Requests | Right tool chosen | Model calls | Input tokens |
|---:|---|---:|---:|---:|---:|
| 1947 | B | 12 | 75% | 12 | 3,462 |
| 1947 | D | 12 | 100% | 12 | 23,973 |

Agent runs: asked when it should, and only then: 6 of 6 (2 not run: the free daily limit was reached).

| Request | Expected | Outcome | Plan |
|---|---|---|---|
| Send an invoice for $50 to | ask | question | invoices.create, invoices.send |
| Refund the customer | ask | question |  |
| Pay my affiliates | ask | question | payouts.post |
| Cancel the subscription | ask | question |  |
| Send the invoice | ask | question | invoices.list, invoices.send |
| What was my total sales volume last month? | no_ask | answer | search.get |
| Is there a dispute open from user_123? | no_ask | not run |  |
| show me all my invoices | no_ask | not run |  |

Notes:
- Run on 5 Dec 2026 on OpenRouter's free tier. Google's and Baidu's free pools returned HTTP 429 that evening, so Nvidia's free models were used.
- Sales volume: the model answered 1,322.07 USD from 23 transactions and 200.00 EUR from 6. That is sales net of refunds (21 sales of 1,531.97 USD minus 2 refunds of 209.90; 5 sales of 350.00 EUR minus 1 refund of 150.00), and it called the refunds 'successful transactions'. The reporting skill says to report refunds separately, but the graph was not passing skill notes to the Orchestrator. That is fixed (tests/test_graph.py checks it); the re-run waits for the free tier's daily reset.
- The last two requests did not run: the free tier's 50 requests a day ran out. They are scored as not run, not as passes.
