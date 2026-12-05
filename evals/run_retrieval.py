"""Proof, part 1: does the right tool survive search as the catalog grows? No model calls.

    python -m evals.run_retrieval

For each catalog size (all 115 PayPal tools + a fixed sample of real decoy APIs) and each search
set-up, measure whether a gold tool is in the top 1 / 5 / 30, and how many prompt tokens a single
request costs when every tool is in the prompt versus with Switchboard.
Writes evals/results/retrieval.json and retrieval.md.
"""
from __future__ import annotations

import json
import time

import tiktoken
import yaml

from switchboard import config
from switchboard.catalog.enrich import compact
from switchboard.catalog.store import load
from switchboard.finder.finder import ToolFinder
from switchboard.finder.index import HybridIndex, embed
from switchboard.orchestrator.abilities import ABILITY_TOOLS

SIZES = [115, 500, 1000, 1947]
ENC = tiktoken.get_encoding("cl100k_base")
TASKS = config.ROOT / "evals" / "tasks"
OUT = config.ROOT / "evals" / "results"


def tok(s: str) -> int:
    return len(ENC.encode(s, disallowed_special=()))


def rank_of(ranked: list[str], gold: list[str]) -> int | None:
    for n, tid in enumerate(ranked):
        if tid in gold:
            return n
    return None


def main() -> None:
    single = yaml.safe_load((TASKS / "single_tool.yaml").read_text())
    multi = yaml.safe_load((TASKS / "multi_step.yaml").read_text())["multi_step"]
    full = load()
    t0 = time.time()
    full_index = HybridIndex(full.entries())
    qvec = {t["q"]: v for t, v in zip(single + multi, embed([t["q"] for t in single + multi], kind="query"))}
    six = sum(tok(json.dumps(t)) for t in ABILITY_TOOLS)
    results = {"sizes": SIZES, "n_single": len(single), "n_multi": len(multi), "setups": {}, "tokens": {}, "per_task": {}}

    for size in SIZES:
        cat = full.subset(size)
        keep = {c["id"] for c in cat.cards} | {w["id"] for w in cat.workflows} | {s["id"] for s in cat.skills}
        idx = full_index.subset(keep)
        finder = ToolFinder(cat, idx, llm=None)
        finder_ctx = ToolFinder(cat, idx, llm=None, prefer=("paypal",))   # account context: a PayPal merchant
        tool_only = lambda ranked: [i for i in ranked if i in cat.by_id]

        setups = {"keyword": [], "vector": [], "hybrid": [], "switchboard_search": [], "switchboard_search_ctx": []}
        chosen_ok, chosen_ok_ctx, per_task = 0, 0, []
        for t in single:
            q, gold = t["q"], t["gold"]
            kw = tool_only([i for i, _ in idx.keyword(q, 60)])
            vec = tool_only([i for i, _ in idx.semantic(q, 60, qvec[q])])
            hyb = tool_only([i for i, _ in idx.hybrid([q], 90, qvecs=[qvec[q]])])
            pre = finder.shortlist(q)
            sb = pre[0]
            pre_ctx = finder_ctx.shortlist(q)
            res_ctx = finder_ctx.find(q, use_llm=False, pre=pre_ctx)
            chosen_ok_ctx += any(s["tool"] in gold for s in res_ctx.steps)
            for name, ranked in (("keyword", kw), ("vector", vec), ("hybrid", hyb), ("switchboard_search", sb), ("switchboard_search_ctx", pre_ctx[0])):
                setups[name].append(rank_of(ranked, gold))
            # set-up C: search + the rule chooser, no model. Is the final step a gold tool?
            res = finder.find(q, use_llm=False, pre=pre)
            final = res.steps[-1]["tool"] if res.steps else None
            ok = final in gold or any(s["tool"] in gold for s in res.steps)
            chosen_ok += ok
            per_task.append({"q": q, "vector_rank": setups["vector"][-1], "switchboard_rank": setups["switchboard_search"][-1],
                             "rule_choice": final, "rule_ok": ok})

        def hit(ranks, k):
            return round(sum(1 for r in ranks if r is not None and r < k) / len(ranks), 3)

        results["setups"][size] = {name: {"hit@1": hit(r, 1), "hit@5": hit(r, 5), "hit@30": hit(r, 30)} for name, r in setups.items()}
        # multi-step: every tool of the chain must be in the shortlist the chooser sees
        full_cover = 0
        for t in multi:
            sb, _, _ = finder.shortlist(t["q"])
            full_cover += all(g in sb for g in t["gold"])
        results["setups"][size]["switchboard_search"]["multi_all_in_shortlist"] = round(full_cover / len(multi), 3)
        results["setups"][size]["rule_chooser_correct"] = round(chosen_ok / len(single), 3)
        results["setups"][size]["rule_chooser_correct_ctx"] = round(chosen_ok_ctx / len(single), 3)
        cover_ctx = sum(all(g in finder_ctx.shortlist(t["q"])[0] for g in t["gold"]) for t in multi)
        results["setups"][size]["switchboard_search_ctx"]["multi_all_in_shortlist"] = round(cover_ctx / len(multi), 3)

        # tokens one request costs the model that picks tools
        all_tools = sum(c["schema_tokens"] for c in cat.cards)
        cards30 = [compact(c) for c in cat.cards if c["service"] == "paypal"][:36]
        finder_ctx = sum(tok(c) for c in cards30) + 350        # 36 cards + the finder prompt
        results["tokens"][size] = {"A_all_tools_in_prompt": all_tools, "D_orchestrator_tools": six,
                                   "D_finder_context": finder_ctx,
                                   "D_executor_schemas": int(sum(c["schema_tokens"] for c in cat.cards if c["service"] == "paypal") / 115 * 2)}
        results["per_task"][size] = per_task
        print(size, json.dumps(results["setups"][size]), results["tokens"][size])

    results["seconds"] = round(time.time() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "retrieval.json").write_text(json.dumps(results, indent=1))
    write_markdown(results)


