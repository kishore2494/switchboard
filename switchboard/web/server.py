"""The Switchboard console: a local web UI that shows everything the system does while it does it.

    python -m switchboard.web            # then open http://127.0.0.1:8765

One request at a time. Every event the parts emit (graph nodes, the Orchestrator's context and decisions,
model calls, the Finder's stages, input binding, the Guard's decision, HTTP calls, result tables, ledger rows,
the Knowledge Agent's rounds) streams to the page as server-sent events while the request runs. After each
turn the page also gets the thread's state, result tables, ledger rows and checkpoints.
"""
from __future__ import annotations

import asyncio
import json
import os
import queue
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .. import config, events
from ..workspace import Workspace

STATIC = Path(__file__).parent / "static"
RUN_LOCK = threading.Lock()
_SB = None
_QUOTA = {"at": 0.0, "value": None}


def sb():
    global _SB
    if _SB is None:
        from ..app import Switchboard
        _SB = Switchboard(user_id="console-user")
    return _SB


def _cfg(tid: str) -> dict:
    return {"configurable": {"thread_id": tid}}


def quota(force: bool = False) -> dict | None:
    if force or time.time() - _QUOTA["at"] > 60:
        try:
            from ..llm import quota as q
            _QUOTA["value"] = {k: v for k, v in (q() or {}).items() if k != "label"}   # the label is a masked key: not needed in a browser
        except Exception as exc:
            _QUOTA["value"] = {"error": type(exc).__name__}
        _QUOTA["at"] = time.time()
    return _QUOTA["value"]


def snapshot(tid: str) -> dict:
    s = sb()
    st = s.graph.get_state(_cfg(tid))
    v = st.values or {}
    ws = Workspace(v.get("results") or {})
    tables = []
    for name, m in ws.meta.items():
        q = ws.query(f"SELECT * FROM {name}", limit=25)
        tables.append({"name": name, "rows": m["rows"], "columns": m["columns"], "sample": q["rows"], "handle": ws.handle(name)})
    checkpoints = []
    for h in list(s.graph.get_state_history(_cfg(tid)))[:80]:
        checkpoints.append({"id": h.config["configurable"].get("checkpoint_id"), "step": h.metadata.get("step"),
                            "source": h.metadata.get("source"), "next": list(h.next), "created_at": h.created_at,
                            "steps_used": (h.values or {}).get("steps_used")})
    ledger = s.ledger.query("SELECT ts, user_id, tool_id, tier, decision, detail, args_json, idempotency_key, approved_by "
                            "FROM ledger WHERE thread_id = ? ORDER BY ts", (tid,))
    from ..llm import USAGE
    meta = dict(v.get("plan_meta") or {})
    return {"thread_id": tid, "goal": v.get("goal"), "known": v.get("known"), "period": v.get("period"), "plan": v.get("plan"),
            "plan_meta": meta, "scratch": v.get("scratch"), "steps_used": v.get("steps_used"), "max_steps": config.models()["limits"]["max_steps_per_request"],
            "mode": v.get("mode"), "final": v.get("final"), "pending": v.get("pending"), "messages": v.get("messages"),
            "next": list(st.next), "tables": tables, "checkpoints": checkpoints, "ledger": ledger,
            "usage": {k: dict(val) for k, val in USAGE.items()}}


# ------------------------------------------------------------------ pages and data
async def index(request: Request):
    return FileResponse(STATIC / "index.html")


async def info(request: Request):
    s = sb()
    cats = {}
    for c in s.catalog.cards:
        cats.setdefault(c["service"], {"tools": 0, "R0": 0, "R1": 0, "R2": 0, "R3": 0, "R4": 0})
        cats[c["service"]]["tools"] += 1
        cats[c["service"]][c["risk"]] += 1
    docs = sorted(config.DOCS.rglob("*.md"))
    ls_on = os.getenv("LANGSMITH_TRACING", "").lower() == "true" and bool(os.getenv("LANGSMITH_API_KEY"))
    return JSONResponse({
        "models": config.models()["roles"], "limits": config.models()["limits"], "key_set": bool(os.getenv("OPENROUTER_API_KEY")),
        "model_down": s.llm.down, "replay": getattr(s.llm, "replay", False), "quota": quota(request.query_params.get("refresh") == "1"),
        "catalog": {"total": len(s.catalog.cards), "by_service": cats, "workflows": len(s.catalog.workflows), "skills": len(s.catalog.skills)},
        "docs": len(docs), "paypal_mode": s.gateway.mode, "account": s.gateway.mock.data["account"],
        "langsmith": {"on": ls_on, "project": os.getenv("LANGSMITH_PROJECT", "switchboard"),
                      "why_off": None if ls_on else "set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env, then restart"},
        "today": os.getenv("SWITCHBOARD_TODAY") or time.strftime("%Y-%m-%d")})


