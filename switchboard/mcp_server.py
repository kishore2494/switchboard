"""Northbound MCP: the whole system as one MCP server with six tools, always six.

Any MCP client (Claude Code, Cursor, others) gets the full catalog through six tool definitions,
instead of 1,947 schemas in its context window.

    claude mcp add switchboard -- /path/to/.venv/bin/python -m switchboard.mcp_server

Safety on this edge: the client is another model. It may run reads (R0) and drafts (R1) directly.
R2+ calls are never approved by the client model: execute returns the approval card and an id,
and a person approves out of band with `python -m switchboard.cli approve <id>`.
"""
from __future__ import annotations

import json
import uuid

from mcp.server.mcpserver import MCPServer

from .dates import resolve_period
from .executor.builders import extract_known
from .workspace import Workspace

mcp = MCPServer("switchboard")
_state: dict = {"app": None, "sessions": {}}


def _app():
    if _state["app"] is None:
        from .app import Switchboard
        from .llm import LLM
        _state["app"] = Switchboard(llm=LLM())
    return _state["app"]


def _session(session_id: str) -> dict:
    return _state["sessions"].setdefault(session_id, {"plan": [], "results": {}, "known": {}, "period": None, "user_text": ""})


@mcp.tool()
def find(goal: str, reasoning: str = "", known: dict | None = None, wished_tool: str = "", session_id: str = "default") -> str:
    """Ask the Tool Finder for a short ordered plan of PayPal tools for a goal, and what is still missing."""
    app, s = _app(), _session(session_id)
    s["user_text"] += " " + goal + " " + json.dumps(known or {})
    s["known"].update({**extract_known(goal), **(known or {})})
    s["period"] = resolve_period(goal) or s["period"]
    res = app.finder.find(goal, reasoning, s["known"], wished_tool or None)
    s["plan"] = [{**st, "status": "todo"} for st in res.steps]
    return json.dumps({**res.to_dict(), "steps": [{"index": i, **st} for i, st in enumerate(s["plan"])]})


@mcp.tool()
def execute(step: int, inputs: dict | None = None, session_id: str = "default") -> str:
    """Run one step of the current plan. Risky steps return an approval card for a person to approve."""
    app, s = _app(), _session(session_id)
    if not 0 <= step < len(s["plan"]):
        return json.dumps({"error": "no such step; call find first"})
    ws = Workspace(s["results"])
    name = f"r{len(s['results']) + 1}"
    ctx = {"thread_id": f"mcp-{session_id}", "user_id": "mcp-client", "known": s["known"], "period": s["period"],
           "account": app.account, "user_text": s["user_text"],
           "step_results": {i + 1: p.get("result") for i, p in enumerate(s["plan"]) if p.get("result")}}
    # an approval a person gave out of band (cli approve <id>) is used once, then marked used
    granted = app.ledger.query("SELECT detail FROM ledger WHERE thread_id=? AND tool_id=? AND decision='approved' AND approved_by='cli-operator' "
                               "AND detail NOT IN (SELECT REPLACE(detail, 'used ', '') FROM ledger WHERE decision='approval_used') ORDER BY ts DESC LIMIT 1",
                               (ctx["thread_id"], s["plan"][step]["tool"]))
    if granted:
        app.ledger.write(ctx["thread_id"], "mcp-client", s["plan"][step]["tool"], None, "approval_used", "used " + granted[0]["detail"])
    out = app.executor.run(s["plan"][step], inputs or {}, ctx, ws, approved=bool(granted), result_name=name)
    if out["status"] == "ok" and out.get("result"):
        s["results"][out["result"]] = out["payload"]
        s["plan"][step].update(status="done", result=out["result"])
        return json.dumps({"status": "ok", "result": out["handle"]})
    if out["status"] == "needs_approval":
        pid = uuid.uuid4().hex[:8]
        (app.ledger.db.execute("INSERT INTO ledger (ts, thread_id, user_id, tool_id, tier, decision, detail) VALUES (strftime('%s','now'),?,?,?,?,?,?)",
                               (f"mcp-{session_id}", "mcp-client", out["tool"], out["tier"], "ask", f"approval id {pid}")), app.ledger.db.commit())
        return json.dumps({"status": "needs_approval", "approval_id": pid, "card": out["card"],
                           "note": "A person must approve this outside the model: python -m switchboard.cli approve " + pid})
    return json.dumps({k: v for k, v in out.items() if k != "payload"}, default=str)


@mcp.tool()
def query_results(sql: str, session_id: str = "default") -> str:
    """Read-only SQL (DuckDB) over earlier results, tables r1, r2, ... Use it for totals and filters."""
    try:
        return json.dumps(Workspace(_session(session_id)["results"]).query(sql), default=str)
    except Exception as exc:
        return json.dumps({"error": str(exc)[:300]})


@mcp.tool()
def ask_user(question: str) -> str:
    """Ask the user a question. Over MCP the client relays it; this tool just records it."""
    return json.dumps({"relay_to_user": question})


@mcp.tool()
def search_docs(question: str) -> str:
    """Ask the Knowledge Agent about PayPal behaviour, error codes or the merchant handbook. Cited answers."""
    out = _app().knowledge.ask(question)
    return json.dumps({"answer": out["answer"], "citations": out["citations"]})


@mcp.tool()
def search_system(query: str) -> str:
    """Which tools exist for an area, the status of an earlier request, what was done and who approved it."""
    return json.dumps({"text": _app().system.search(query, "mcp-client")["text"]})


if __name__ == "__main__":
    mcp.run()
