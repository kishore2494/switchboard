"""The Orchestrator as a LangGraph state graph.

    intake -> orchestrate -> {find | execute | query_results | ask_user | search_docs | search_system | answer}
                  ^                |
                  +----------------+   (every ability returns to orchestrate, until answer)

* State is saved after every node (SQLite checkpointer). A question or an approval is an interrupt:
  the run stops and can resume hours later, on another machine, from the same point.
* "Guard before every call" is a property of the wiring: the only path to PayPal is execute -> Executor -> Guard.
* Fast paths skip model calls: a strong saved-workflow match skips the Finder's model, and a single
  high-confidence read-only step skips the plan review.
* The Orchestrator's context is rebuilt every turn from state: summary, last turns, plan, result
  handles and the last few observations. It never accumulates schemas or payloads.
"""
from __future__ import annotations

import json
import operator
import re
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .. import config
from ..dates import resolve_period
from ..executor.builders import extract_known
from ..llm import LLMUnavailable, extract_json
from ..workspace import Workspace
from .abilities import ABILITY_TOOLS, ANSWER_TOOL


class SBState(TypedDict, total=False):
    thread_id: str
    user_id: str
    messages: Annotated[list[dict], operator.add]   # user / assistant turns
    goal: str
    known: dict
    period: dict | None
    plan: list[dict]
    plan_meta: dict
    results: dict
    scratch: list[dict]          # recent actions and observations
    pending: dict | None
    next: dict | None
    steps_used: int
    final: str | None


def _observe(state: SBState, action: str, text: str) -> list[dict]:
    return (state.get("scratch") or [])[-7:] + [{"action": action, "observation": text[:700]}]