async def run(request: Request):
    body = await request.json()
    q: queue.Queue = queue.Queue()
    t0 = time.time()

    def work():
        with RUN_LOCK:
            s = sb()
            s.llm.off = body.get("mode") == "code"
            try:
                with events.listen(lambda e: q.put(("event", {**e, "t": round(e["ts"] - t0, 3)}))):
                    if body.get("resume") is not None:
                        out = s.resume(body["thread_id"], body["resume"])
                    else:
                        out = s.send(body["text"], body.get("thread_id") or None)
                res = {k: out.get(k) for k in ("type", "text", "card", "tool", "tier", "thread_id")}
                q.put(("outcome", {**res, "elapsed": round(time.time() - t0, 2), "snapshot": snapshot(out["thread_id"])}))
            except Exception as exc:
                q.put(("failure", {"message": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-4000:]}))
            finally:
                q.put(None)

    threading.Thread(target=work, daemon=True).start()

    async def stream():
        while True:
            item = await asyncio.to_thread(q.get)
            if item is None:
                break
            kind, payload = item
            yield f"event: {kind}\ndata: {json.dumps(payload, default=str)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def state(request: Request):
    return JSONResponse(snapshot(request.query_params["thread_id"]), headers={"Cache-Control": "no-store"})


async def sql(request: Request):
    body = await request.json()
    v = sb().graph.get_state(_cfg(body["thread_id"])).values or {}
    try:
        out = Workspace(v.get("results") or {}).query(body.get("sql", ""))
        return JSONResponse({"columns": out["columns"], "rows": json.loads(json.dumps(out["rows"], default=str))})
    except Exception as exc:
        return JSONResponse({"error": str(exc)[:500]})


async def catalog(request: Request):
    s = sb()
    qp = request.query_params
    text, service, tier = qp.get("q", "").strip(), qp.get("service", ""), qp.get("tier", "")
    if text:
        tools, workflows, skills = s.finder.shortlist(text, k=30)
        cards = [s.catalog.by_id[t] for t in tools if t in s.catalog.by_id]
    else:
        cards, workflows, skills = s.catalog.cards, [], []
    cards = [c for c in cards if (not service or c["service"] == service) and (not tier or c["risk"] == tier)]
    keep = ("id", "service", "family", "method", "path", "risk", "does", "needs", "op")
    return JSONResponse({"count": len(cards), "tools": [{k: c.get(k) for k in keep} for c in cards[:300]],
                         "workflows": workflows, "skills": skills, "ranked": bool(text)})


async def tool(request: Request):
    s = sb()
    tid = request.query_params["id"]
    return JSONResponse({"card": s.catalog.by_id.get(tid), "schema": s.catalog.schema(tid),
                         "produced_by": s.catalog.deps.get(tid, {})})


async def docs(request: Request):
    out = []
    for p in sorted(config.DOCS.rglob("*.md")):
        text = p.read_text()
        title = next((l.lstrip("# ").strip() for l in text.splitlines() if l.startswith("#")), p.stem)
        out.append({"path": str(p.relative_to(config.DOCS)), "group": p.parent.name, "title": title, "chars": len(text)})
    return JSONResponse({"docs": out, "chunks": len(sb().knowledge.c.chunks)})


async def doc(request: Request):
    p = (config.DOCS / request.query_params["path"]).resolve()
    if config.DOCS.resolve() not in p.parents or p.suffix != ".md":
        return PlainTextResponse("not found", status_code=404)
    return PlainTextResponse(p.read_text())


async def ask_docs(request: Request):
    body = await request.json()
    evs: list = []
    t0 = time.time()
    with RUN_LOCK:
        s = sb()
        s.llm.off = body.get("mode") == "code"
        with events.listen(lambda e: evs.append({**e, "t": round(e["ts"] - t0, 3)})):
            out = s.knowledge.ask(body["question"])
    return JSONResponse({**out, "events": evs, "elapsed": round(time.time() - t0, 2)})


