"""Stage 2 of the compiler: turn a RawOp into a tool card a model (and a search index) can use.

The card holds what a person would need to pick the right tool: what it does, how people ask
for it, what it is confused with, what it needs, and how risky it is.

The default enrichment is deterministic (verb + object templates and a finance lexicon), so a
catalog of 2,000 tools compiles in seconds and costs no model calls. `llm_enrich()` adds model-
written example questions in batches, once per tool, cached; it is optional and run offline.
"""
from __future__ import annotations

import json
import re

from .sources import RawOp

# Words a user says -> words a spec says. Used for keyword search expansion and example phrasings.
LEXICON: dict[str, list[str]] = {
    "invoice": ["bill", "invoice", "billing", "payment request", "request money"],
    "dispute": ["dispute", "chargeback", "claim", "complaint", "case", "contested payment"],
    "transaction": ["transaction", "payment", "sale", "sales", "revenue", "volume", "money received", "activity"],
    "refund": ["refund", "money back", "reimburse", "return the payment"],
    "payout": ["payout", "pay out", "send money", "mass payment", "disburse"],
    "order": ["order", "checkout", "purchase", "cart"],
    "capture": ["capture", "collect the payment", "settle"],
    "authorization": ["authorization", "hold", "authorised amount"],
    "subscription": ["subscription", "recurring billing", "membership", "renewal"],
    "plan": ["billing plan", "pricing plan", "subscription plan"],
    "product": ["product", "catalog item", "item"],
    "webhook": ["webhook", "event notification", "callback", "event subscription"],
    "balance": ["balance", "funds available", "account balance", "how much money"],
    "template": ["template", "invoice template", "reusable layout"],
    "tracker": ["tracking", "shipment tracking", "tracking number", "shipping"],
    "evidence": ["evidence", "proof", "documents", "receipt"],
    "referral": ["partner referral", "onboard a seller", "merchant onboarding"],
    "token": ["saved card", "payment token", "vault", "stored payment method"],
    "reminder": ["reminder", "nudge", "follow up", "chase payment"],
}

# Verb in the op id -> what the tool does, and how people tend to phrase it.
VERBS: list[tuple[str, str, list[str]]] = [
    ("search", "search", ["find {objs} matching", "search {objs}", "look for {objs}"]),
    ("list", "list", ["show my {objs}", "list all {objs}", "what {objs} do I have"]),
    ("get", "get", ["details of {obj}", "look up {obj}", "status of {obj}"]),
    ("show", "get", ["details of {obj}", "show {obj}"]),
    ("create", "create", ["create a {obj}", "make a new {obj}", "set up a {obj}"]),
    ("post", "create", ["create a {obj}", "add a {obj}"]),
    ("update", "update", ["change the {obj}", "edit {obj}"]),
    ("patch", "update", ["change part of the {obj}", "update {obj} details"]),
    ("put", "update", ["replace the {obj}", "fully update {obj}"]),
    ("delete", "delete", ["delete the {obj}", "remove {obj}"]),
    ("cancel", "cancel", ["cancel the {obj}", "call off {obj}"]),
    ("send", "send", ["send the {obj}", "email the {obj} to the customer"]),
    ("remind", "remind", ["remind the customer about the {obj}", "send a reminder for {obj}"]),
    ("refund", "refund", ["refund the {obj}", "give the money back for {obj}"]),
    ("capture", "capture", ["capture the {obj}", "collect the money for {obj}"]),
    ("void", "void", ["void the {obj}", "release the hold on {obj}"]),
    ("authorize", "authorize", ["authorize the {obj}", "put a hold for {obj}"]),
    ("accept", "accept", ["accept the {obj}", "agree to the {obj}"]),
    ("escalate", "escalate", ["escalate the {obj}", "turn the {obj} into a claim"]),
    ("message", "message", ["message the buyer about the {obj}", "reply on the {obj}"]),
    ("evidence", "provide evidence", ["upload proof for the {obj}", "send documents for {obj}"]),
    ("generate", "generate", ["generate a {obj}", "get a new {obj}"]),
    ("activate", "activate", ["activate the {obj}", "turn on {obj}"]),
    ("deactivate", "deactivate", ["deactivate the {obj}", "turn off {obj}"]),
    ("suspend", "suspend", ["pause the {obj}", "suspend {obj}"]),
    ("verify", "verify", ["verify the {obj}", "check {obj} is genuine"]),
    ("calculate", "calculate", ["calculate {obj}"]),
]

