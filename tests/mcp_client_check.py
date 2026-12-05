"""End-to-end check of the MCP server over stdio, the way Claude Code talks to it.

    python -m tests.mcp_client_check

Starts `python -m switchboard.mcp_server` as a subprocess, connects with the official MCP client,
and walks the three kinds of work: a read with SQL, a two-step invoice with an out-of-band approval,
and the code-only tools. No API key is needed: without a model, the Finder falls back to its rule
chooser and the Knowledge Agent to an extractive answer, which is part of what this checks.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
ENV = {**os.environ, "SWITCHBOARD_TODAY": "2026-12-05", "OPENROUTER_API_KEY": "", "PAYPAL_MODE": "mock"}


def text(result) -> dict:
    return json.loads(result.content[0].text)


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {label}{'  ' + detail if detail else ''}")
    if not ok:
        raise SystemExit(1)


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "switchboard.mcp_server"], env=ENV, cwd=str(ROOT))
    async with stdio_client(params) as (read, write), ClientSession(read, write) as s:
        await s.initialize()
        names = sorted(t.name for t in (await s.list_tools()).tools)
        check("six tools, always six", names == sorted(["find", "execute", "query_results", "ask_user", "search_docs", "search_system"]), str(names))

        out = text(await s.call_tool("search_system", {"query": "what tools exist for invoices?"}))
        check("search_system lists invoice tools", "invoice" in out["text"].lower(), out["text"][:90].replace("\n", " "))

        # 1. a read, then the sum done by SQL, not by a model
        plan = text(await s.call_tool("find", {"goal": "What was my total sales volume last month?", "session_id": "sales"}))
        tools = [st["tool"] for st in plan["steps"]]
        check("find: sales volume -> transaction search", tools[:1] == ["paypal.reporting.search.get"], f"{tools} chooser={plan.get('chooser')}")
        out = text(await s.call_tool("execute", {"step": 0, "session_id": "sales"}))
        check("execute: R0 read runs directly", out.get("status") == "ok", str(out)[:120])
        rows = text(await s.call_tool("query_results", {"session_id": "sales", "sql":
            "SELECT transaction_amount_currency_code AS cur, COUNT(*) AS n, ROUND(SUM(transaction_amount_value), 2) AS total "
            "FROM r1 WHERE transaction_status = 'S' AND transaction_amount_value > 0 GROUP BY 1 ORDER BY 1 DESC"}))
        check("query_results: November sales by SQL", "1531.97" in json.dumps(rows), json.dumps(rows)[:120])
        bad = text(await s.call_tool("query_results", {"session_id": "sales", "sql": "DELETE FROM r1"}))
        check("query_results refuses writes", "error" in bad, str(bad)[:80])

        # 2. draft (R1) runs; send (R2) needs a person, approved out of band, used once
        plan = text(await s.call_tool("find", {"goal": "create and send an invoice for $50 to priya@example.com", "session_id": "inv"}))
        tools = [st["tool"] for st in plan["steps"]]
        check("find: invoice -> create then send", tools == ["paypal.invoicing.invoices.create", "paypal.invoicing.invoices.send"], str(tools))
        out = text(await s.call_tool("execute", {"step": 0, "session_id": "inv"}))
        check("execute: R1 draft runs directly", out.get("status") == "ok", str(out)[:100])
        out = text(await s.call_tool("execute", {"step": 1, "session_id": "inv", "inputs": {"invoice_id": "ref(r1).id"}}))
        check("execute: R2 send returns an approval card", out.get("status") == "needs_approval", (out.get("card") or str(out))[:100].replace("\n", " "))
        pid = out["approval_id"]
        approve = subprocess.run([sys.executable, "-m", "switchboard.cli", "approve", pid], cwd=ROOT, env=ENV, capture_output=True, text=True)
        check("a person approves out of band (cli approve)", approve.returncode == 0, approve.stdout.strip()[:80])
        out = text(await s.call_tool("execute", {"step": 1, "session_id": "inv", "inputs": {"invoice_id": "ref(r1).id"}}))
        check("execute: approved send runs", out.get("status") == "ok", str(out)[:100])
        out = text(await s.call_tool("execute", {"step": 1, "session_id": "inv", "inputs": {"invoice_id": "ref(r1).id"}}))
        check("an approval is used once only", out.get("status") == "needs_approval", str(out.get("status")))

        # 3. the RAG tool without a model: extractive, cited
        out = text(await s.call_tool("search_docs", {"question": "How many days can one transaction search cover?"}))
        check("search_docs answers with citations", bool(out["citations"]) and "31" in out["answer"], out["answer"][:100].replace("\n", " "))
        out = text(await s.call_tool("ask_user", {"question": "Who should I send it to?"}))
        check("ask_user relays the question", out == {"relay_to_user": "Who should I send it to?"})
    print("all MCP checks passed")


if __name__ == "__main__":
    asyncio.run(main())
