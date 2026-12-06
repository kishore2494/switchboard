"""System Search: questions about the system itself. Two stores, fixed queries, no model.

    "What tools are available for managing invoices?"  -> catalog, filtered to that family
    "What's the status of my last request?"           -> ledger, latest thread for this user
    "What did you do for me yesterday?"                -> ledger, by date
    "Why did my refund fail?"                          -> ledger error rows (+ the Knowledge Agent for the code)

The catalog is the one the Tool Finder searches, so "what can you do?" always matches what the
agent can really do. The ledger is the Guard's audit trail. One source of truth for each.
"""
from __future__ import annotations

import datetime as dt

from .events import emit
import re
import time
from collections import defaultdict

from . import config
from .catalog.store import Catalog
from .guard.ledger import Ledger
from langsmith import traceable  # a no-op unless LANGSMITH_TRACING=true and a key are set


class SystemSearch:
    def __init__(self, catalog: Catalog, ledger: Ledger, finder=None, knowledge=None):
        self.cat, self.ledger, self.finder, self.knowledge = catalog, ledger, finder, knowledge

    @traceable(name="System Search", run_type="chain")
    def search(self, query: str, user_id: str = "demo-user", thread_id: str | None = None) -> dict:
        out = self._search(query, user_id, thread_id)
        emit("system", "search", {"capabilities": "Listed the matching tools from the catalog", "status": "Read the latest request from the audit log", "history": "Read the day's requests from the audit log", "failures": "Read failed and blocked calls from the audit log"}.get(out.get("kind"), "System search answered"), query=query, result=out)
        return out

    def _search(self, query: str, user_id: str = "demo-user", thread_id: str | None = None) -> dict:
        q = query.lower()
        if re.search(r"\b(status|last request|still waiting|pending|approval)\b", q):
            return self.status(user_id, thread_id)
        if re.search(r"\b(why|fail|failed|error|went wrong)\b", q):
            return self.failures(user_id, query)
        if re.search(r"\b(yesterday|today|did you do|history|what have you done|audit|who approved)\b", q):
            return self.history(user_id, q)
        return self.capabilities(query)

    # ------------------------------------------------------------------ catalog
    def capabilities(self, query: str) -> dict:
        fams = {c["family"] for c in self.cat.cards if c["service"] == "paypal"}
        words = set(re.findall(r"[a-z]+", query.lower()))
        alias = {"invoice": "invoicing", "invoices": "invoicing", "bill": "invoicing", "dispute": "disputes", "chargeback": "disputes",
                 "refund": "payments", "refunds": "payments", "payment": "payments", "transaction": "reporting", "transactions": "reporting",
                 "sales": "reporting", "subscription": "subscriptions", "payout": "payouts", "webhook": "notifications", "order": "checkout"}
        family = next((alias[w] for w in words if w in alias), None) or next((f for f in fams if f in words), None)
        if family:
            tools = [c for c in self.cat.cards if c["service"] == "paypal" and c["family"] == family]
        elif self.finder is not None:
            ids, _, _ = self.finder.shortlist(query, k=12, expand=False)
            tools = [self.cat.by_id[i] for i in ids]
        else:
            tools = []
        by_action = defaultdict(list)
        for c in tools:
            by_action[c["action"]].append(c)
        lines = [f"{len(tools)} tools{' for ' + family if family else ''}:"]
        for action, cs in sorted(by_action.items()):
            lines.append(f"- {action}: " + ", ".join(f"{c['op']} ({c['risk']})" for c in cs))
        if not family:
            services = sorted({c["service"] for c in self.cat.cards})
            lines.append(f"Catalog: {len(self.cat.cards)} tools across {', '.join(services)}.")
        return {"kind": "capabilities", "family": family, "count": len(tools), "text": "\n".join(lines),
                "tools": [{"id": c["id"], "does": c["does"], "risk": c["risk"]} for c in tools]}

    # ------------------------------------------------------------------ ledger
    def status(self, user_id: str, thread_id: str | None) -> dict:
        if thread_id is None:
            last = self.ledger.query("SELECT thread_id FROM ledger WHERE user_id=? ORDER BY ts DESC LIMIT 1", (user_id,))
            if not last:
                return {"kind": "status", "text": "No requests recorded yet."}
            thread_id = last[0]["thread_id"]
        rows = self.ledger.query("SELECT ts, tool_id, tier, decision, detail FROM ledger WHERE thread_id=? ORDER BY ts", (thread_id,))
        lines = [f"Request {thread_id}: {len(rows)} recorded events."]
        for r in rows[-10:]:
            lines.append(f"- {time.strftime('%H:%M:%S', time.localtime(r['ts']))} {(r['tool_id'] or '').replace('paypal.', '')} "
                         f"[{r['tier']}] {r['decision']}{': ' + r['detail'] if r['detail'] else ''}")
        waiting = [r for r in rows if r["decision"] == "ask"]
        done_after = {r["tool_id"] for r in rows if r["decision"] in ("ok", "approved", "rejected")}
        if any(w["tool_id"] not in done_after for w in waiting):
            lines.append("Waiting for your approval.")
        return {"kind": "status", "thread_id": thread_id, "events": rows[-10:], "text": "\n".join(lines)}

    def history(self, user_id: str, q: str) -> dict:
        today = config.today()
        day = today - dt.timedelta(days=1) if "yesterday" in q else today
        start = time.mktime(dt.datetime(day.year, day.month, day.day).timetuple())
        rows = self.ledger.query("SELECT ts, tool_id, tier, decision, approved_by FROM ledger WHERE user_id=? AND ts>=? AND ts<? "
                                 "AND decision IN ('ok','approved','rejected','block') ORDER BY ts", (user_id, start, start + 86400))
        lines = [f"{len(rows)} actions on {day.isoformat()}:"] + [
            f"- {(r['tool_id'] or '').replace('paypal.', '')} [{r['tier']}] {r['decision']}" + (f", approved by {r['approved_by']}" if r["approved_by"] else "")
            for r in rows[:20]]
        return {"kind": "history", "date": day.isoformat(), "events": rows, "text": "\n".join(lines)}

    def failures(self, user_id: str, query: str) -> dict:
        rows = self.ledger.query("SELECT ts, tool_id, detail FROM ledger WHERE user_id=? AND decision IN ('error','block') ORDER BY ts DESC LIMIT 5", (user_id,))
        if not rows:
            return {"kind": "failures", "text": "No failed or blocked calls recorded."}
        r = rows[0]
        text = f"Last problem: {(r['tool_id'] or '').replace('paypal.', '')}: {r['detail']}"
        code = re.search(r"\b[A-Z][A-Z0-9_]{4,}\b", r["detail"] or "")
        if code and self.knowledge is not None:
            explained = self.knowledge.ask(f"What does {code.group(0)} mean and what should I do?", max_rounds=2)
            text += f"\nWhat it means: {explained['answer']}"
        return {"kind": "failures", "events": rows, "text": text}