# One line per PayPal family: the scope a human (or one model call) writes once per API family,
# like the intro paragraph of the family's docs. Added to every card of that family.
FAMILY_SCOPE: dict[str, str] = {
    "reporting": "account-wide reporting: every transaction and balance over a date range; sales, revenue, volume and activity history",
    "subscriptions": "recurring billing: plans and subscribers, memberships, renewals, recurring charges",
    "invoicing": "invoices sent to customers by email: bills, payment requests, reminders, invoice templates",
    "disputes": "buyer disputes: chargebacks, claims, cases, evidence, offers, messages with the buyer",
    "payments": "payments already authorized or captured: capture, void, reauthorize, refund",
    "checkout": "checkout orders: a buyer's purchase or cart, approval, authorize and capture at checkout",
    "payouts": "mass payouts: send money to many recipients at once, such as affiliates, sellers or freelancers",
    "catalog": "the product catalog: products and services you sell",
    "notifications": "webhooks: notify your server about events, event types, resending and verifying events",
    "tracking": "shipment tracking numbers and carriers for orders",
    "vault": "saved payment methods: stored cards, payment tokens, setup tokens",
    "referrals": "partner referrals: onboard new sellers or merchants onto a platform",
    "experience": "checkout experience profiles: branding and settings of the PayPal checkout page",
}

STOP = {"v1", "v2", "v3", "api", "id", "the", "a", "an", "of", "for", "to", "and", "or", "by", "in", "on",
        "is", "with", "this", "that", "be", "are", "from", "as", "at", "it", "its", "your", "you", "can", "use"}


def words(text: str) -> list[str]:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text or "")
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


def singular(w: str) -> str:
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith(("sses", "xes")):
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def path_objects(path: str) -> list[str]:
    """Non-parameter path segments, singular, most specific last: /v2/invoicing/invoices/{id}/send -> [invoicing, invoice, send]."""
    segs = [s for s in path.split("/") if s and not s.startswith("{") and not re.fullmatch(r"v\d+", s)]
    return [singular(w) for s in segs for w in words(s.replace("-", " ").replace("_", " "))]


def action_of(op: RawOp) -> tuple[str, list[str]]:
    hay = f"{op.op_id} {op.summary}".lower()
    for key, action, templates in VERBS:
        if re.search(rf"(^|[^a-z]){key}", hay):
            return action, templates
    default = {"GET": ("get", VERBS[2][2]), "POST": ("create", VERBS[4][2]), "DELETE": ("delete", VERBS[9][2]),
               "PATCH": ("update", VERBS[7][2]), "PUT": ("update", VERBS[8][2])}
    return default.get(op.method, ("call", ["use {obj}"]))


def main_object(op: RawOp) -> str:
    # nested resource: /subscriptions/{id}/transactions is about a subscription, not about transactions in general
    segs = [x for x in op.path.split("/") if x and not re.fullmatch(r"v\d+", x)]
    for i in range(len(segs) - 1, 0, -1):
        if segs[i - 1].startswith("{") and not segs[i].startswith("{") and i >= 2 and not segs[i - 2].startswith("{"):
            parent = singular(words(segs[i - 2].replace("-", " "))[-1]) if words(segs[i - 2].replace("-", " ")) else ""
            if parent in LEXICON:
                return parent
            break
    objs = [o for o in path_objects(op.path) if o not in {a for _, a, _ in VERBS} and o not in {"customer", "checkout", "reporting", "payment"}]
    for o in reversed(objs):
        if o in LEXICON:
            return o
    return objs[-1] if objs else singular(op.family)


def synonyms_for(text_words: set[str]) -> list[str]:
    out = []
    for key, syns in LEXICON.items():
        if key in text_words or singular(key) in text_words:
            out.extend(syns)
    return out


