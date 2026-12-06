"""The Executor: runs one plan step against the 1-5 tools it is bound to. It cannot see any other tool.

Order of work for a step:
  1. bind inputs by code: explicit inputs, ref(rN).field references, values pulled from the user's
     words, resolved dates, account defaults, and request builders for the busiest endpoints
  2. only if required inputs are still missing: ask the executor model, showing it the trimmed schema
  3. the Guard decides: run, ask the user, or block
  4. call through the gateway; follow pages for reads; fan out for_each steps in code
  5. 400/422: look the error up in the docs, correct once, retry once. Business refusals are not retried.
  6. store the response as a workspace table and return a short handle, never the payload
"""
from __future__ import annotations

import json
import re

from .. import config
from ..events import emit
from ..catalog.store import Catalog
from ..guard import guard as G
from ..guard.ledger import Ledger
from ..workspace import Workspace
from .builders import build
from .gateway import CircuitOpen, Gateway
from langsmith import traceable  # a no-op unless LANGSMITH_TRACING=true and a key are set

BUSINESS_ERRORS = {"INVOICE_ALREADY_SENT", "CANNOT_DELETE_INVOICE", "CANNOT_CANCEL_DRAFT", "INVALID_INVOICE_STATUS",
                   "REFUND_AMOUNT_EXCEEDED", "INSTRUMENT_DECLINED", "INSUFFICIENT_FUNDS", "RECIPIENT_REQUIRED"}


def trimmed_schema(schema: dict, known: dict) -> dict:
    """Required fields plus the ones the request mentions. Nested objects open only when required."""
    params = [p for p in schema.get("params", []) if p.get("required") or p["name"] in known]
    body = schema.get("body") or {}

    def slim(node, depth=0):
        if not isinstance(node, dict) or depth > 2:
            return {"type": node.get("type", "object") if isinstance(node, dict) else "string"}
        props = node.get("properties") or {}
        req = node.get("required") or []
        keep = {k: slim(v, depth + 1) for k, v in props.items() if k in req or k in known}
        return {"type": node.get("type", "object"), **({"properties": keep} if keep else {}), **({"required": req} if req else {})}

    return {"params": [{k: p[k] for k in ("name", "in", "required", "type", "enum") if k in p} for p in params],
            **({"body": slim(body)} if body else {})}


def step_refs(expr, ctx: dict):
    """ref(step1).id -> ref(r3).id, using which result table each plan step produced."""
    if not isinstance(expr, str):
        return expr
    return re.sub(r"ref\(step(\d+)\)", lambda m: f"ref({(ctx.get('step_results') or {}).get(int(m.group(1)), 'step' + m.group(1))})", expr)