async def mock(request: Request):
    d = sb().gateway.mock.data
    tx = []
    for t in d["transactions"]:
        i, p = t["transaction_info"], t.get("payer_info") or {}
        name = p.get("payer_name") or {}
        tx.append({"date": i["transaction_initiation_date"][:10], "id": i["transaction_id"], "code": i.get("transaction_event_code"),
                   "status": i.get("transaction_status"), "amount": i["transaction_amount"]["value"], "currency": i["transaction_amount"]["currency_code"],
                   "fee": (i.get("fee_amount") or {}).get("value"), "payer": f"{name.get('given_name', '')} {name.get('surname', '')}".strip(),
                   "email": p.get("email_address"), "custom": i.get("custom_field")})
    inv = [{"id": x["id"], "status": x["status"], "number": x["detail"].get("invoice_number"), "date": x["detail"].get("invoice_date"),
            "to": ((x.get("primary_recipients") or [{}])[0].get("billing_info") or {}).get("email_address"),
            "amount": (x.get("amount") or {}).get("value"), "currency": (x.get("amount") or {}).get("currency_code")} for x in d["invoices"]]
    dis = [{"id": x["dispute_id"], "status": x["status"], "state": x["dispute_state"], "reason": x["reason"],
            "amount": x["dispute_amount"]["value"], "currency": x["dispute_amount"]["currency_code"], "created": x["create_time"][:10],
            "buyer": json.dumps((x.get("disputed_transactions") or [{}])[0].get("buyer") or {})} for x in d["disputes"]]
    return JSONResponse({"account": d["account"], "balances": d["balances"], "transactions": tx, "invoices": inv, "disputes": dis})


async def evals(request: Request):
    res = config.ROOT / "evals" / "results"
    out = {}
    for name in ("retrieval.json", "e2e.json"):
        p = res / name
        out[name.split(".")[0]] = json.loads(p.read_text()) if p.exists() else None
    for name in ("retrieval.md", "e2e.md"):
        p = res / name
        out[name.replace(".", "_")] = p.read_text() if p.exists() else ""
    tests = config.VAR / "console_tests.json"
    out["last_runs"] = json.loads(tests.read_text()) if tests.exists() else {}
    return JSONResponse(out)


async def run_tests(request: Request):
    which = (await request.json()).get("which", "pytest")
    cmd = {"pytest": [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
           "mcp": [sys.executable, "-m", "tests.mcp_client_check"],
           "retrieval": [sys.executable, "-m", "evals.run_retrieval"]}[which]
    q: queue.Queue = queue.Queue()

    def work():
        t0 = time.time()
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        p = subprocess.Popen(cmd, cwd=config.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
        lines = []
        for line in p.stdout:
            lines.append(line.rstrip())
            q.put(("line", {"text": line.rstrip()}))
        rc = p.wait()
        rec = {"which": which, "exit_code": rc, "seconds": round(time.time() - t0, 1), "at": time.strftime("%Y-%m-%d %H:%M:%S"), "tail": lines[-12:]}
        path = config.VAR / "console_tests.json"
        runs = json.loads(path.read_text()) if path.exists() else {}
        runs[which] = rec
        path.write_text(json.dumps(runs, indent=1))
        q.put(("done", rec))
        q.put(None)

    threading.Thread(target=work, daemon=True).start()

    async def stream():
        while True:
            item = await asyncio.to_thread(q.get)
            if item is None:
                break
            kind, payload = item
            yield f"event: {kind}\ndata: {json.dumps(payload)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


app = Starlette(routes=[
    Route("/", index),
    Route("/api/info", info),
    Route("/api/run", run, methods=["POST"]),
    Route("/api/state", state),
    Route("/api/sql", sql, methods=["POST"]),
    Route("/api/catalog", catalog),
    Route("/api/tool", tool),
    Route("/api/docs", docs),
    Route("/api/doc", doc),
    Route("/api/ask_docs", ask_docs, methods=["POST"]),
    Route("/api/mock", mock),
    Route("/api/evals", evals),
    Route("/api/tests", run_tests, methods=["POST"]),
    Mount("/static", StaticFiles(directory=STATIC), name="static"),
    Mount("/docs", StaticFiles(directory=config.ROOT / "docs"), name="docs"),
])


def main() -> None:
    import uvicorn
    port = int(os.getenv("SWITCHBOARD_PORT", "8765"))
    print("Loading the catalog, indexes and models (first start downloads ~200 MB of local models)...", flush=True)
    sb()
    threading.Thread(target=quota, daemon=True).start()
    print(f"Switchboard console: http://127.0.0.1:{port}", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
