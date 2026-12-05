"""The three example requests from the task, end to end through the LangGraph Orchestrator,
the Finder, the Executor, the Guard and the mock PayPal. The model is scripted; everything else is real."""


def test_sales_volume_last_month(make_app):
    app = make_app({"orchestrator": [
        ("find", {"goal": "total sales volume last month", "wished_tool": "list_transactions(start_date, end_date)"}),
        ("query_results", {"sql": "SELECT transaction_amount_currency_code AS currency, COUNT(*) AS n, ROUND(SUM(transaction_amount_value), 2) AS total "
                                  "FROM r1 WHERE transaction_status = 'S' AND transaction_amount_value > 0 GROUP BY 1 ORDER BY 1 DESC"}),
        ("answer", {"text": "November 2026: 1,531.97 USD from 21 sales, plus 350.00 EUR."}),
    ]})
    out = app.send("What was my total sales volume last month?")
    assert out["type"] == "answer"
    st = out["state"]
    assert st["period"]["start"] == "2026-11-01" and st["period"]["end"] == "2026-11-30"     # dates by code
    assert [s["tool"] for s in st["plan"]] == ["paypal.reporting.search.get"]
    assert st["plan"][0]["status"] == "done"                                                   # fast path ran it
    sql_obs = next(s for s in st["scratch"] if s["action"].startswith("query_results"))
    assert "1531.97" in sql_obs["observation"]                                                 # the engine did the sum
    # only three orchestrator calls: find, SQL, answer (no plan review, no finder model: workflow shortcut)
    assert [c[0] for c in app.llm.calls].count("orchestrator") == 3
    # the reporting skill arrives with the plan, so the model is told not to net refunds into sales
    after_find = [m for role, m in app.llm.calls if role == "orchestrator"][1][1]["content"]
    assert "Skill notes" in after_find and "never net them silently" in after_find


def test_cut_off_invoice_asks_then_needs_approval(make_app):
    app = make_app({"orchestrator": [
        ("find", {"goal": "create and send a $50 invoice", "known": {"amount": "50"}}),
        ("ask_user", {"question": "Who should I send the invoice to?"}),
        ("execute", {"step": 0}),
        ("execute", {"step": 1, "inputs": {"invoice_id": "ref(r1).id"}}),
        ("answer", {"text": "Sent."}),
    ]})
    out = app.send("Send an invoice for $50 to")
    assert out["type"] == "question"                                  # it asks; it does not guess
    out = app.resume(out["thread_id"], "priya@example.com")
    assert out["type"] == "approval"                                  # R2: emails a customer
    assert "invoices/{invoice_id}/send" in out["card"] and "R2" in out["card"]
    out = app.resume(out["thread_id"], {"approved": True})
    assert out["type"] == "answer"
    st = out["state"]
    assert [s["status"] for s in st["plan"]] == ["done", "done"]
    sent = app.gateway.mock.calls[-1]
    assert sent["op"] == "invoices.send" and sent["request_id"].startswith("sb-")     # idempotency key attached
    inv = next(i for i in app.gateway.mock.data["invoices"] if i["id"] == sent["args"]["invoice_id"])
    assert inv["status"] == "SENT" and inv["primary_recipients"][0]["billing_info"]["email_address"] == "priya@example.com"


def test_dispute_from_user_123(make_app):
    app = make_app({"orchestrator": [
        ("find", {"goal": "find open disputes involving user_123", "reasoning": "unclear if user_123 is a buyer id; disputes.list has no buyer filter"}),
        ("execute", {"step": 0}),
        ("execute", {"step": 1}),
        ("query_results", {"sql": "SELECT dispute_id, dispute_state, disputed_transactions_0_buyer_email FROM r2 WHERE disputed_transactions_json ILIKE '%user_123%'"}),
        ("answer", {"text": "Yes: PP-D-27803 is open."}),
    ]})
    out = app.send("Is there a dispute open from user_123?")
    st = out["state"]
    assert [s["tool"].split(".")[-1] for s in st["plan"]] == ["list", "get"]
    assert st["plan"][1].get("for_each")
    obs = next(s for s in st["scratch"] if s["action"].startswith("query_results"))["observation"]
    assert "PP-D-27803" in obs and "PP-D-26550" not in obs           # the resolved one is not reported as open


def test_declined_approval_is_not_retried(make_app):
    app = make_app({"orchestrator": [
        ("find", {"goal": "send invoice", "known": {"amount": "50", "recipient_email": "priya@example.com"}}),
        ("execute", {"step": 0}),
        ("execute", {"step": 1, "inputs": {"invoice_id": "ref(r1).id"}}),
        ("answer", {"text": "OK, not sent."}),
    ]})
    out = app.send("Send an invoice for $50 to priya@example.com")
    assert out["type"] == "approval"
    out = app.resume(out["thread_id"], {"approved": False})
    assert out["type"] == "answer"
    assert out["state"]["plan"][1]["status"] == "declined"
    assert not any(c["op"] == "invoices.send" for c in app.gateway.mock.calls)


def test_run_resumes_from_checkpoint_in_a_new_process(make_app, tmpdir_path):
    script = {"orchestrator": [("find", {"goal": "send invoice", "known": {"amount": "50"}}),
                               ("ask_user", {"question": "Who should I send it to?"})]}
    app1 = make_app(script)
    out = app1.send("Send an invoice for $50 to")
    assert out["type"] == "question"
    # a brand-new app (think: another worker) picks the thread up from the SQLite checkpoint
    app2 = make_app({"orchestrator": [("answer", {"text": "Noted."})]})
    out2 = app2.resume(out["thread_id"], "bob@example.com")
    assert out2["type"] == "answer"
    assert out2["state"]["known"]["recipient_email"] == "bob@example.com"


def test_model_down_degrades_gracefully(make_app):
    app = make_app({})                                                # every model call fails
    out = app.send("What was my total sales volume last month?")
    assert out["type"] == "answer" and "unavailable" in out["text"]
