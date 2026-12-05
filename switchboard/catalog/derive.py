"""Stage 3 of the compiler: things code can derive better than a model.

* risk tier, from the method and words in the operation id/path, with human-reviewed overrides
* the dependency map: which tool produces the id another tool needs
* "not this" notes: lookalike tools in the same family, so the Finder can tell them apart
"""
from __future__ import annotations

import re
from collections import defaultdict

from .. import config
from .enrich import singular, words


def risk_tier(card: dict) -> tuple[str, str]:
    pol = config.policy("risk_tiers")
    if card["id"] in pol.get("overrides", {}):
        return pol["overrides"][card["id"]], "reviewed override"
    # match the op id and the last fixed path segment only: "/payment-experience/..." is not a payment
    last = next((seg for seg in reversed(card["path"].split("/")) if seg and not seg.startswith("{")), "")
    hay = f"{card['op']} /{last}".lower()
    if card["method"] == "GET":
        return "R0", "GET request"
    if any(k in card["op"].lower() for k in pol["read_like"]) and card["method"] in ("POST", "GET"):
        return "R0", "read-only search"
    for tier in ("R4", "R3", "R2", "R1"):
        for kw in pol["rules"][tier]:
            if kw in hay:
                return tier, f"matched '{kw}'"
    return ("R1", "write method") if card["method"] in ("POST", "PUT", "PATCH") else ("R4" if card["method"] == "DELETE" else "R0", card["method"])


def _id_name(param: str, path: str) -> str | None:
    """Normalise an id-like parameter: {id} after /invoices/ -> invoice_id."""
    if param in ("id", "Id", "ID"):
        m = re.search(r"/([a-zA-Z_-]+)/\{" + re.escape(param) + r"\}", path)
        return f"{singular(m.group(1).replace('-', '_'))}_id" if m else None
    p = re.sub(r"([a-z])([A-Z])", r"\1_\2", param).lower()
    return p if p.endswith("_id") or p.endswith("_token") else None


def needs_of(card: dict) -> list[str]:
    out = []
    for p in card.get("params", []):
        if p.get("required") and p.get("in") == "path":
            n = _id_name(p["name"], card["path"])
            if n:
                out.append(n)
    return list(dict.fromkeys(out))


def produces_of(card: dict) -> list[str]:
    """A create/list/search on /things produces thing_id."""
    if card["action"] not in ("create", "list", "search", "get"):
        return []
    segs = [s for s in card["path"].split("/") if s]
    if segs and segs[-1].startswith("{"):
        return []  # a get-by-id consumes the id rather than producing it
    obj_words = [singular(w) for s in segs if not s.startswith("{") for w in words(s.replace("-", " "))]
    if card["op"].startswith("invoices.search"):
        obj_words.append("invoice")
    return [f"{obj_words[-1]}_id"] if obj_words else []


def build_dependencies(cards: list[dict]) -> dict:
    by_service = defaultdict(list)
    for c in cards:
        by_service[c["service"]].append(c)
    deps = {}
    for service, group in by_service.items():
        producers = defaultdict(list)
        for c in group:
            c["needs"] = needs_of(c)
            c["produces"] = produces_of(c)
            for pid in c["produces"]:
                producers[pid].append(c["id"])
        # actions on a captured payment, an authorization etc. come from the order flow
        extra = {"capture_id": [x for x in producers.get("capture_id", [])] or
                 [c["id"] for c in group if c["op"].endswith("capture")],
                 "authorization_id": [c["id"] for c in group if c["op"].endswith("authorize")]}
        reviewed = config.policy("dependencies").get(service, {}) if (config.POLICIES / "dependencies.yaml").exists() else {}
        for need, ids in reviewed.items():
            producers[need] = list(dict.fromkeys(ids + producers.get(need, [])))
        for c in group:
            src = {}
            for need in c["needs"]:
                cands = [p for p in producers.get(need, []) + extra.get(need, []) if p != c["id"]]
                # prefer list/search (finds an existing one) then create
                cands.sort(key=lambda pid: (0 if any(k in pid for k in ("list", "search")) else 1, pid))
                if cands:
                    src[need] = list(dict.fromkeys(cands))[:3]
            if src:
                deps[c["id"]] = src
    return deps


def not_this_notes(cards: list[dict]) -> None:
    """Lookalikes: same service and object, different action. Written as 'use X when...' hints."""
    hints = {
        "send": "first time the customer gets it", "remind": "it was already sent once",
        "create": "nothing exists yet", "list": "browse everything, no filter", "search": "filter by fields",
        "get": "you already have the id", "cancel": "stop a sent one, payer is told", "delete": "remove a draft for good",
        "update": "change an existing one", "refund": "money goes back to the payer", "capture": "collect an authorised payment",
        "void": "release an authorisation without collecting",
    }
    groups = defaultdict(list)
    for c in cards:
        groups[(c["service"], c["object"])].append(c)
    for group in groups.values():
        if len(group) < 2:
            continue
        for c in group:
            notes = {}
            for other in group:
                if other is c or other["action"] == c["action"]:
                    continue
                if other["action"] in hints and len(notes) < 3:
                    notes[other["op"]] = f"use when {hints[other['action']]}"
            if notes:
                c["not_this"] = notes
