"""Build the training set for the fine-tuned router (Finder stage 3: choose from a shortlist).

    python -m training.make_router_dataset            # template phrasings only, no model calls
    python -m training.make_router_dataset --paraphrase 4   # + 4 model-written requests per tool (free model, cached)

Each example mirrors inference exactly: a request, the ~30 compact cards the Finder's search
really returns for it (lookalikes included), and the target tool id. The 72 hand-written
requests in evals/tasks/ are NEVER used here: they are the held-out test set.
Outputs training/data/router_{train,val}.jsonl in chat format for TRL's SFTTrainer.
"""
from __future__ import annotations

import argparse
import json
import random

import yaml

from switchboard import config
from switchboard.catalog.enrich import compact
from switchboard.catalog.store import load
from switchboard.finder.finder import ToolFinder
from switchboard.finder.index import HybridIndex

SYSTEM = "You pick the one API tool that does what the merchant asked. Reply with the tool id only."


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paraphrase", type=int, default=0)
    args = ap.parse_args()
    cat = load()
    finder = ToolFinder(cat, HybridIndex(cat.entries()), llm=None, prefer=("paypal",))
    held_out = {t["q"].lower() for t in yaml.safe_load((config.ROOT / "evals/tasks/single_tool.yaml").read_text())}
    llm = None
    if args.paraphrase:
        from switchboard.llm import LLM
        llm = LLM()
    rows = []
    for c in (c for c in cat.cards if c["service"] == "paypal"):
        requests = list(c["ask_like"])
        if llm:
            out = llm.json("finder", f"Write {args.paraphrase} different short requests a merchant might type that need exactly this "
                                     f"PayPal API: {c['does']} ({c['method']} {c['path']}). Everyday words. JSON: {{\"requests\": [...]}}")
            requests += [str(r) for r in out.get("requests", [])][: args.paraphrase]
        for q in requests:
            if q.lower() in held_out:
                continue
            short, _, _ = finder.shortlist(q, k=30)
            if c["id"] not in short:
                short = short[:-1] + [c["id"]]          # the target must be choosable
            random.Random(q).shuffle(short)
            cards = "\n".join(compact(cat.by_id[t]) for t in short)
            rows.append({"messages": [{"role": "system", "content": SYSTEM},
                                      {"role": "user", "content": f"Request: {q}\n\nTools:\n{cards}"},
                                      {"role": "assistant", "content": c["id"]}]})
    random.Random(7).shuffle(rows)
    cut = int(len(rows) * 0.9)
    out = config.ROOT / "training" / "data"
    out.mkdir(parents=True, exist_ok=True)
    for name, part in (("train", rows[:cut]), ("val", rows[cut:])):
        (out / f"router_{name}.jsonl").write_text("\n".join(json.dumps(r) for r in part) + "\n")
    # the held-out test set, in the same format, for the notebook's final comparison
    test = []
    for t in yaml.safe_load((config.ROOT / "evals/tasks/single_tool.yaml").read_text()):
        short, _, _ = finder.shortlist(t["q"], k=30)
        test.append({"q": t["q"], "gold": t["gold"], "cards": "\n".join(compact(cat.by_id[x]) for x in short)})
    (out / "router_test.jsonl").write_text("\n".join(json.dumps(r) for r in test) + "\n")
    print(f"train {cut}, val {len(rows) - cut}, test {len(test)} (held out)")


if __name__ == "__main__":
    main()
