"""Proof, part 2: tool choice and whole requests with real (free) models. Needs OPENROUTER_API_KEY.

    python -m evals.run_e2e                       # default budget: ~45 model calls
    python -m evals.run_e2e --tasks 20 --setups A,B,D --sizes 115,1947
    SWITCHBOARD_REPLAY=1 python -m evals.run_e2e  # re-score from the committed cache, no network

Set-ups (same requests, same model family):
  A  every tool in the prompt, as native tool definitions (only where it fits: 115 tools)
  B  vector search top-5, then the model picks
  D  Switchboard: hybrid search + dependency expand + the Finder's model over ~30 compact cards
Agent runs: the task's three example prompts and the "should ask" set through the full graph.

Every answer is cached in cache/llm/, so a re-run costs nothing and anyone can replay it.
"""
from __future__ import annotations

import argparse
import json
import os
import time

import yaml

os.environ.setdefault("SWITCHBOARD_TODAY", "2026-12-05")

from switchboard import config  # noqa: E402
from switchboard.catalog.build import tool_definition  # noqa: E402,F401
from switchboard.catalog.enrich import compact  # noqa: E402
from switchboard.catalog.store import load  # noqa: E402
from switchboard.finder.finder import ToolFinder  # noqa: E402
from switchboard.finder.index import HybridIndex  # noqa: E402
from switchboard.llm import LLM, USAGE, LLMUnavailable, reset_usage  # noqa: E402

OUT = config.ROOT / "evals" / "results"
PICK = ("A merchant asked: \"{q}\"\nChoose the tool(s) that do it, in order, from the list. "
        "Reply JSON: {{\"tools\": [\"<id>\", ...]}}\n\nTools:\n{tools}")


