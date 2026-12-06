"""The Tool Finder: goal + reasoning in, a short ordered plan out. It can find tools; it cannot run them.

    0 scope    code       drop tools this user may not use
    1 recall   code       BM25 + embeddings + the "wished-for tool", fused   (~2,000 -> 30)
    2 expand   code       add producers of the ids those tools need         (30 -> ~36)
    3 choose   small LLM  pick 1-5 tools in order from ~36 compact cards    (36 -> 1-5)
    4 cover    code       does every required input have a source?          (plan or "missing")

Without a model (or when the model fails) stage 3 falls back to a rule: a strongly matching saved
workflow, else the top tool plus whatever produces the ids it needs. That fallback is also set-up C
of the proof ("search only").
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .. import config
from ..events import emit
from ..catalog.enrich import compact
from ..catalog.store import Catalog
from .index import HybridIndex, rerank
from langsmith import traceable  # a no-op unless LANGSMITH_TRACING=true and a key are set

RISK_ORDER = ["R0", "R1", "R2", "R3", "R4"]


ACTION_VERBS = {"refund", "send", "cancel", "create", "delete", "pay", "capture", "void", "remind", "accept", "update", "issue"}

@dataclass
class Scope:
    """What this user may use. In production this comes from the tenant's permission table."""
    services: set[str] | None = None        # None = all
    max_risk: str = "R4"
    disabled: set[str] = field(default_factory=set)

    def allows(self, card: dict) -> bool:
        return ((self.services is None or card["service"] in self.services)
                and RISK_ORDER.index(card.get("risk", "R0")) <= RISK_ORDER.index(self.max_risk)
                and card["id"] not in self.disabled)


@dataclass
class FinderResult:
    steps: list[dict]
    missing: list[str]
    confidence: float
    shortlist: list[str]
    workflow: str | None = None
    skills: list[str] = field(default_factory=list)
    chooser: str = "rule"            # "llm" or "rule"
    trace: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"steps": self.steps, "missing": self.missing, "confidence": round(self.confidence, 2),
                "workflow": self.workflow, "skills": self.skills, "chooser": self.chooser,
                "shortlist_size": len(self.shortlist)}