def card_id(op: RawOp) -> str:
    return f"{op.service}.{op.family}.{op.op_id}" if op.service == "paypal" else f"{op.service}.{op.op_id}"


def build_card(op: RawOp) -> dict:
    action, templates = action_of(op)
    obj = main_object(op)
    objs = obj + ("s" if not obj.endswith("s") else "")
    does = op.summary or (op.description.split(". ")[0] if op.description else f"{action} {obj}")
    if not does.endswith("."):
        does += "."
    ask_like = [t.format(obj=obj, objs=objs) for t in templates[:3]]
    text_words = set(words(f"{op.op_id} {op.path} {op.summary} {op.description[:300]}")) | {singular(w) for w in words(op.path)}
    required = [p["name"] for p in op.params if p.get("required")]
    if op.body and isinstance(op.body, dict):
        required += [f"body.{r}" for r in (op.body.get("required") or [])][:8]
    return {
        "id": card_id(op),
        "service": op.service,
        "family": op.family,
        "op": op.op_id,
        "method": op.method,
        "path": op.path,
        "action": action,
        "object": obj,
        "does": does,
        "detail": op.description[:400],
        "ask_like": ask_like,
        "keywords": sorted(set(LEXICON.get(obj, []) + ([] if obj in LEXICON else synonyms_for(text_words))))[:16],
        "scope": FAMILY_SCOPE.get(op.family, "") if op.service == "paypal" else "",
        "params": [{k: p[k] for k in ("name", "in", "required", "type") if k in p} | ({"enum": p["enum"]} if "enum" in p else {})
                   for p in op.params][:24],
        "required": required,
        "tags": op.tags,
        "executable": op.executable,
        "source": op.source,
    }


def index_text(card: dict) -> str:
    """What the keyword and vector indexes see. Never the schema."""
    parts = [card["op"].replace(".", " ").replace("-", " ").replace("_", " "), card["does"], card.get("scope", ""), card.get("detail", "")[:240],
             " ".join(card.get("ask_like", [])), " ".join(card.get("keywords", [])), card["path"].replace("/", " "),
             " ".join(p["name"] for p in card.get("params", [])[:10]), card["service"], card["family"]]
    return " . ".join(p for p in parts if p)


def compact(card: dict) -> str:
    """~60 tokens: the form the Finder's small model reads. 30 of these fit in ~2k tokens."""
    needs = ", ".join(card.get("needs", [])[:4]) or "-"
    not_this = "; ".join(f"{k}: {v}" for k, v in list(card.get("not_this", {}).items())[:2])
    line = f"{card['id']} | {card['does']} | needs: {needs} | {card.get('risk', 'R?')}"
    return line + (f" | not this: {not_this}" if not_this else "")


# ----------------------------------------------------------------------------- optional LLM pass

LLM_ENRICH_PROMPT = """You write catalog entries for an API tool search engine.
For each tool below, write 4 short requests a busy merchant might type when they need exactly this tool.
Use everyday words, not API words. Vary the phrasing. Return JSON: {{"<tool id>": ["request", ...], ...}}

Tools:
{tools}"""


def llm_enrich(cards: list[dict], llm, batch: int = 12) -> int:
    """Add model-written `ask_like` phrasings, 12 tools per call. Cached, so it is paid once per tool."""
    done = 0
    for i in range(0, len(cards), batch):
        chunk = cards[i:i + batch]
        tools = "\n".join(f"- {c['id']}: {c['does']} ({c['method']} {c['path']})" for c in chunk)
        out = llm.json(role="finder", prompt=LLM_ENRICH_PROMPT.format(tools=tools))
        for c in chunk:
            extra = out.get(c["id"]) if isinstance(out, dict) else None
            if isinstance(extra, list):
                c["ask_like"] = list(dict.fromkeys(c["ask_like"] + [str(x)[:120] for x in extra[:4]]))
                done += 1
    return done


def dumps(card: dict) -> str:
    return json.dumps(card, ensure_ascii=False, separators=(",", ":"))
