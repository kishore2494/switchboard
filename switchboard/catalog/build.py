"""Run the compiler: sources -> tool cards + dependency map + on-demand schemas.

    python -m switchboard.catalog.build            # PayPal + decoys (if downloaded)
    python -m switchboard.catalog.build --enrich   # also add model-written phrasings (uses the free model, cached)

Outputs (reviewed as files in git, like code):
    catalog/cards.jsonl         one card per tool, PayPal first
    catalog/deps.json           which tool produces the id another needs
    catalog/schemas/<id>.json   full input schema, loaded only by the Executor
    catalog/stats.json          counts and token sizes, used by the README and the proof
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import tiktoken

from .. import config
from .derive import build_dependencies, not_this_notes, risk_tier
from .enrich import build_card, dumps
from .sources import RawOp, from_openapi

PAYPAL_FAMILIES = {
    "invoicing_v2": "invoicing", "customer_disputes_v1": "disputes", "reporting_transactions_v1": "reporting",
    "checkout_orders_v2": "checkout", "payments_payment_v2": "payments", "payments_payouts_batch_v1": "payouts",
    "billing_subscriptions_v1": "subscriptions", "catalogs_products_v1": "catalog", "notifications_webhooks_v1": "notifications",
    "vault_payment_tokens_v3": "vault", "shipping_shipment_tracking_v1": "tracking", "customer_partner_referrals_v2": "referrals",
    "payment-experience_web_experience_profiles_v1": "experience",
}
# Real public specs used as decoys. Stripe, Square and Xero have their own invoices, refunds and
# disputes: the hardest possible lookalikes. Polygon, Finnhub and Alpaca are capital-markets APIs.
DECOYS = {"stripe.json": "stripe", "square.json": "square", "xero-accounting.yml": "xero", "plaid.yml": "plaid",
          "polygon.json": "polygon", "finnhub.json": "finnhub", "alpaca-trading.yml": "alpaca"}

_enc = tiktoken.get_encoding("cl100k_base")


def tool_definition(op: RawOp, card_id: str) -> dict:
    """The function-calling definition a model would be given if this tool were put in its prompt."""
    props, required = {}, []
    for p in op.params:
        props[p["name"]] = {"type": p.get("type", "string"), "description": p.get("description", "")}
        if "enum" in p:
            props[p["name"]]["enum"] = p["enum"]
        if p.get("required"):
            required.append(p["name"])
    if op.body:
        props["body"] = op.body
        if op.method in ("POST", "PUT", "PATCH"):
            required.append("body")
    return {"type": "function", "function": {
        "name": card_id.replace(".", "__")[:64],
        "description": f"{op.summary} {op.description}".strip(),
        "parameters": {"type": "object", "properties": props, "required": required}}}


def tokens(obj) -> int:
    return len(_enc.encode(json.dumps(obj, separators=(",", ":")), disallowed_special=()))


def compile_ops(ops: list[RawOp], schemas_dir: Path | None) -> list[dict]:
    cards = []
    for op in ops:
        card = build_card(op)
        if op.service != "paypal":
            card["family"] = card["object"]
        definition = tool_definition(op, card["id"])
        card["schema_tokens"] = tokens(definition)
        tier, why = risk_tier(card)
        card["risk"], card["risk_reason"] = tier, why
        if schemas_dir is not None and op.executable:
            (schemas_dir / f"{card['id']}.json").write_text(json.dumps(
                {"id": card["id"], "method": op.method, "path": op.path, "params": op.params,
                 "body": op.body, "response": op.response, "definition": definition}, indent=1))
        cards.append(card)
    return cards


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--enrich", action="store_true", help="add model-written phrasings for PayPal tools")
    ap.add_argument("--no-decoys", action="store_true")
    args = ap.parse_args(argv)
    t0 = time.time()
    out = config.CATALOG
    schemas = out / "schemas"
    schemas.mkdir(parents=True, exist_ok=True)

    paypal_ops = []
    for f in sorted((config.SOURCES / "paypal").glob("*.json")):
        paypal_ops += from_openapi(f, "paypal", PAYPAL_FAMILIES.get(f.stem, f.stem), executable=True)
    cards = compile_ops(paypal_ops, schemas)
    n_paypal = len(cards)

    decoy_counts = {}
    previous = {}
    if (out / "cards.jsonl").exists():   # keep committed decoy cards when their spec was not downloaded
        for line in (out / "cards.jsonl").read_text().splitlines():
            c = json.loads(line)
            if c["service"] != "paypal":
                previous.setdefault(c["service"], []).append(c)
    if not args.no_decoys:
        for fname, service in DECOYS.items():
            path = config.SOURCES / "decoys" / fname
            if not path.exists():
                if previous.get(service):
                    decoy_counts[service] = len(previous[service])
                    cards += previous[service]
                continue
            ops = from_openapi(path, service)
            decoy_counts[service] = len(ops)
            cards += compile_ops(ops, None)

    # ids must be unique across the catalog
    seen = {}
    for c in cards:
        if c["id"] in seen:
            seen[c["id"]] += 1
            c["id"] = f"{c['id']}~{seen[c['id']]}"
        else:
            seen[c["id"]] = 0

    deps = build_dependencies(cards)
    not_this_notes(cards)

    if args.enrich:
        from ..llm import LLM
        from .enrich import llm_enrich
        n = llm_enrich([c for c in cards if c["service"] == "paypal"], LLM())
        print(f"model-enriched {n} PayPal cards")

    with (out / "cards.jsonl").open("w") as fh:
        for c in cards:
            fh.write(dumps(c) + "\n")
    (out / "deps.json").write_text(json.dumps(deps, indent=1, sort_keys=True))

    pp = [c for c in cards if c["service"] == "paypal"]
    stats = {
        "built": time.strftime("%Y-%m-%d"),
        "paypal_operations": n_paypal,
        "paypal_by_family": {f: sum(1 for c in pp if c["family"] == f) for f in sorted({c["family"] for c in pp})},
        "paypal_by_method": {m: sum(1 for c in pp if c["method"] == m) for m in ("GET", "POST", "PATCH", "PUT", "DELETE")},
        "paypal_by_risk": {r: sum(1 for c in pp if c["risk"] == r) for r in ("R0", "R1", "R2", "R3", "R4")},
        "paypal_schema_tokens": sum(c["schema_tokens"] for c in pp),
        "decoys": decoy_counts,
        "total_tools": len(cards),
        "total_schema_tokens": sum(c["schema_tokens"] for c in cards),
        "tokenizer": "cl100k_base (tiktoken); other models' tokenizers differ by roughly +-15%",
        "seconds": round(time.time() - t0, 1),
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
