"""Request builders for the most-used operations: plain inputs -> PayPal's request shape.

These are skills written as code. For the busiest endpoints a builder is cheaper and more
reliable than asking a model to assemble nested JSON every time; every other endpoint gets its
inputs from the Executor's model, using the trimmed schema.
"""
from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
AMOUNT = re.compile(r"(?:(?P<cur>[$€£₹])\s?(?P<a1>\d[\d,]*(?:\.\d{1,2})?)|(?P<a2>\d[\d,]*(?:\.\d{1,2})?)\s?(?P<code>usd|eur|gbp|inr|dollars?|euros?))", re.I)
IDS = {
    "invoice_id": re.compile(r"\bINV2(?:-[A-Z0-9]{4}){4}\b|\bINV2-[A-Z0-9-]{4,}\b"),
    "dispute_id": re.compile(r"\bPP-[DR]-\d+\b"),
    "subscription_id": re.compile(r"\bI-[A-Z0-9]{10,}\b"),
    "plan_id": re.compile(r"\bP-[A-Z0-9]{20,}\b"),
    "product_id": re.compile(r"\bPROD-[A-Z0-9]{10,}\b"),
    "template_id": re.compile(r"\bTEMP-[A-Z0-9]{10,}\b"),
    "event_id": re.compile(r"\bWH-[A-Z0-9-]{10,}\b"),
    "transaction_id": re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{17}\b"),
}
SYMBOL = {"$": "USD", "€": "EUR", "£": "GBP", "₹": "INR", "dollar": "USD", "dollars": "USD", "euro": "EUR", "euros": "EUR"}


def extract_known(text: str) -> dict:
    """Code pulls the obvious values out of the user's words, so no model retypes them."""
    known = {}
    emails = EMAIL.findall(text)
    if emails:
        known["recipient_email"] = emails[0]
    m = AMOUNT.search(text)
    if m:
        known["amount"] = (m.group("a1") or m.group("a2")).replace(",", "")
        cur = m.group("cur") or m.group("code")
        if cur:
            known["currency"] = SYMBOL.get(cur.lower(), cur.upper())
    for name, rx in IDS.items():
        found = rx.findall(text)
        if found and not (name == "transaction_id" and any(found[0] in v for v in known.values() if isinstance(v, str))):
            known[name] = found[0]
    if m := re.search(r"\b(user_\d+)\b", text):
        known["customer_ref"] = m.group(1)
    if "transaction_id" in known:   # a completed sale's transaction id is its capture id (PayPal reporting)
        known.setdefault("capture_id", known["transaction_id"])
    return known


def _money(amount, currency) -> dict:
    return {"currency_code": currency, "value": f"{float(str(amount).replace(',', '')):.2f}"}


def build(op: str, inputs: dict, ctx: dict) -> dict | None:
    """Return the full args for `op`, or None if this op has no builder."""
    cur = (inputs.get("currency") or ctx.get("account", {}).get("currency") or "USD").upper()
    period = ctx.get("period") or {}
    if op == "invoices.create":
        if not inputs.get("amount"):
            return None
        body = {"detail": {"currency_code": cur, "note": inputs.get("note", "")},
                "items": [{"name": inputs.get("item_name", "Services"), "quantity": "1", "unit_amount": _money(inputs["amount"], cur)}]}
        if inputs.get("recipient_email"):
            body["primary_recipients"] = [{"billing_info": {"email_address": inputs["recipient_email"]}}]
        return {"body": body}
    if op == "captures.refund":
        args = {"capture_id": inputs.get("capture_id")}
        if inputs.get("amount"):
            args["body"] = {"amount": _money(inputs["amount"], cur)}
        return args
    if op == "payouts.post":
        items = inputs.get("items") or []
        return {"body": {"sender_batch_header": {"email_subject": "You have a payout"},
                         "items": [{"recipient_type": "EMAIL", "receiver": i["email"], "amount": _money(i["amount"], cur)} for i in items]}}
    if op == "search.get":
        if not period:
            return None
        return {"start_date": inputs.get("start_date") or period["start_ts"], "end_date": inputs.get("end_date") or period["end_ts"],
                "fields": "all", "page_size": 100, **({"transaction_status": inputs["transaction_status"]} if inputs.get("transaction_status") else {})}
    if op == "disputes.list":
        return {"dispute_state": inputs.get("dispute_state", "OPEN_INQUIRIES,REQUIRED_ACTION"), "page_size": 50}
    if op == "invoices.search-invoices":
        body = {k: inputs[k] for k in ("recipient_email",) if inputs.get(k)}
        if inputs.get("status"):
            body["status"] = inputs["status"] if isinstance(inputs["status"], list) else [inputs["status"]]
        return {"body": body}
    return None