def pick_subset(tasks: list[dict], n: int) -> list[dict]:
    brief = [t for t in tasks if t.get("brief")]
    rest = [t for t in tasks if not t.get("brief")]
    step = max(1, len(rest) // max(1, n - len(brief)))
    return brief + rest[::step][: max(0, n - len(brief))]


def setup_a(llm, cat, q):
    """All tools as native tool definitions. The model's tool call is its choice."""
    import json as _j
    tools = []
    for c in cat.cards:
        s = cat.schema(c["id"])
        if s:
            tools.append(s["definition"])
    out = llm.chat("baseline_all_tools", [{"role": "user", "content": f"Handle this merchant request by calling the right tool: {q}"}], tools=tools)
    names = [t["name"].replace("__", ".") for t in out["tool_calls"]]
    if not names:
        try:
            names = [_j.loads(out["content"]).get("name", "")]
        except Exception:
            names = []
    return [cat.resolve_name(n) for n in names if n]


def setup_b(llm, cat, idx, q):
    ids = [i for i, _ in idx.semantic(q, 20) if i in cat.by_id][:5]
    out = llm.json("finder", PICK.format(q=q, tools="\n".join(compact(cat.by_id[i]) for i in ids)))
    return [cat.resolve_name(str(t)) for t in out.get("tools", []) if cat.resolve_name(str(t))]


def setup_d(llm, finder, q):
    res = finder.find(q, use_llm=True)
    return [s["tool"] for s in res.steps], res.chooser


def run_choice(args, llm, full, full_idx, tasks):
    rows = []
    for size in args.sizes:
        cat = full.subset(size)
        keep = {c["id"] for c in cat.cards} | {w["id"] for w in cat.workflows} | {s["id"] for s in cat.skills}
        idx = full_idx.subset(keep)
        finder = ToolFinder(cat, idx, llm=llm, prefer=("paypal",))
        for setup in args.setups:
            if setup == "A" and size > 128:
                rows.append({"size": size, "setup": "A", "skipped": "cannot be expressed: ~988k tokens of schemas and more tools "
                                                                    "than OpenAI's API accepts in one request (128)"})
                continue
            reset_usage()
            ok = n = 0
            t0 = time.time()
            for t in tasks:
                try:
                    if setup == "A":
                        chosen = setup_a(llm, cat, t["q"])
                    elif setup == "B":
                        chosen = setup_b(llm, cat, idx, t["q"])
                    else:
                        chosen, _ = setup_d(llm, finder, t["q"])
                except LLMUnavailable as exc:
                    print(f"  stopped: {exc}")
                    break
                n += 1
                ok += any(c in t["gold"] for c in chosen)
            usage = {r: dict(u) for r, u in USAGE.items()}
            rows.append({"size": size, "setup": setup, "n": n, "right_tool": round(ok / n, 3) if n else None,
                         "input_tokens": sum(u["input_tokens"] + u.get("cached_input_tokens", 0) for u in usage.values()),
                         "calls": sum(u["calls"] for u in usage.values()),
                         "cached": sum(u["cached"] for u in usage.values()), "seconds": round(time.time() - t0, 1)})
            print(rows[-1])
    return rows


def run_agent(llm):
    """The three example prompts and the should-ask set, through the whole graph."""
    from switchboard.app import Switchboard
    from switchboard.guard.ledger import Ledger
    import tempfile, pathlib
    tmp = pathlib.Path(tempfile.mkdtemp())
    multi = yaml.safe_load((config.ROOT / "evals" / "tasks" / "multi_step.yaml").read_text())
    cases = [(t["q"], "ask") for t in multi["should_ask"]] + [(t["q"], "no_ask") for t in multi["should_not_ask"]]
    out = []
    for q, expect in cases:
        app = Switchboard(llm=llm, ledger=Ledger(tmp / "l.db"), checkpoint_path=tmp / "c.db")
        reset_usage()
        try:
            r = app.send(q)
        except LLMUnavailable as exc:
            print(f"  stopped: {exc}")
            break
        if r["type"] == "answer" and (r.get("text") or "").startswith("The model is unavailable"):
            # the graph turns a model outage into an honest answer; for scoring it is "not run", not a pass
            out.append({"q": q, "expect": expect, "outcome": "not run", "correct": None, "text": r["text"][:300], "plan": [],
                        "model_calls": sum(u["calls"] + u["cached"] for u in USAGE.values())})
            print(out[-1])
            continue
        asked = r["type"] == "question"
        out.append({"q": q, "expect": expect, "outcome": r["type"], "correct": asked == (expect == "ask"),
                    "text": (r.get("text") or r.get("card") or "")[:300],
                    "plan": [s["tool"] for s in (r["state"].get("plan") or [])],
                    "model_calls": sum(u["calls"] + u["cached"] for u in USAGE.values())})
        print(out[-1])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=int, default=12)
    ap.add_argument("--setups", default="B,D")
    ap.add_argument("--sizes", default="115,1947")
    ap.add_argument("--no-agent", action="store_true")
    args = ap.parse_args()
    args.setups = args.setups.split(",")
    args.sizes = [int(s) for s in args.sizes.split(",")]
    llm = LLM()
    full = load()
    tasks = pick_subset(yaml.safe_load((config.ROOT / "evals" / "tasks" / "single_tool.yaml").read_text()), args.tasks)
    result = {"models": {r: v["model"] for r, v in config.models()["roles"].items()}, "tasks": len(tasks),
              "choice": run_choice(args, llm, full, HybridIndex(full.entries()), tasks)}
    if not args.no_agent:
        result["agent"] = run_agent(llm)
    write_report(result)


def write_report(result: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e2e.json").write_text(json.dumps(result, indent=1))
    lines = ["# Proof, part 2: with free models", "", f"Models: {json.dumps(result['models'])}", "",
             "| Catalog | Set-up | Requests | Right tool chosen | Model calls | Input tokens |", "|---:|---|---:|---:|---:|---:|"]
    for r in result["choice"]:
        if r.get("skipped"):
            lines.append(f"| {r['size']} | {r['setup']} | - | not run: {r['skipped']} | - | - |")
        elif not r["n"]:
            lines.append(f"| {r['size']} | {r['setup']} | 0 | no answers (models unavailable) | - | - |")
        else:
            lines.append(f"| {r['size']} | {r['setup']} | {r['n']} | {r['right_tool']:.0%} | {r['calls'] + r['cached']} | {r['input_tokens']:,} |")
    if result.get("agent"):
        ran = [a for a in result["agent"] if a["correct"] is not None]
        good = sum(a["correct"] for a in ran)
        skipped = len(result["agent"]) - len(ran)
        lines += ["", f"Agent runs: asked when it should, and only then: {good} of {len(ran)}"
                      f"{f' ({skipped} not run: the free daily limit was reached)' if skipped else ''}.", "",
                  "| Request | Expected | Outcome | Plan |", "|---|---|---|---|"]
        lines += [f"| {a['q']} | {a['expect']} | {a['outcome']} | {', '.join(p.split('.', 2)[-1] for p in a['plan'])} |" for a in result["agent"]]
    if result.get("notes"):
        lines += ["", "Notes:"] + [f"- {n}" for n in result["notes"]]
    (OUT / "e2e.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