class OrchestratorGraph:
    def __init__(self, llm, finder, executor, knowledge, system_search, account: dict):
        self.llm, self.finder, self.executor = llm, finder, executor
        self.knowledge, self.system, self.account = knowledge, system_search, account
        self.max_steps = config.models()["limits"]["max_steps_per_request"]
        self.system_prompt = config.prompt("orchestrator")

    # ------------------------------------------------------------------ nodes
    def intake(self, state: SBState) -> dict:
        text = next((m["content"] for m in reversed(state["messages"]) if m["role"] == "user"), "")
        known = {**(state.get("known") or {}), **extract_known(text)}
        return {"known": known, "period": resolve_period(text) or state.get("period"), "steps_used": 0, "final": None,
                "pending": None, "next": None, "scratch": [], "plan": [], "plan_meta": {}, "goal": text}

    def _context(self, state: SBState) -> str:
        turns = state["messages"][-6:]
        ws = Workspace(state.get("results") or {})
        plan = state.get("plan") or []
        parts = ["Conversation (latest last):"] + [f"{m['role']}: {m['content'][:400]}" for m in turns]
        parts.append(f"Known values (from the user's words, extracted by code): {json.dumps(state.get('known') or {})}")
        if state.get("period"):
            p = state["period"]
            parts.append(f"period (resolved by code): {p['label']}: {p['start']} to {p['end']}")
        if plan:
            meta = state.get("plan_meta") or {}
            parts.append(f"Current plan (confidence {meta.get('confidence')}, missing: {meta.get('missing') or 'nothing'}):")
            for i, s in enumerate(plan):
                parts.append(f"  {i}. {s['tool']} [{s['risk']}] {s.get('status', 'todo')}"
                             f"{' -> ' + s['result'] if s.get('result') else ''}{' for each item' if s.get('for_each') else ''}")
        skills = [self.finder.cat.skill_by_id[s] for s in (state.get("plan_meta") or {}).get("skills", [])
                  if s in self.finder.cat.skill_by_id]
        if skills:   # progressive disclosure: domain rules arrive only with a plan that needs them
            parts.append("Skill notes for this request (follow them):")
            parts += [f"  {s['body'][:600]}" for s in skills]
        if ws.meta:
            parts.append("Result tables (query them with query_results):")
            parts += [f"  {ws.handle(n)}" for n in ws.meta]
        if state.get("scratch"):
            parts.append("Recent steps:")
            parts += [f"  {s['action']} -> {s['observation']}" for s in state["scratch"][-6:]]
        parts.append(f"Steps used: {state.get('steps_used', 0)} of {self.max_steps}. Choose the next ability.")
        return "\n".join(parts)

    def orchestrate(self, state: SBState) -> dict:
        used = state.get("steps_used", 0) + 1
        if used > self.max_steps:
            return {"next": {"name": "answer", "args": {"text": self._progress_summary(state, "I stopped at the step limit.")}}, "steps_used": used}
        msgs = [{"role": "system", "content": self.system_prompt}, {"role": "user", "content": self._context(state)}]
        try:
            out = self.llm.chat("orchestrator", msgs, tools=ABILITY_TOOLS + [ANSWER_TOOL])
        except LLMUnavailable as exc:
            return {"next": {"name": "answer", "args": {"text": self._progress_summary(state, f"The model is unavailable ({exc}).")}}, "steps_used": used}
        if out["tool_calls"]:
            call = out["tool_calls"][0]
            nxt = {"name": call["name"], "args": call.get("args") or {}}
        else:
            try:   # some free models write the call as JSON text instead of a tool call
                j = extract_json(out["content"])
                nxt = {"name": j.get("name") or j.get("ability") or "answer", "args": j.get("args") or j.get("arguments") or {}}
            except ValueError:
                nxt = {"name": "answer", "args": {"text": re.sub(r"<think>.*?</think>", "", out["content"] or "", flags=re.S).strip()}}
        if nxt["name"] not in {t["function"]["name"] for t in ABILITY_TOOLS} | {"answer"}:
            nxt = {"name": "answer", "args": {"text": str(nxt["args"].get("text") or out["content"] or "")}}
        return {"next": nxt, "steps_used": used}

    def find(self, state: SBState) -> dict:
        a = state["next"]["args"]
        known = {**(state.get("known") or {}), **{k: v for k, v in (a.get("known") or {}).items() if v not in (None, "")}}
        goal = a.get("goal") or state.get("goal", "")
        user_words = next((m["content"] for m in reversed(state["messages"]) if m["role"] == "user"), "")
        also = (user_words,) if user_words and user_words != goal else ()
        exclude = tuple(self.finder.cat.resolve_name(x) or x for x in a.get("exclude") or [])
        shortcut = self._workflow_shortcut(goal, also) and not a.get("feedback")
        res = self.finder.find(goal, a.get("reasoning", ""), known, a.get("wished_tool"), a.get("feedback"), exclude,
                               use_llm=not shortcut, also=also)
        plan = [{**s, "status": "todo"} for s in res.steps]
        text = "; ".join(f"{i}. {self.finder.cat.short(s['tool'])} [{s['risk']}]{' for each' if s.get('for_each') else ''}" for i, s in enumerate(plan))
        obs = f"plan: {text or 'none'} | missing: {res.missing or 'nothing'} | confidence {res.confidence:.2f} | chooser {res.chooser}" + \
              (f" | workflow {res.workflow}" if res.workflow else "")
        return {"plan": plan, "plan_meta": res.to_dict(), "known": known, "goal": goal, "scratch": _observe(state, "find", obs)}

    def _workflow_shortcut(self, goal: str, also: tuple = ()) -> bool:
        """A strong saved-workflow match beats a fresh plan: skip the Finder's model call."""
        self.finder.shortlist(goal, k=10, expand=False, also=also)
        return self.finder.last_top_is_workflow

    def route_after_find(self, state: SBState) -> str:
        plan, meta = state.get("plan") or [], state.get("plan_meta") or {}
        fast = len(plan) == 1 and plan[0]["risk"] == "R0" and meta.get("confidence", 0) >= 0.7 and not meta.get("missing")
        if fast:   # one read-only step, high confidence: skip the plan review
            state["next"] = {"name": "execute", "args": {"step": 0}}
            return "execute"
        return "orchestrate"

    def execute(self, state: SBState) -> dict:
        a = (state.get("next") or {}).get("args") or {}
        plan = [dict(s) for s in state.get("plan") or []]
        if not plan:
            return {"scratch": _observe(state, "execute", "no plan: call find first")}
        idx = a.get("step")
        if not isinstance(idx, int) or not 0 <= idx < len(plan):
            idx = next((i for i, s in enumerate(plan) if s.get("status") != "done"), 0)
        return self._run_step(state, plan, idx, a.get("inputs") or {}, approved=False)

    def _run_step(self, state: SBState, plan: list[dict], idx: int, inputs: dict, approved: bool) -> dict:
        results = dict(state.get("results") or {})
        ws = Workspace(results)
        name = f"r{len(results) + 1}"
        ctx = {"thread_id": state["thread_id"], "user_id": state.get("user_id", "demo-user"), "known": state.get("known") or {},
               "period": state.get("period"), "account": self.account, "goal": state.get("goal", ""),
               "user_text": " \n".join(m["content"] for m in state["messages"] if m["role"] == "user"),
               "step_results": {i + 1: s.get("result") for i, s in enumerate(plan) if s.get("result")}}
        out = self.executor.run(plan[idx], inputs, ctx, ws, approved=approved, result_name=name)
        step = plan[idx]
        upd: dict[str, Any] = {}
        if out["status"] == "ok":
            step["status"], step["result"] = "done", out.get("result")
            if out.get("result"):
                results[out["result"]] = out["payload"]
            obs = f"step {idx} {self.finder.cat.short(step['tool'])} ok: {out['handle']}"
        elif out["status"] == "needs_approval":
            step["status"] = "awaiting approval"
            upd["pending"] = {"kind": "approval", "step": idx, "inputs": inputs, "card": out["card"], "tool": out["tool"], "tier": out["tier"]}
            obs = f"step {idx} needs the user's approval"
        else:
            step["status"] = out["status"]
            detail = out.get("reasons") or out.get("missing") or f"{out.get('error', '')} {out.get('message', '')}".strip()
            obs = f"step {idx} {self.finder.cat.short(step['tool'])} {out['status']}: {detail}"
        return {**upd, "plan": plan, "results": results, "scratch": _observe(state, f"execute {idx}", obs)}

    def route_after_execute(self, state: SBState) -> str:
        return "approve" if (state.get("pending") or {}).get("kind") == "approval" else "orchestrate"

    def approve(self, state: SBState) -> dict:
        p = state["pending"]
        decision = interrupt({"kind": "approval", "card": p["card"], "tool": p["tool"], "tier": p["tier"]})
        approved = bool(decision.get("approved")) if isinstance(decision, dict) else bool(decision)
        by = decision.get("by", state.get("user_id", "demo-user")) if isinstance(decision, dict) else state.get("user_id", "demo-user")
        self.executor.ledger.write(state["thread_id"], by, p["tool"], p["tier"], "approved" if approved else "rejected", approved_by=by)
        plan = [dict(s) for s in state["plan"]]
        if not approved:
            plan[p["step"]]["status"] = "declined"
            return {"pending": None, "plan": plan, "scratch": _observe(state, "approval", "the user declined; do not retry this step")}
        upd = self._run_step({**state, "pending": None}, plan, p["step"], p["inputs"], approved=True)
        return {"pending": None, **upd}

    def query_results(self, state: SBState) -> dict:
        sql = state["next"]["args"].get("sql", "")
        try:
            out = Workspace(state.get("results") or {}).query(sql)
            rows = [[round(v, 2) if isinstance(v, float) else v for v in r] for r in out["rows"][:20]]
            obs = f"columns {out['columns']} rows {json.dumps(rows, default=str)}"
        except Exception as exc:
            obs = f"SQL error: {str(exc)[:300]}"
        return {"scratch": _observe(state, f"query_results: {sql[:200]}", obs)}

    def ask_user(self, state: SBState) -> dict:
        q = state["next"]["args"].get("question") or "Could you tell me more?"
        reply = interrupt({"kind": "question", "text": q})
        reply = str(reply.get("text", "") if isinstance(reply, dict) else reply)
        known = {**(state.get("known") or {}), **extract_known(reply)}
        return {"messages": [{"role": "assistant", "content": q}, {"role": "user", "content": reply}], "known": known,
                "period": state.get("period") or resolve_period(reply), "scratch": _observe(state, "ask_user", f"user answered: {reply[:200]}")}

    def search_docs(self, state: SBState) -> dict:
        q = state["next"]["args"].get("question", "")
        out = self.knowledge.ask(q)
        return {"scratch": _observe(state, f"search_docs: {q[:120]}", f"{out['answer']} | sources: {out['citations']}")}

    def search_system(self, state: SBState) -> dict:
        q = state["next"]["args"].get("query", "")
        out = self.system.search(q, state.get("user_id", "demo-user"))
        return {"scratch": _observe(state, f"search_system: {q[:120]}", out["text"])}

    def answer(self, state: SBState) -> dict:
        text = (state.get("next") or {}).get("args", {}).get("text") or self._progress_summary(state, "")
        return {"final": text, "messages": [{"role": "assistant", "content": text}]}

    def _progress_summary(self, state: SBState, lead: str) -> str:
        done = [f"{self.finder.cat.short(s['tool'])}: {s.get('status')}" for s in state.get("plan") or []]
        return (lead + " " + (f"Progress: {'; '.join(done)}." if done else "Nothing was executed.")).strip()

    # ------------------------------------------------------------------ wiring
    def route(self, state: SBState) -> str:
        return (state.get("next") or {}).get("name", "answer")

    def build(self, checkpointer=None):
        g = StateGraph(SBState)
        for name in ("intake", "orchestrate", "find", "execute", "approve", "query_results", "ask_user", "search_docs", "search_system", "answer"):
            g.add_node(name, getattr(self, name))
        g.add_edge(START, "intake")
        g.add_edge("intake", "orchestrate")
        g.add_conditional_edges("orchestrate", self.route, {n: n for n in
                                ("find", "execute", "query_results", "ask_user", "search_docs", "search_system", "answer")})
        g.add_conditional_edges("find", self.route_after_find, {"execute": "execute", "orchestrate": "orchestrate"})
        g.add_conditional_edges("execute", self.route_after_execute, {"approve": "approve", "orchestrate": "orchestrate"})
        for n in ("approve", "query_results", "ask_user", "search_docs", "search_system"):
            g.add_edge(n, "orchestrate")
        g.add_edge("answer", END)
        return g.compile(checkpointer=checkpointer)
