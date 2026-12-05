# Switchboard

**An agent that stays accurate as its tool catalog grows from 115 PayPal operations to 1,947 tools across eight APIs.**

Most agents put every tool's schema into the prompt. PayPal's 115 operations alone are 100,562 tokens of schema; with 1,947 tools it is 987,518 tokens, a whole 1M-token context window before the user has said a word. Switchboard treats **tools as data, not prompt**: the main agent always has the same six abilities, and a Tool Finder searches the catalog for the 1–5 tools a request needs.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/proof-dark.svg">
  <img alt="Right tool in the top 5 stays at 90% from 115 to 1,947 tools with Switchboard, while vector search alone falls from 92% to 72%. Tool tokens per request stay at about 4k with Switchboard and grow to 988k with every tool in the prompt." src="docs/proof-light.svg">
</picture>

| Tools in the catalog | 115 | 500 | 1,000 | 1,947 |
|---|---:|---:|---:|---:|
| Right tool in top 5: vector search only (the common approach) | 92% | 86% | 81% | **72%** |
| Right tool in top 5: Switchboard search | 90% | 92% | 93% | **90%** |
| Right tool in the 30-card shortlist the Finder's model reads | 100% | 100% | 99% | 94% |
| Every tool of a multi-step chain in the shortlist (8 chains) | 100% | 100% | 100% | 100% |
| Tool tokens per request: every tool in the prompt | 100,562 | 297,892 | 529,492 | 987,518 |
| Tool tokens per request: Switchboard | 4,328 | 4,328 | 4,328 | 4,328 |

72 single-tool requests written the way merchants type them, against all 115 PayPal operations plus real public specs used as decoys: Stripe, Square and Xero (which have their own invoices, refunds and disputes) and Plaid, Polygon, Finnhub and Alpaca (capital-markets APIs). Measured without any model calls, so it is free and repeatable: `python -m evals.run_retrieval`. Full tables, including the cold run without account context (79% at 1,947), are in [evals/results/retrieval.md](evals/results/retrieval.md).

