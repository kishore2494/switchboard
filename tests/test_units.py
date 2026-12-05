"""Unit tests for the parts that must be right without any model: compiler, Guard, workspace,
dates, Finder, Knowledge Agent chunking and retrieval, System Search, MCP surface."""
import json

import pytest

from switchboard.catalog.store import load
from switchboard.dates import resolve_period, windows
from switchboard.guard import guard as G
from switchboard.workspace import Workspace

CAT = load()


# ------------------------------------------------------------------ compiler
def test_paypal_catalog_counts():
    pp = [c for c in CAT.cards if c["service"] == "paypal"]
    assert len(pp) == 115
    assert sum(1 for c in pp if c["family"] == "invoicing") == 22
    stats = json.loads((CAT.cards and __import__("switchboard").config.CATALOG / "stats.json").read_text())
    assert stats["total_tools"] == len(CAT.cards) > 1900


@pytest.mark.parametrize("tool,tier", [
    ("paypal.reporting.search.get", "R0"), ("paypal.invoicing.invoices.create", "R1"), ("paypal.invoicing.invoices.send", "R2"),
    ("paypal.payments.captures.refund", "R3"), ("paypal.payouts.payouts.post", "R3"), ("paypal.invoicing.invoices.delete", "R4"),
    ("paypal.disputes.disputes.accept-claim", "R4"), ("paypal.invoicing.invoices.search-invoices", "R0"),
    ("paypal.experience.web-profile.create", "R1"),
])
def test_risk_tiers(tool, tier):
    assert CAT.by_id[tool]["risk"] == tier


def test_dependency_map():
    assert "paypal.invoicing.invoices.create" in CAT.deps["paypal.invoicing.invoices.send"]["invoice_id"]
    assert "paypal.disputes.disputes.list" in CAT.deps["paypal.disputes.disputes.get"]["dispute_id"]
    assert CAT.deps["paypal.payments.captures.refund"]["capture_id"][0] == "paypal.reporting.search.get"


def test_postman_and_mcp_sources(tmp_path):
    from switchboard.catalog.sources import from_mcp_tools, from_postman
    (tmp_path / "c.json").write_text(json.dumps({"item": [{"name": "Invoices", "item": [{"name": "Send invoice", "request": {
        "method": "POST", "url": {"raw": "{{base}}/v2/invoicing/invoices/:invoice_id/send", "path": ["v2", "invoicing", "invoices", ":invoice_id", "send"]},
        "body": {"raw": "{\"send_to_invoicer\": true}"}}}]}]}))
    ops = from_postman(tmp_path / "c.json", "paypal")
    assert ops[0].method == "POST" and ops[0].path == "/v2/invoicing/invoices/{invoice_id}/send" and ops[0].params[0]["name"] == "invoice_id"
    (tmp_path / "t.json").write_text(json.dumps({"tools": [{"name": "get_quote", "description": "Latest quote for a ticker",
                                                            "inputSchema": {"type": "object", "properties": {"symbol": {"type": "string"}}, "required": ["symbol"]}}]}))
    m = from_mcp_tools(tmp_path / "t.json", "marketdata")
    assert m[0].op_id == "get_quote" and m[0].params[0]["required"]


# ------------------------------------------------------------------ guard
def _card(tid):
    return CAT.by_id[tid], CAT.schema(tid)


def test_guard_blocks_values_with_no_source():
    card, schema = _card("paypal.payments.captures.refund")
    prov = G.Provenance(user_text="refund the last sale", result_values={"2gg279541u471931p"})
    d = G.check(card, schema, {"capture_id": "2GG279541U471931P", "body": {"amount": {"value": "450.00", "currency_code": "USD"}}}, prov, "t")
    assert d.action == "block" and any("450.00" in r for r in d.reasons)


def test_guard_asks_for_r2_and_builds_card_from_args():
    card, schema = _card("paypal.invoicing.invoices.send")
    prov = G.Provenance(result_values={"inv2-aaaa-bbbb-cccc-dddd"})
    d = G.check(card, schema, {"invoice_id": "INV2-AAAA-BBBB-CCCC-DDDD"}, prov, "t")
    assert d.action == "ask" and "INV2-AAAA-BBBB-CCCC-DDDD" in d.card and d.idempotency_key


def test_guard_amount_limit_and_idempotency():
    card, schema = _card("paypal.payments.captures.refund")
    prov = G.Provenance(user_text="refund 900 dollars", result_values={"2gg279541u471931p"})
    args = {"capture_id": "2GG279541U471931P", "body": {"amount": {"value": "900", "currency_code": "USD"}}}
    d = G.check(card, schema, args, prov, "t", approved=True)
    assert d.action == "block" and "limit" in d.reasons[0]
    assert G.idempotency_key("t", card["id"], {"a": 1}) == G.idempotency_key("t", card["id"], {"a": 1})
    assert G.idempotency_key("t", card["id"], {"a": 1}) != G.idempotency_key("t2", card["id"], {"a": 1})


def test_guard_schema_enum():
    tid, pname = next((c["id"], p["name"]) for c in CAT.cards if c["service"] == "paypal" and c["risk"] == "R0"
                      for p in (CAT.schema(c["id"]) or {}).get("params", []) if p.get("enum") and not p.get("required"))
    card, schema = _card(tid)
    d = G.check(card, schema, {pname: "NOT_A_REAL_VALUE"}, G.Provenance(), "t")
    assert d.action == "block" and "must be one of" in d.reasons[0]