class Executor:
    def __init__(self, catalog: Catalog, gateway: Gateway | None = None, ledger: Ledger | None = None, llm=None, knowledge=None):
        self.cat = catalog
        self.gateway = gateway or Gateway()
        self.ledger = ledger or Ledger()
        self.llm = llm
        self.knowledge = knowledge

    # ------------------------------------------------------------------ 1. binding by code
    def bind(self, card: dict, schema: dict, inputs: dict, ctx: dict, ws: Workspace) -> dict:
        known = {**ctx.get("known", {}), **{k: v for k, v in inputs.items() if not str(v).startswith("ref(")}}
        args = {}
        for k, v in inputs.items():                     # references to earlier results, resolved by code
            if isinstance(v, str) and v.startswith("ref("):
                args[k] = ws.ref(v)
        built = build(card["op"], known, ctx)
        if built:
            args = {**built, **args}
        for p in schema.get("params", []):
            name = p["name"]
            if name in args:
                continue
            need = next((n for n in card.get("needs", []) if name in ("id", n) or n.startswith(name)), None) if p.get("in") == "path" else None
            for cand in (name, need, f"{card['object']}_id" if p.get("in") == "path" else None):
                if cand and cand in known:
                    args[name] = known[cand]
                    break
            if name not in args and p.get("in") == "path" and need:
                # take it from the latest result that has it
                for tbl in reversed(list(ws.meta)):
                    cols = ws.meta[tbl]["columns"]
                    col = need if need in cols else ("id" if "id" in cols else None)
                    if col and ws.meta[tbl]["rows"] == 1:
                        args[name] = ws.ref(f"ref({tbl}).{col}")
                        break
        if "body" in inputs and isinstance(inputs["body"], dict) and "body" not in args:
            args["body"] = inputs["body"]
        for k, v in inputs.items():                     # plain inputs that name a real parameter
            if k not in args and any(p["name"] == k for p in schema.get("params", [])):
                args[k] = v
        return args

    def missing(self, schema: dict, args: dict, for_each: bool) -> list[str]:
        out = [p["name"] for p in schema.get("params", []) if p.get("required") and args.get(p["name"]) in (None, "")]
        return [] if for_each and len(out) == 1 else out

    # ------------------------------------------------------------------ 2. model fill (only when code could not)
    def fill_with_model(self, card, schema, args, ctx, step_goal) -> dict:
        skill = next((s for s in self.cat.skills if s["id"].split(".")[-1] in card["family"] or card["family"] in s["id"]), None)
        prompt = config.prompt("executor").format(
            tool=card["id"], does=card["does"], method=card["method"], path=card["path"], goal=step_goal,
            schema=json.dumps(trimmed_schema(schema, ctx.get("known", {})))[:3000], known=json.dumps(ctx.get("known", {})),
            args=json.dumps(args, default=str)[:1500], skill=(skill or {}).get("body", "none")[:800])
        out = self.llm.json(role="executor", prompt=prompt)
        filled = out.get("args", out) if isinstance(out, dict) else {}
        return {**filled, **args}                       # code-bound values always win over the model's

    # ------------------------------------------------------------------ the step
    @traceable(name="Executor", run_type="chain")
    def run(self, step: dict, inputs: dict, ctx: dict, ws: Workspace, approved: bool = False, result_name: str = "r1") -> dict:
        card = self.cat.by_id[step["tool"]]
        schema = self.cat.schema(card["id"]) or {"params": card.get("params", [])}
        thread, user = ctx["thread_id"], ctx.get("user_id", "demo-user")
        inputs = {k: step_refs(v, ctx) for k, v in inputs.items()}
        args = self.bind(card, schema, inputs, ctx, ws)

        for_each_vals = None
        if step.get("for_each"):
            fe = step_refs(step["for_each"], ctx)
            src = fe if str(fe).startswith("ref(r") else None
            if src is None:   # "ref(step1).items.dispute_id"-style or free text: use the latest multi-row result
                tbl = next((t for t in reversed(list(ws.meta)) if ws.meta[t]["rows"] >= 1), None)
                need = (card.get("needs") or [f"{card['object']}_id"])[0]
                col = None if tbl is None else (need if need in ws.meta[tbl]["columns"] else ("id" if "id" in ws.meta[tbl]["columns"] else None))
                src = f"ref({tbl}).{col}[]" if col else None
            for_each_vals = ws.ref(src) if src else []

        miss = self.missing(schema, args, for_each_vals is not None)
        emit("executor", "bind", f"Filled the inputs for {card['id']}", tool=card["id"], method=card["method"], path=card["path"],
             inputs_given=inputs, args=args, for_each=for_each_vals, still_missing=miss)
        if miss and self.llm is not None:
            try:
                args = self.fill_with_model(card, schema, args, ctx, step.get("why") or ctx.get("goal", ""))
                miss = self.missing(schema, args, for_each_vals is not None)
                emit("executor", "model_fill", f"The Executor's model filled the remaining inputs for {card['id']}", args=args, still_missing=miss)
            except Exception as exc:
                miss = miss + [f"(model unavailable: {type(exc).__name__})"]
        if miss:
            return {"status": "missing", "tool": card["id"], "missing": miss}

        prov = G.Provenance(user_text=ctx.get("user_text", ""), result_values=ws.values(), account=ctx.get("account", {}),
                            code_values={str(v).lower() for v in (ctx.get("period") or {}).values()} | {str(v).lower() for v in (for_each_vals or [])})
        fan_param = next((p["name"] for p in schema.get("params", []) if p.get("in") == "path"), "id")
        check_args = {**args, fan_param: for_each_vals[0]} if for_each_vals else args   # check a real per-item call
        if for_each_vals is not None and not for_each_vals:
            return {"status": "ok", "tool": card["id"], "result": None, "handle": "nothing to do: the earlier step returned no items"}
        decision = G.check(card, schema, check_args, prov, thread, approved=approved, fan_out=len(for_each_vals or [1]))
        emit("guard", "decision", f"{ {'run': 'Allowed', 'ask': 'Approval needed for', 'block': 'Blocked'}.get(decision.action, decision.action)} {card['id']} ({decision.tier})", tool=card["id"], tier=decision.tier,
             action=decision.action, reasons=decision.reasons, idempotency_key=decision.idempotency_key, approved=approved,
             card=decision.card, args=check_args, fan_out=len(for_each_vals or [1]),
             sources={"user_text": ctx.get("user_text", "")[:300], "result_values": sorted(ws.values())[:40], "account": ctx.get("account", {})})
        self.ledger.write(thread, user, card["id"], decision.tier, decision.action, "; ".join(decision.reasons), args, decision.idempotency_key,
                          approved_by=user if approved else None)
        if decision.action == "block":
            return {"status": "blocked", "tool": card["id"], "tier": decision.tier, "reasons": decision.reasons}
        if decision.action == "ask":
            return {"status": "needs_approval", "tool": card["id"], "tier": decision.tier, "card": decision.card, "args": args}

        try:
            if for_each_vals is not None:
                param = fan_param
                items, errors = [], []
                for v in for_each_vals[: config.policy("limits")["max_fan_out"]]:
                    st, body = self._call(card, schema, {**args, param: v}, ctx, decision.idempotency_key and f"{decision.idempotency_key}-{v}")
                    (items if st < 300 else errors).append(body if st < 300 else {"id": v, "status": st, **body})
                payload = {"items": items}
                status = 200 if items or not errors else errors[0].get("status", 500)
                if errors and not items:
                    return self._error(card, status, errors[0], args, ctx, ws, step, result_name, approved)
            else:
                status, payload = self._call(card, schema, args, ctx, decision.idempotency_key)
                if status >= 400:
                    return self._error(card, status, payload, args, ctx, ws, step, result_name, approved)
                payload = self._follow_pages(card, schema, args, ctx, status, payload)
        except CircuitOpen as exc:
            self.ledger.write(thread, user, card["id"], decision.tier, "error", str(exc))
            return {"status": "unavailable", "tool": card["id"], "reason": str(exc)}

        self.ledger.write(thread, user, card["id"], decision.tier, "ok", f"HTTP {status}", None, decision.idempotency_key)
        ws.add(result_name, payload if payload else {"status": "done", "http_status": status})
        m = ws.meta[result_name]
        emit("workspace", "table", f"Saved {m['rows']} row{'s' if m['rows'] != 1 else ''} from {card['id']} as table {result_name}", table=result_name, rows=m["rows"],
             columns=m["columns"], preview=m["preview"][:5], handle_shown_to_model=ws.handle(result_name))
        return {"status": "ok", "tool": card["id"], "tier": decision.tier, "result": result_name, "http_status": status,
                "handle": ws.handle(result_name), "payload": payload}

    # ------------------------------------------------------------------ helpers
    def _call(self, card, schema, args, ctx, key):
        return self.gateway.call(card, schema, args, key)

    def _follow_pages(self, card, schema, args, ctx, status, payload, max_pages: int = 20):
        if card["method"] != "GET" or not isinstance(payload, dict) or payload.get("total_pages", 1) <= 1:
            return payload
        list_key = next((k for k, v in payload.items() if isinstance(v, list) and k != "links"), None)
        for page in range(2, min(payload["total_pages"], max_pages) + 1):
            st, more = self._call(card, schema, {**args, "page": page}, ctx, None)
            if st >= 300:
                break
            payload[list_key] = payload.get(list_key, []) + more.get(list_key, [])
        payload["pages_read"] = min(payload["total_pages"], max_pages)
        return payload

    def _error(self, card, status, body, args, ctx, ws, step, result_name, approved):
        issue = ((body.get("details") or [{}])[0] or {}).get("issue", "") if isinstance(body, dict) else ""
        name = body.get("name", "") if isinstance(body, dict) else ""
        self.ledger.write(ctx["thread_id"], ctx.get("user_id", "demo-user"), card["id"], card.get("risk"), "error", f"{status} {name} {issue}", args)
        if issue in BUSINESS_ERRORS or status in (403, 404):
            return {"status": "refused", "tool": card["id"], "http_status": status, "error": issue or name, "message": body.get("message", "")}
        if status in (400, 422) and not ctx.get("_retried") and self.llm is not None:
            hint = ""
            if self.knowledge is not None:
                try:
                    hint = self.knowledge.ask(f"What does PayPal error {issue or name} mean for {card['op']}?", max_rounds=1).get("answer", "")
                except Exception:
                    hint = ""
            try:
                prompt = config.prompt("executor_fix").format(tool=card["id"], error=json.dumps(body)[:800], args=json.dumps(args, default=str)[:1500], hint=hint[:600])
                fixed = self.llm.json(role="executor", prompt=prompt)
                new_inputs = fixed.get("args", fixed)
                return self.run(step, new_inputs, {**ctx, "_retried": True}, ws, approved, result_name)
            except Exception:
                pass
        return {"status": "error", "tool": card["id"], "http_status": status, "error": issue or name, "message": body.get("message", "") if isinstance(body, dict) else str(body)}