class ToolFinder:
    def __init__(self, catalog: Catalog, index: HybridIndex, llm=None, use_rerank: bool = False, prefer: tuple = ()):
        self.cat = catalog
        self.index = index
        self.llm = llm
        # The cross-encoder re-ranker is off by default: measured on our eval it LOWERED top-5 by 4-5 points
        # (evals/results/retrieval_with_reranker.log). ms-marco models are trained on web passages, not API cards.
        self.use_rerank = use_rerank
        # Account context: services this merchant uses by default. A soft vote in the fusion, never a filter.
        self.prefer = tuple(prefer)
        self.last_top_is_workflow = False

    def _rerank_text(self, eid: str) -> str:
        if eid in self.cat.by_id:
            c = self.cat.by_id[eid]
            return f"{c['service']} {c['op'].replace('.', ' ')}: {c['does']} {c.get('detail', '')[:120]} e.g. {'; '.join(c['ask_like'][:2])}"
        if eid in self.cat.wf_by_id:
            w = self.cat.wf_by_id[eid]
            return f"workflow: {w['does']} e.g. {'; '.join(w.get('ask_like', [])[:2])}"
        return self.cat.skill_by_id[eid]["summary"]

    # ------------------------------------------------------------------ stages 0-2
    def shortlist(self, goal: str, reasoning: str = "", wished: str | None = None, k: int = 30,
                  scope: Scope | None = None, exclude: tuple = (), expand: bool = True, also: tuple = ()) -> tuple[list[str], list[str], list[str]]:
        scope = scope or Scope()
        # the Orchestrator's goal, goal + reasoning, the wished-for tool, and the user's own words
        queries = [goal, f"{goal} {reasoning}".strip() if reasoning else "", wished or "", *also]
        ranked = self.index.hybrid([q for q in queries if q], k=k * 3)
        if self.prefer and ranked:
            # one extra ranked list: the same results, preferred services only; it votes like any other list
            pref = [eid for eid, _ in ranked if eid not in self.cat.by_id or self.cat.by_id[eid]["service"] in self.prefer]
            bonus = {eid: 1.0 / (60 + r + 1) for r, eid in enumerate(pref)}
            ranked = sorted(((eid, sc + bonus.get(eid, 0.0)) for eid, sc in ranked), key=lambda x: -x[1])
        if self.use_rerank and ranked:
            pool = [eid for eid, _ in ranked[:30] if not eid.startswith("skill.")]
            scores = rerank(goal, [self._rerank_text(e) for e in pool])
            order = [e for _, e in sorted(zip(scores, pool), key=lambda x: -x[0])]
            ranked = [(e, 0.0) for e in order] + [r for r in ranked if r[0] not in set(pool)]
        self.last_top_is_workflow = bool(ranked) and ranked[0][0].startswith("workflow.")
        tools, workflows, skills = [], [], []
        for eid, _ in ranked:
            if eid.startswith("workflow."):
                workflows.append(eid)
            elif eid.startswith("skill."):
                skills.append(eid)
            elif eid in self.cat.by_id and eid not in exclude and scope.allows(self.cat.by_id[eid]):
                tools.append(eid)
        tools = tools[:k]
        if expand:
            for tid in list(tools):
                for need, producers in self.cat.deps.get(tid, {}).items():
                    for pid in producers[:2]:
                        if pid not in tools and pid in self.cat.by_id and pid not in exclude and scope.allows(self.cat.by_id[pid]):
                            tools.append(pid)
        return tools, workflows[:3], skills[:2]

    # ------------------------------------------------------------------ full funnel
    @traceable(name="Tool Finder", run_type="chain")
    def find(self, goal: str, reasoning: str = "", known: dict | None = None, wished: str | None = None,
             feedback: str | None = None, exclude: tuple = (), scope: Scope | None = None,
             use_llm: bool = True, k: int = 30, pre: tuple | None = None, also: tuple = ()) -> FinderResult:
        known = known or {}
        tools, workflows, skills = pre or self.shortlist(goal, reasoning, wished, k, scope, exclude, also=also)
        trace = {"recall": len(tools), "workflows": workflows, "skills": skills}
        result = None
        if use_llm and self.llm is not None:
            try:
                result = self._choose_llm(goal, reasoning, known, feedback, tools, workflows, skills)
            except Exception as exc:   # a failed small-model call must not sink the request
                trace["llm_error"] = f"{type(exc).__name__}: {exc}"[:200]
        if result is None:
            result = self._choose_rule(goal, known, tools, workflows)
        result.shortlist, result.skills, result.trace = tools, skills, trace | result.trace
        result.missing = list(dict.fromkeys(result.missing + self._cover(result, known)))
        emit("finder", "plan", f"Picked {len(result.steps)} tool{'s' if len(result.steps) != 1 else ''}: {', '.join(self.cat.short(s['tool']) for s in result.steps) or 'none'}",
             goal=goal, known=known, stages={"0 scope": "tools this user may use", "1 recall": f"{len(tools)} tools kept of {len(self.cat.cards):,}",
                                             "2 expand": "producers of needed ids added", "3 choose": result.chooser, "4 cover": result.missing or "every input has a source"},
             shortlist=[{"id": t, "risk": self.cat.by_id[t]["risk"], "does": self.cat.by_id[t]["does"][:90]} for t in tools[:30] if t in self.cat.by_id],
             workflows=workflows, skills=skills, steps=result.steps, missing=result.missing, confidence=result.confidence,
             workflow=result.workflow, model_error=trace.get("llm_error"))
        return result

    # ------------------------------------------------------------------ stage 3, rule
    def _choose_rule(self, goal: str, known: dict, tools: list[str], workflows: list[str]) -> FinderResult:
        if workflows and self.last_top_is_workflow:
            wf = self.cat.wf_by_id[workflows[0]]
            wf_tools = [s["tool"] for s in wf["steps"] if "tool" in s]
            # trust a workflow only if it outranks every single tool and its first tool is near the top
            if wf_tools and wf_tools[0] in tools[:8]:
                steps = [{"tool": t, "risk": self.cat.by_id[t]["risk"], **({"for_each": s["for_each"]} if "for_each" in s else {})}
                         for s in wf["steps"] if (t := s.get("tool")) in self.cat.by_id]
                return FinderResult(steps, [], 0.8, tools, workflow=wf["id"], chooser="rule")
        if not tools:
            return FinderResult([], ["no tool matches this request"], 0.0, tools)
        # the user's verb should be the tool's action: "refund the sale" wants captures.refund, not refunds.get
        verb = (re.match(r"\s*(?:please\s+)?([a-z]+)", goal.lower()) or [None, ""])[1]
        if verb in ACTION_VERBS:
            pick = next((t for t in tools[:30] if self.cat.by_id[t]["op"].split(".")[-1].split("-")[0] == verb), None)
            if pick:
                tools = [pick] + [t for t in tools if t != pick]
        top = self.cat.by_id[tools[0]]
        steps = []
        for need, producers in self.cat.deps.get(top["id"], {}).items():
            if need not in known and not any(v for kk, v in known.items() if need.split("_")[0] in kk):
                if producers and producers[0] in self.cat.by_id:
                    steps.append({"tool": producers[0], "risk": self.cat.by_id[producers[0]]["risk"], "why": f"finds {need}"})
        steps.append({"tool": top["id"], "risk": top["risk"]})
        return FinderResult(steps, [], 0.5, tools, chooser="rule")

    # ------------------------------------------------------------------ stage 3, small model
    def _choose_llm(self, goal, reasoning, known, feedback, tools, workflows, skills) -> FinderResult | None:
        cards = "\n".join(compact(self.cat.by_id[t]) for t in tools)
        wf = "\n".join(f"{w} | {self.cat.wf_by_id[w]['does']} | steps: " +
                       " -> ".join(s.get("tool", "sql") for s in self.cat.wf_by_id[w]["steps"]) for w in workflows) or "none"
        sk = "\n".join(f"{s} | {self.cat.skill_by_id[s]['summary']}" for s in skills) or "none"
        prompt = config.prompt("finder").format(goal=goal, reasoning=reasoning or "-", known=json.dumps(known) if known else "{}",
                                                feedback=feedback or "none", cards=cards, workflows=wf, skills=sk)
        out = self.llm.json(role="finder", prompt=prompt)
        steps = []
        for s in out.get("steps", [])[:5]:
            tid = self.cat.resolve_name(str(s.get("tool", "")))
            if tid and tid in tools:            # a tool the model invents, or one outside the shortlist, is dropped
                steps.append({"tool": tid, "risk": self.cat.by_id[tid]["risk"], "why": str(s.get("why", ""))[:160],
                              **({"for_each": s["for_each"]} if s.get("for_each") else {})})
        if not steps:
            return None
        wf_used = out.get("workflow") if out.get("workflow") in self.cat.wf_by_id else None
        return FinderResult(steps, [str(m) for m in out.get("missing", [])][:5], float(out.get("confidence", 0.6) or 0.6),
                            tools, workflow=wf_used, chooser="llm", trace={"dropped": len(out.get("steps", [])) - len(steps)})

    # ------------------------------------------------------------------ stage 4, coverage
    def _cover(self, result: FinderResult, known: dict) -> list[str]:
        """Each required id must come from the user, an earlier step, or the account. Otherwise it is missing."""
        missing, produced = [], set()
        known_keys = {k.lower() for k in known}
        for step in result.steps:
            card = self.cat.by_id[step["tool"]]
            for need in card.get("needs", []):
                if need in produced or need in known_keys or step.get("for_each"):
                    continue
                if any(need.split("_")[0] in k for k in known_keys):
                    continue
                if not any(p in produced for p in self.cat.deps.get(card["id"], {}).get(need, [])):
                    missing.append(f"{need.replace('_', ' ')} for {card['op']}")
            produced |= set(card.get("produces", []))
            produced |= {f"{card['object']}_id"} if card["action"] in ("create", "list", "search") else set()
        wf = self.cat.wf_by_id.get(result.workflow) if result.workflow else None
        for need in (wf or {}).get("needs_from_user", []):
            if not any(re.sub(r"[^a-z]", "", need.split()[-1]) in k for k in known_keys):
                missing.append(need)
        return missing
