"""Command line.

    python -m switchboard.cli chat                  talk to the agent (approvals and questions inline)
    python -m switchboard.cli ask "<request>"       one request, auto-declines approvals unless --approve
    python -m switchboard.cli doctor                check the key, the free-tier quota, the catalog
    python -m switchboard.cli compile               rebuild the catalog from the specs
    python -m switchboard.cli approve <id>          approve an R2+ call requested over MCP
"""
from __future__ import annotations

import argparse
import json
import sys

from rich.console import Console
from rich.panel import Panel

console = Console()


def _show(out: dict) -> None:
    if out["type"] == "answer":
        console.print(Panel(out["text"] or "(no answer)", title="Switchboard", border_style="green"))
    elif out["type"] == "question":
        console.print(Panel(out["text"], title="Question", border_style="cyan"))
    elif out["type"] == "approval":
        console.print(Panel(out["card"], title=f"Approval needed ({out['tier']})", border_style="red"))


def _trace(out: dict) -> None:
    st = out.get("state") or {}
    for s in st.get("scratch") or []:
        console.print(f"[dim]  {s['action'][:60]} -> {s['observation'][:160]}[/dim]")


def cmd_chat(args) -> None:
    from .app import Switchboard
    app = Switchboard()
    console.print("[bold]Switchboard[/bold]: PayPal merchant assistant ({} tools in the catalog, mock={}). Ctrl-D to quit.".format(
        len(app.catalog.cards), app.gateway.mode != "sandbox"))
    thread = None
    while True:
        try:
            text = console.input("[bold cyan]you> [/bold cyan]").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        out = app.send(text, thread)
        thread = out["thread_id"]
        while True:
            if args.trace:
                _trace(out)
            _show(out)
            if out["type"] == "question":
                out = app.resume(thread, console.input("[bold cyan]you> [/bold cyan]"))
            elif out["type"] == "approval":
                yes = console.input("Approve? [y/N] ").strip().lower() == "y"
                out = app.resume(thread, {"approved": yes})
            else:
                break


def cmd_ask(args) -> None:
    from .app import Switchboard
    app = Switchboard()
    out = app.send(args.request)
    answers = list(args.reply or [])
    while out["type"] != "answer":
        if args.trace:
            _trace(out)
        _show(out)
        if out["type"] == "question":
            if not answers:
                break
            out = app.resume(out["thread_id"], answers.pop(0))
        else:
            out = app.resume(out["thread_id"], {"approved": bool(args.approve)})
    if args.trace:
        _trace(out)
    _show(out)


def cmd_doctor(args) -> None:
    import os
    from . import config
    from .llm import quota
    console.print(f"OPENROUTER_API_KEY set: {bool(os.getenv('OPENROUTER_API_KEY'))}")
    if os.getenv("OPENROUTER_API_KEY"):
        console.print(f"OpenRouter key: {json.dumps(quota())}")
    stats = json.loads((config.CATALOG / "stats.json").read_text())
    console.print(f"Catalog: {stats['total_tools']} tools ({stats['paypal_operations']} PayPal), built {stats['built']}")
    console.print(f"PayPal mode: {config.paypal_mode()}")
    if os.getenv("PAYPAL_CLIENT_ID") and os.getenv("PAYPAL_CLIENT_SECRET"):
        _check_sandbox()
    for role, r in config.models()["roles"].items():
        console.print(f"  {role:20s} {r['model']}")


SANDBOX_FEATURES = {   # scope in the sandbox token -> what it unlocks for the demo
    "https://uri.paypal.com/services/invoicing": "Invoicing (create and send invoices)",
    "https://uri.paypal.com/services/reporting/search/read": "Transaction search (sales volume)",
    "https://uri.paypal.com/services/disputes/read-seller": "Disputes, read",
}


def _check_sandbox() -> None:
    """Log in to the PayPal sandbox with the .env credentials and say which demo features the app has."""
    import os

    import httpx
    from .executor.gateway import SANDBOX
    try:
        r = httpx.post(f"{SANDBOX}/v1/oauth2/token", auth=(os.environ["PAYPAL_CLIENT_ID"], os.environ["PAYPAL_CLIENT_SECRET"]),
                       data={"grant_type": "client_credentials"}, timeout=30)
    except httpx.HTTPError as exc:
        console.print(f"PayPal sandbox: cannot reach {SANDBOX} ({exc.__class__.__name__})")
        return
    if r.status_code != 200:
        console.print(f"PayPal sandbox login FAILED (HTTP {r.status_code}). Check that you copied the Sandbox, not Live, "
                      "Client ID and Secret from Apps & Credentials.")
        return
    scopes = set(r.json().get("scope", "").split())
    console.print("PayPal sandbox login OK")
    for scope, label in SANDBOX_FEATURES.items():
        console.print(f"  {'yes' if scope in scopes else 'NO '}  {label}")


def cmd_compile(args) -> None:
    from .catalog.build import main
    main(["--enrich"] if args.enrich else [])


def cmd_approve(args) -> None:
    from .guard.ledger import Ledger
    led = Ledger()
    rows = led.query("SELECT thread_id, tool_id, tier FROM ledger WHERE detail = ? ORDER BY ts DESC LIMIT 1", (f"approval id {args.id}",))
    if not rows:
        sys.exit(f"no pending approval {args.id}")
    led.write(rows[0]["thread_id"], "cli-operator", rows[0]["tool_id"], rows[0]["tier"], "approved", f"approval id {args.id}", approved_by="cli-operator")
    console.print(f"Approved {rows[0]['tool_id']} ({rows[0]['tier']}). Ask the client to call execute again.")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="switchboard")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("chat"); c.add_argument("--trace", action="store_true"); c.set_defaults(fn=cmd_chat)
    a = sub.add_parser("ask"); a.add_argument("request"); a.add_argument("--reply", action="append", help="answer to a question, in order")
    a.add_argument("--approve", action="store_true"); a.add_argument("--trace", action="store_true"); a.set_defaults(fn=cmd_ask)
    sub.add_parser("doctor").set_defaults(fn=cmd_doctor)
    k = sub.add_parser("compile"); k.add_argument("--enrich", action="store_true"); k.set_defaults(fn=cmd_compile)
    p = sub.add_parser("approve"); p.add_argument("id"); p.set_defaults(fn=cmd_approve)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
