"""Read side of the catalog: cards, dependency map, on-demand schemas, workflows and skills."""
from __future__ import annotations

import json
import random
from functools import lru_cache

import yaml

from .. import config
from .enrich import index_text


class Catalog:
    def __init__(self, cards: list[dict], deps: dict, workflows: list[dict], skills: list[dict]):
        self.cards = cards
        self.by_id = {c["id"]: c for c in cards}
        self.deps = deps
        self.workflows = workflows
        self.skills = skills
        self.wf_by_id = {w["id"]: w for w in workflows}
        self.skill_by_id = {s["id"]: s for s in skills}

    # ------------------------------------------------------------------ search entries
    def entries(self) -> list[dict]:
        """Everything the Tool Finder can return: tools, saved workflows and skill notes."""
        out = [{"id": c["id"], "kind": "tool", "text": index_text(c)} for c in self.cards]
        out += [{"id": w["id"], "kind": "workflow", "text": f"{w['does']} . {' . '.join(w.get('ask_like', []))}"} for w in self.workflows]
        out += [{"id": s["id"], "kind": "skill", "text": s["summary"] + " . " + s["body"][:400]} for s in self.skills]
        return out

    # ------------------------------------------------------------------ schemas, loaded on demand
    def schema(self, tool_id: str) -> dict | None:
        path = config.CATALOG / "schemas" / f"{tool_id}.json"
        return json.loads(path.read_text()) if path.exists() else None

    def short(self, tool_id: str) -> str:
        """paypal.invoicing.invoices.send -> invoices.send (the form people and the page use)."""
        c = self.by_id.get(tool_id)
        return c["op"] if c else tool_id

    def resolve_name(self, name: str) -> str | None:
        """Accept a full id, a short op id or the double-underscore function name."""
        if name in self.by_id or name in self.wf_by_id:
            return name
        name = name.replace("__", ".")
        if name in self.by_id:
            return name
        matches = [c["id"] for c in self.cards if c["op"] == name or c["id"].endswith("." + name)]
        paypal = [m for m in matches if m.startswith("paypal.")]
        return (paypal or matches or [None])[0]

    # ------------------------------------------------------------------ eval subsets
    def subset(self, size: int, seed: int = 7) -> "Catalog":
        """All PayPal tools plus a fixed random sample of decoys, so every size contains the right answers."""
        paypal = [c for c in self.cards if c["service"] == "paypal"]
        decoys = [c for c in self.cards if c["service"] != "paypal"]
        rng = random.Random(seed)
        pick = rng.sample(decoys, k=max(0, min(len(decoys), size - len(paypal))))
        keep = paypal + sorted(pick, key=lambda c: c["id"])
        ids = {c["id"] for c in keep}
        deps = {k: v for k, v in self.deps.items() if k in ids}
        return Catalog(keep, deps, self.workflows, self.skills)


@lru_cache
def load() -> Catalog:
    cards = [json.loads(l) for l in (config.CATALOG / "cards.jsonl").read_text().splitlines() if l.strip()]
    deps = json.loads((config.CATALOG / "deps.json").read_text())
    workflows = [yaml.safe_load(p.read_text()) for p in sorted((config.CATALOG / "workflows").glob("*.yaml"))]
    skills = []
    for p in sorted((config.CATALOG / "skills").glob("*.md")):
        first, _, body = p.read_text().partition("\n")
        skills.append({"id": f"skill.{p.stem}", "summary": first.strip(), "body": body.strip()})
    return Catalog(cards, deps, workflows, skills)
