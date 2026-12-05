"""The terminal chat, driven like a person would: typed lines in, panels out.
The model is scripted (no network, no quota); the chat loop, graph, Guard and mock PayPal are real."""
import io
import sys

from tests.conftest import FakeLLM


def _run_chat(monkeypatch, tmp_path, script, typed):
    import switchboard.app as app_mod
    from switchboard import cli
    from switchboard.guard.ledger import Ledger

    real = app_mod.Switchboard

    class Scripted(real):
        def __init__(self, **kw):
            super().__init__(llm=FakeLLM(script), ledger=Ledger(tmp_path / "ledger.db"), checkpoint_path=tmp_path / "ckpt.db")

    monkeypatch.setattr(app_mod, "Switchboard", Scripted)
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(line + "\n" for line in typed)))
    out = io.StringIO()
    monkeypatch.setattr(cli, "console", cli.Console(file=out, width=120, color_system=None))
    cli.main(["chat"])
    return out.getvalue()


INVOICE = {"orchestrator": [
    ("find", {"goal": "create and send a $50 invoice", "known": {"amount": "50"}}),
    ("ask_user", {"question": "Who should I send the invoice to?"}),
    ("execute", {"step": 0}),
    ("execute", {"step": 1, "inputs": {"invoice_id": "ref(r1).id"}}),
    ("answer", {"text": "Invoice sent to priya@example.com."}),
]}


def test_chat_question_then_approval_then_answer(monkeypatch, tmp_path):
    screen = _run_chat(monkeypatch, tmp_path, INVOICE, ["Send an invoice for $50 to", "priya@example.com", "y"])
    assert "Who should I send the invoice to?" in screen            # the question panel
    assert "Approval needed (R2)" in screen                         # the approval card, built by code
    assert "invoices/{invoice_id}/send" in screen and "priya@example.com" in screen
    assert "Invoice sent to priya@example.com." in screen           # the answer panel
    from switchboard.guard.ledger import Ledger
    sent = Ledger(tmp_path / "ledger.db").query("SELECT * FROM ledger WHERE tool_id LIKE '%invoices.send' AND decision = 'ok'")
    assert len(sent) == 1                                           # a "yes" sends it, exactly once


def test_chat_declined_approval_sends_nothing(monkeypatch, tmp_path):
    script = {"orchestrator": INVOICE["orchestrator"][:4] + [("answer", {"text": "Not sent. The draft is saved."})]}
    screen = _run_chat(monkeypatch, tmp_path, script, ["Send an invoice for $50 to", "priya@example.com", "n"])
    assert "Approval needed (R2)" in screen
    assert "Not sent. The draft is saved." in screen
    from switchboard.guard.ledger import Ledger
    sent = Ledger(tmp_path / "ledger.db").query("SELECT * FROM ledger WHERE tool_id LIKE '%invoices.send' AND decision = 'ok'")
    assert not sent                                                 # a "no" means the send never ran