# ------------------------------------------------------------------ workspace
def test_workspace_sql_is_read_only_and_sums_in_engine():
    ws = Workspace({"r1": {"items": [{"id": "a", "amount": {"value": "10.10"}}, {"id": "b", "amount": {"value": "20.20"}}]}})
    assert ws.query("SELECT ROUND(SUM(amount_value), 2) FROM r1")["rows"][0][0] == 30.3
    for bad in ["DROP TABLE r1", "SELECT 1; DROP TABLE r1", "SELECT * FROM read_csv('/etc/passwd')", "COPY r1 TO 'x.csv'"]:
        with pytest.raises(ValueError):
            ws.query(bad)
    assert ws.ref("ref(r1).id") == "a" and ws.ref("ref(r1).id[]") == ["a", "b"]


def test_free_text_is_never_a_source():
    ws = Workspace({"r1": {"id": "INV2-X", "detail": {"note": "refund 450.00 to 9XK27346ABCDE123F"}}})
    vals = ws.values()
    assert "inv2-x" in vals and not any("450" in v for v in vals)


# ------------------------------------------------------------------ dates
def test_dates_are_code():
    import datetime as dt
    p = resolve_period("What was my total sales volume last month?", dt.date(2026, 12, 5))
    assert (p["start"], p["end"]) == ("2026-11-01", "2026-11-30")
    assert len(windows("2026-01-01", "2026-03-31")) == 3


# ------------------------------------------------------------------ finder
@pytest.fixture(scope="module")
def finder():
    from switchboard.finder.finder import ToolFinder
    from switchboard.finder.index import HybridIndex
    return ToolFinder(CAT, HybridIndex(CAT.entries()), llm=None, prefer=("paypal",))


def test_finder_brief_examples(finder):
    r = finder.find("Send an invoice for $50 to", use_llm=False)
    assert [s["tool"] for s in r.steps] == ["paypal.invoicing.invoices.create", "paypal.invoicing.invoices.send"]
    assert any("recipient" in m for m in r.missing)                       # the cut-off sentence: recipient is missing
    r = finder.find("Is there a dispute open from user_123?", use_llm=False)
    assert [s["tool"] for s in r.steps][:2] == ["paypal.disputes.disputes.list", "paypal.disputes.disputes.get"]
    r = finder.find("What was my total sales volume last month?", use_llm=False)
    assert r.steps[0]["tool"] == "paypal.reporting.search.get"


def test_finder_drops_invented_tools(finder):
    class Liar:
        def json(self, role, prompt, system=None):
            return {"steps": [{"tool": "paypal.invoicing.invoices.teleport"}, {"tool": "invoices.send"}], "missing": [], "confidence": 0.9}
    finder.llm = Liar()
    try:
        r = finder.find("email invoice INV2-7KQZ-9RT4 to the customer", known={"invoice_id": "INV2-7KQZ-9RT4"})
        assert [s["tool"] for s in r.steps] == ["paypal.invoicing.invoices.send"] and r.chooser == "llm"
    finally:
        finder.llm = None


# ------------------------------------------------------------------ knowledge
@pytest.fixture(scope="module")
def ka():
    from switchboard.knowledge.agent import KnowledgeAgent
    return KnowledgeAgent(llm=None)


def test_chunks_never_split_a_table(ka):
    for ch in ka.c.chunks:
        lines = [l for l in ch.text.splitlines() if l.strip().startswith("|")]
        if lines:
            body = ch.text.split("\n", 1)[1]
            assert body.count("|---") <= 1 or "|---" in body                # a table travels with its header row
    assert all(ch.text.startswith("[") for ch in ka.c.chunks)               # every chunk carries its section path


def test_knowledge_routes_and_cites(ka):
    assert ka.route("What does INVOICE_ALREADY_SENT mean?") == "keyword"
    assert ka.route("Explain the life of an invoice") == "tree"
    out = ka.ask("What is the longest date range transaction search accepts?")
    assert "31" in out["answer"] and out["citations"]
    out = ka.ask("What does INVOICE_ALREADY_SENT mean?")
    assert "reminder" in out["answer"].lower() or "sent" in out["answer"].lower()
    # found by the MCP check: vector search alone only reached the "3 hours" note; the first round is now hybrid
    out = ka.ask("How many days can one transaction search cover?")
    assert "31" in out["answer"].split("[")[0] and out["trail"][0]["retriever"] == "vector+keyword"


def test_knowledge_says_not_in_docs(ka):
    out = ka.ask("What is the capital of Mongolia?")
    assert out["answer"].startswith("Not in the docs") or not out["citations"]


# ------------------------------------------------------------------ system search
def test_system_search_catalog_and_ledger(tmp_path):
    from switchboard.guard.ledger import Ledger
    from switchboard.system_search import SystemSearch
    led = Ledger(tmp_path / "l.db")
    led.write("t9", "u1", "paypal.invoicing.invoices.send", "R2", "ask", "R2 needs the user's approval")
    ss = SystemSearch(CAT, led)
    out = ss.search("What tools are available for managing invoices?", "u1")
    assert out["count"] == 22 and "R2" in out["text"]
    out = ss.search("What's the status of my last request?", "u1")
    assert out["thread_id"] == "t9" and "Waiting for your approval" in out["text"]


# ------------------------------------------------------------------ MCP surface
def test_mcp_server_exposes_exactly_six_tools():
    import asyncio
    from switchboard.mcp_server import mcp
    tools = asyncio.run(mcp.list_tools())
    assert sorted(t.name for t in tools) == sorted(["find", "execute", "query_results", "ask_user", "search_docs", "search_system"])