**With free models.** At 1,947 tools, on a 12-request subset (two of the brief's examples, sales volume and the user_123 dispute, plus ten spread across the other API families), the model picked the right tool for **12 of 12** with Switchboard's Finder, against **9 of 12** when it chose from vector search's top 5. Both used the same free model (`nvidia/nemotron-3.5-super-vl:free`), one call per request. Every answer is cached in `cache/llm/`, so `SWITCHBOARD_REPLAY=1 python -m evals.run_e2e --tasks 12 --setups B,D --sizes 1947` re-scores it without a key. Through the whole graph, the agent asked a question when a request was missing something (5 of 5: "Send an invoice for $50 to", "Refund the customer", "Pay my affiliates" and two more) and answered the sales question without asking. That run exposed a real bug: the model netted refunds into sales (1,322.07 USD instead of 1,531.97 with refunds listed separately), because the graph was not passing the reporting skill's rules to the Orchestrator. That is now fixed and tested. Two runs were cut off by the free tier's daily limit and are reported as not run. Details: [evals/results/e2e.md](evals/results/e2e.md).

**Read next:** the [solution document](docs/SOLUTION.md) (design, trade-offs, results, and [how I worked and the problems I solved](docs/SOLUTION.md#13-how-i-worked-and-the-problems-i-solved)) and the [architecture sheets](docs/architecture.html) (open in a browser).

## The three example requests

| Request | What happens |
|---|---|
| "Send an invoice for $50 to" | The sentence is cut off, so the agent **asks** who to send it to instead of guessing. Then `invoices.create` runs (a draft, R1). `invoices.send` emails a customer (R2), so the run **pauses for approval**. The approval card is built by code from the real arguments. The send carries a `PayPal-Request-Id`, so a retry cannot send twice. |
| "What was my total sales volume last month?" | Code turns "last month" into 1–30 Nov 2026. A saved workflow matches, so no planning call is made. `GET /v1/reporting/transactions` runs, and code follows the pages. The total comes from **SQL over the result table**, not from the model: 1,531.97 USD from 21 completed sales, with 350.00 EUR reported separately. |
| "Is there a dispute open from user_123?" | `disputes.list` cannot filter by buyer (checked in PayPal's spec). The plan is to list the open disputes, fetch each one (code loops, no model call per item), then filter with one SQL query. Result: PP-D-27803 is open. A resolved dispute from the same buyer is correctly not reported. |

All three run end to end in [tests/test_graph.py](tests/test_graph.py) against the mock PayPal.

## Architecture

```
            user / Claude Code / any MCP client
                           │
                ┌──────────▼───────────┐   six abilities, always six:
                │     Orchestrator     │   find · execute · query_results
                │  LangGraph, LLM      │   ask_user · search_docs · search_system
                └─┬──────┬──────┬──────┘
         find     │      │      │ search_docs           search_system
    ┌─────────────▼┐ ┌───▼────┐ ┌▼───────────────┐   ┌────────────────┐
    │ Tool Finder  │ │Executor│ │ Knowledge Agent│   │ System Search  │
    │ search, then │ │ 1–5    │ │ keyword+vector │   │ catalog+ledger │
    │ small model  │ │ tools  │ │ +tree, graded  │   │ code only      │
    └──────┬───────┘ └───┬────┘ └────────────────┘   └────────────────┘
           │         ┌───▼────┐
     catalog of      │ Guard  │  code only: schema · value sources · tier · limits · idempotency · ledger
     tool cards      └───┬────┘
    (compiled from   ┌───▼─────────┐
     OpenAPI/Postman │  Gateway    │  retries, circuit breaker, OAuth; mock or PayPal sandbox
     /MCP lists)     └─────────────┘
```

| Part | Model or code | Where |
|---|---|---|
| Compiler: OpenAPI 3, Swagger 2, Postman v2.1 and MCP tool lists → tool cards, risk tiers, dependency map | code (optional model pass for phrasings) | [switchboard/catalog/](switchboard/catalog/) |
| Tool Finder: scope → hybrid recall (BM25 + local embeddings + the "wished-for tool") → expand dependencies → choose → coverage check | code, plus a small model to choose | [switchboard/finder/](switchboard/finder/) |
| Orchestrator: LangGraph state graph, SQLite checkpoints, interrupts for questions and approvals | model | [switchboard/orchestrator/](switchboard/orchestrator/) |
| Executor: binds inputs by code first, follows pages, fans out per item, corrects 400/422 once using the docs | code, plus a model only for inputs code cannot fill | [switchboard/executor/](switchboard/executor/) |
| Guard: provenance of every id, amount and email; R0–R4 tiers; approval cards; amount limits; idempotency keys; audit ledger | code only | [switchboard/guard/](switchboard/guard/) |
| Knowledge Agent (the RAG tool): route → retrieve → grade → retry → cited answer, over PayPal's API reference and a merchant handbook | code, plus a model to walk trees and write answers | [switchboard/knowledge/](switchboard/knowledge/) |
| System Search: "what tools exist for invoices?", "status of my last request?" | code only | [switchboard/system_search.py](switchboard/system_search.py) |
| Result workspace: every response becomes a DuckDB table; the model sees a handle and asks read-only SQL | code | [switchboard/workspace.py](switchboard/workspace.py) |
| Northbound MCP server: the whole system as six MCP tools | code | [switchboard/mcp_server.py](switchboard/mcp_server.py) |

Everything tunable is a file: [policies/](policies/) (risk tiers, limits, dependencies), [prompts/](prompts/) (one per agent), [catalog/workflows/](catalog/workflows/) and [catalog/skills/](catalog/skills/), [config/models.yaml](config/models.yaml).

## Run it

Needs Python 3.11+. The first run downloads two small local models (~200 MB, CPU only).

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m switchboard.catalog.build        # specs -> catalog (decoys only if downloaded: scripts/fetch_decoys.sh)
pytest -q                                  # 34 tests incl. the terminal chat, no network, no API key
python -m tests.mcp_client_check           # the MCP server over stdio, as Claude Code uses it (14 checks)
python -m evals.run_retrieval              # the proof above, no model calls
python -m evals.chart                      # redraw the chart
```

To talk to the agent, put a free OpenRouter key in `.env` (copy `.env.example`), then:

```bash
python -m switchboard.cli doctor           # key, free-tier quota left today, models per role
python -m switchboard.cli chat --trace     # questions and approvals happen inline
python -m evals.run_e2e --tasks 12 --setups B,D --sizes 1947   # free models, ~24 calls + agent runs
```

As an MCP server for Claude Code: `claude mcp add switchboard -- $(pwd)/.venv/bin/python -m switchboard.mcp_server`. Over MCP, reads and drafts run directly; anything that reaches a person or moves money returns an approval card that a person approves out of band (`python -m switchboard.cli approve <id>`), never the client model.

**Models.** Every role uses a free OpenRouter model ([config/models.yaml](config/models.yaml)), with fallbacks. The free tier allows 20 requests a minute and 50 a day (1,000 once an account has bought $10 of credit). So the design spends model calls only where code cannot do the job: dates, sums, inputs, retries, safety and most routing are code. Every model answer is cached in `cache/llm/`, so runs can be replayed with `SWITCHBOARD_REPLAY=1`.

**PayPal.** Tests and demos run against a mock merchant account ([switchboard/executor/paypal_mock.py](switchboard/executor/paypal_mock.py)) that enforces PayPal's real rules: the 31-day search limit, paging, draft-before-send, business errors, idempotent retries. Set `PAYPAL_MODE=sandbox` plus sandbox credentials to call the real sandbox.

## Built, prepared, designed

| Status | What |
|---|---|
| **Built and tested** | compiler · catalog of 1,947 tools · Tool Finder · Orchestrator on LangGraph with checkpoints and approval interrupts · Executor · Guard and ledger · mock PayPal and sandbox gateway · Knowledge Agent with three retrievers · System Search · DuckDB workspace · MCP server · search-only proof and chart |
| **Run once with free models** | tool choice at 1,947 tools and whole requests through the graph ([evals/run_e2e.py](evals/run_e2e.py)) |
| **Prepared, needs a key or a GPU to run** | LangSmith tracing (set `LANGSMITH_TRACING=true`) · QLoRA router for the Finder's choice step ([training/](training/)) |
| **Designed, not built** | DSPy optimisation of the Finder prompt · plan cache · per-tenant permissions and catalogs · Postgres and a vector database · A2A between separately deployed agents · automatic promotion in the learning loop |

## Honest limits

- The large table measures search alone. The free-model run is small (12 requests at one catalog size, limited by the free tier's 50 requests a day), so read 12 of 12 against 9 of 12 as a direction, not a precise rate. Which free models answer also changes day to day: on 5 Dec, Google's and Baidu's free pools were rate-limited upstream, so Nvidia's free models lead the role list.
- A tool the search misses is invisible downstream. At 1,947 tools, 6% of requests still miss the 30-card shortlist. That number is the one to watch, and the fine-tuned router and model-written card phrasings are the planned levers.
- I tried a local cross-encoder re-ranker on the shortlist. It lowered top-5 accuracy by 4–5 points (log in [evals/results/](evals/results/retrieval_with_reranker.log)), so it is off. Off-the-shelf MS MARCO re-rankers are trained on web passages, not API descriptions.
- The PayPal sandbox switch is written and `doctor` checks the sandbox login, but the demo flows have only run against the mock, which enforces PayPal's rules. A new sandbox account also has no sales or disputes to report on.
- Under about 20 tools, one agent with all tools in its prompt is the simpler and better design. This architecture pays off as the catalog grows.

Specs: PayPal's public [REST API specifications](https://github.com/paypal/paypal-rest-api-specifications). Decoy specs are fetched from their publishers' public repositories and not redistributed here.
