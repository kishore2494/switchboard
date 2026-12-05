"""The no-model path and the web console.

Every model call fails here (an empty FakeLLM script), the same as the console's "Code only" mode
or a day with no free quota left. The brief's examples must still finish, and the Guard must still
stop what it should. The console's event stream and HTTP API are checked on the same app.
"""
import json

from switchboard import events


def test_code_fallback_runs_the_brief_examples(make_app):
    app = make_app({})

    out = app.send("What was my total sales volume last month?")
    assert out["type"] == "answer" and out["state"]["mode"] == "code fallback"
    assert "1,531.97" in out["text"] and "350.00" in out["text"]       # by currency, from SQL over r1, not added up by a model
    assert "refund" in out["text"].lower()                              # refunds listed apart, never netted

    out = app.send("Is there a dispute open from user_123?")
    assert out["type"] == "answer" and "PP-D-27803" in out["text"]

    out = app.send("Send an invoice for $50 to")
    assert out["type"] == "question"                                    # it asks for the recipient, it does not guess
    out = app.resume(out["thread_id"], "priya@example.com")
    assert out["type"] == "approval" and "R2" in out["card"]            # sending emails a customer
    out = app.resume(out["thread_id"], {"approved": True})
    assert out["type"] == "answer"
    sent = app.gateway.mock.calls[-1]
    assert sent["op"] == "invoices.send" and sent["request_id"].startswith("sb-")


def test_guard_still_blocks_with_no_model(make_app):
    app = make_app({})
    out = app.send("Refund $900 of transaction 8F1CBFNO6B9M80O2R")
    assert out["type"] == "answer" and "per-call limit" in out["text"]
    assert not any(c["op"] == "captures.refund" for c in app.gateway.mock.calls)   # nothing reached PayPal
    rows = app.ledger.query("SELECT tool_id, decision FROM ledger WHERE thread_id = ?", (out["thread_id"],))
    assert {"tool_id": "paypal.payments.captures.refund", "decision": "block"} in rows   # and the block is on record


def test_event_stream_shows_every_part(make_app):
    app = make_app({})
    seen = []
    with events.listen(seen.append):
        app.send("Is there a dispute open from user_123?")
    agents = {e["agent"] for e in seen}
    assert {"graph", "orchestrator", "finder", "executor", "guard", "gateway", "workspace", "ledger"} <= agents
    kinds = {(e["agent"], e["kind"]) for e in seen}
    assert ("finder", "plan") in kinds and ("guard", "decision") in kinds and ("gateway", "http") in kinds
    json.dumps(seen)                                                    # every event can go over the wire as JSON
    assert not events.listening()                                       # and nothing listens once the run is over


def test_console_api(make_app, monkeypatch):
    from starlette.testclient import TestClient
    from switchboard.web import server

    monkeypatch.setattr(server, "_SB", make_app({}))
    c = TestClient(server.app)

    assert "Switchboard" in c.get("/").text
    with c.stream("POST", "/api/run", json={"text": "What was my total sales volume last month?", "mode": "code"}) as r:
        body = "".join(r.iter_text())
    names = [line[7:] for line in body.splitlines() if line.startswith("event: ")]
    assert names.count("event") > 10 and names[-1] == "outcome"
    outcome = json.loads(body.rsplit("data: ", 1)[1])
    tid = outcome["thread_id"]
    assert outcome["type"] == "answer" and outcome["snapshot"]["tables"]

    snap = c.get("/api/state", params={"thread_id": tid}).json()
    assert snap["plan"] and snap["ledger"] and snap["checkpoints"]
    q = c.post("/api/sql", json={"thread_id": tid, "sql": "SELECT count(*) AS n FROM r1"}).json()
    assert q["rows"][0][0] > 0 if isinstance(q["rows"][0], list) else list(q["rows"][0].values())[0] > 0
    bad = c.post("/api/sql", json={"thread_id": tid, "sql": "DELETE FROM r1"}).json()
    assert "error" in bad                                               # the workspace is read-only

    hits = c.get("/api/catalog", params={"q": "refund a captured payment"}).json()
    assert any("captures.refund" in json.dumps(h) for h in (hits.get("tools") or hits.get("rows") or [hits]))
    ans = c.post("/api/ask_docs", json={"question": "How many days can one transaction search cover?", "mode": "code"}).json()
    assert "31" in ans["answer"] and ans["citations"]


def test_switched_off_model_says_so_and_never_calls_out():
    import pytest
    from switchboard.llm import LLM, LLMUnavailable

    llm = LLM()
    llm.off = True                                                      # the console's "Code only" switch
    seen = []
    with events.listen(seen.append), pytest.raises(LLMUnavailable):
        llm.chat("orchestrator", [{"role": "user", "content": "hi"}])
    assert [(e["agent"], e["kind"]) for e in seen] == [("model", "skipped")]
