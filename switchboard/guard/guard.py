"""The Guard: code, not a model, so there is no prompt to talk it around.

Every call the Executor proposes goes through these checks, in order:
  1. inputs match the schema
  2. protected values (ids, amounts, emails, currency) have a known source
  3. this user may use this tool
  4. risk tier -> run, ask or block
  5. amount and fan-out limits
  6. attach the idempotency key (PayPal-Request-Id) to every write
  7. write the ledger entry (done by the caller once the outcome is known)

The approval card is built here, by code, from the checked arguments: what the user approves is
exactly what runs.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

from .. import config
from langsmith import traceable  # a no-op unless LANGSMITH_TRACING=true and a key are set

PAUSE_TIERS = {"R2", "R3", "R4"}


@dataclass
class Provenance:
    """Where values may legitimately come from."""
    user_text: str = ""                          # everything the user typed in this thread
    result_values: set[str] = field(default_factory=set)   # structured values from earlier API results
    account: dict = field(default_factory=dict)  # account settings (default currency, merchant email...)
    code_values: set[str] = field(default_factory=set)     # values code produced (resolved dates, page sizes)


@dataclass
class Decision:
    action: str                  # "run" | "ask" | "block"
    tier: str
    reasons: list[str]
    card: str = ""               # approval text, built by code
    idempotency_key: str | None = None


def _norm(v) -> str:
    return re.sub(r"\s+", " ", str(v).strip().lower())


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", "").replace("$", "").strip())
    except ValueError:
        return None


def protected_leaves(args: dict, prefix: str = "") -> list[tuple[str, object]]:
    """(path, value) for every protected leaf in the arguments."""
    keys = set(config.policy("limits")["protected_keys"])
    out = []
    if isinstance(args, dict):
        for k, v in args.items():
            path = f"{prefix}.{k}" if prefix else k
            if isinstance(v, (dict, list)):
                out += protected_leaves(v, path)
            elif v not in (None, "", True, False) and (k.lower() in keys or k.lower().endswith("_id") or "email" in k.lower()):
                out.append((path, v))
    elif isinstance(args, list):
        for n, v in enumerate(args):
            out += protected_leaves(v, f"{prefix}[{n}]")
    return out


def has_source(value, prov: Provenance) -> str | None:
    s = _norm(value)
    if not s:
        return "empty"
    if s in prov.code_values:
        return "code"
    if s in prov.result_values:
        return "earlier result"
    if s in {_norm(v) for v in prov.account.values()}:
        return "account settings"
    text = _norm(prov.user_text)
    words_for = {"usd": ("$", "dollar", "usd"), "eur": ("€", "euro", "eur"), "gbp": ("£", "pound", "gbp"), "inr": ("₹", "rupee", "inr")}
    if s in words_for and any(w in text for w in words_for[s]):
        return "user"
    n = _num(value)
    if n is not None:
        nums = {_num(x) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
        if n in nums:
            return "user"
    elif re.search(rf"(?<![a-z0-9]){re.escape(s)}(?![a-z0-9])", text):
        return "user"
    return None


def idempotency_key(thread_id: str, tool_id: str, args: dict) -> str:
    """Same thread + same call = same key, so a retry after a dropped connection cannot pay twice."""
    blob = json.dumps({"t": thread_id, "tool": tool_id, "a": args}, sort_keys=True, default=str)
    return "sb-" + hashlib.sha256(blob.encode()).hexdigest()[:32]


def approval_card(card: dict, args: dict, tier: str) -> str:
    """Plain words, from the real arguments. No model writes this."""
    lines = [f"{card['does'].rstrip('.')}  [{tier}: {config.policy('risk_tiers')['tiers'][tier]['label']}]",
             f"  {card['method']} {card['path']}"]
    for path, value in protected_leaves(args):
        lines.append(f"  {path} = {value}")
    amount = find_amount(args)
    if amount:
        lines.append(f"  amount: {amount[0]:.2f} {amount[1]}")
    if tier == "R4":
        lines.append("  This cannot be undone.")
    return "\n".join(lines)


def find_amount(args) -> tuple[float, str] | None:
    """First money object in the args: {value, currency_code} (PayPal's shape) or amount + currency."""
    if isinstance(args, dict):
        if "value" in args and ("currency_code" in args or "currency" in args):
            v = _num(args["value"])
            if v is not None:
                return v, str(args.get("currency_code") or args.get("currency")).upper()
        for v in args.values():
            found = find_amount(v)
            if found:
                return found
    elif isinstance(args, list):
        for v in args:
            found = find_amount(v)
            if found:
                return found
    return None


@traceable(name="Guard (code only)", run_type="chain")
def check(card: dict, schema: dict | None, args: dict, prov: Provenance, thread_id: str,
          approved: bool = False, allowed: bool = True, fan_out: int = 1) -> Decision:
    limits = config.policy("limits")
    tier = card.get("risk", "R4")
    reasons: list[str] = []

    # 1. schema: required path/query params present, enums respected
    for p in (schema or {}).get("params", []):
        val = args.get(p["name"])
        if p.get("required") and val in (None, ""):
            reasons.append(f"missing required input '{p['name']}'")
        if val not in (None, "") and p.get("enum") and str(val) not in [str(e) for e in p["enum"]] \
                and not all(x in [str(e) for e in p["enum"]] for x in str(val).split(",")):
            reasons.append(f"'{p['name']}' must be one of {p['enum'][:6]}")
    if reasons:
        return Decision("block", tier, reasons)

    # 2. provenance of protected values
    for path, value in protected_leaves(args):
        if path.lower().endswith("request_id"):
            continue
        if has_source(value, prov) is None:
            reasons.append(f"'{path}' = {value!r} has no source: not in the user's words, earlier results or account settings")
    if reasons:
        return Decision("block", tier, reasons)

    # 3. permission
    if not allowed:
        return Decision("block", tier, ["this user may not use this tool"])

    # 4. tier
    if tier in limits.get("disabled_tiers", []):
        return Decision("block", tier, [f"{tier} actions are switched off for this account"])

    # 5. limits
    amount = find_amount(args)
    if tier == "R3" and amount:
        cap = limits["max_amount_per_call"].get(amount[1])
        if cap is not None and amount[0] > cap:
            return Decision("block", tier, [f"{amount[0]:.2f} {amount[1]} is over the per-call limit of {cap} {amount[1]}"])
    if fan_out > limits["max_fan_out"]:
        return Decision("block", tier, [f"would touch {fan_out} items; the limit is {limits['max_fan_out']}"])

    # 6. idempotency for every write
    key = idempotency_key(thread_id, card["id"], args) if card["method"] != "GET" else None

    if tier in PAUSE_TIERS and not approved:
        return Decision("ask", tier, [f"{tier} needs the user's approval"], approval_card(card, args, tier), key)
    return Decision("run", tier, ["checks passed"], approval_card(card, args, tier) if tier in PAUSE_TIERS else "", key)