def write_markdown(r: dict) -> None:
    lines = ["# Proof, part 1: search as the catalog grows (no model calls)", "",
             f"{r['n_single']} single-tool requests and {r['n_multi']} multi-step requests. "
             "Every catalog size holds all 115 PayPal tools plus real decoy APIs (Stripe, Square, Xero, Plaid, Polygon, Finnhub, Alpaca).", "",
             "| Catalog size | Set-up | Right tool #1 | In top 5 | In top 30 |", "|---:|---|---:|---:|---:|"]
    names = {"vector": "B · vector top-k", "keyword": "keyword (BM25) only", "hybrid": "hybrid (BM25 + vector)",
             "switchboard_search": "Switchboard search, cold (no account context)",
             "switchboard_search_ctx": "Switchboard search + account context (PayPal is the default service)"}
    for size in r["sizes"]:
        for key, label in names.items():
            s = r["setups"][size][key]
            lines.append(f"| {size} | {label} | {s['hit@1']:.0%} | {s['hit@5']:.0%} | {s['hit@30']:.0%} |")
    lines += ["", "| Catalog size | Multi-step: whole chain in shortlist (cold / context) | Search + rule chooser picks a right tool, set-up C (cold / context) |", "|---:|---:|---:|"]
    for size in r["sizes"]:
        s = r["setups"][size]
        lines.append(f"| {size} | {s['switchboard_search']['multi_all_in_shortlist']:.0%} / {s['switchboard_search_ctx']['multi_all_in_shortlist']:.0%} "
                     f"| {s['rule_chooser_correct']:.0%} / {s['rule_chooser_correct_ctx']:.0%} |")
    lines += ["", "| Catalog size | A: every tool in the prompt | D: Orchestrator's six abilities | D: Finder context | D: Executor schemas |", "|---:|---:|---:|---:|---:|"]
    for size in r["sizes"]:
        t = r["tokens"][size]
        lines.append(f"| {size} | {t['A_all_tools_in_prompt']:,} | {t['D_orchestrator_tools']:,} | {t['D_finder_context']:,} | {t['D_executor_schemas']:,} |")
    lines += ["", "Tokens counted with cl100k_base (tiktoken). Other models' tokenizers differ by roughly ±15%."]
    (OUT / "retrieval.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
