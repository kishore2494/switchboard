import os
import pathlib
import tempfile

import pytest

os.environ.setdefault("SWITCHBOARD_TODAY", "2026-12-05")
os.environ["PAYPAL_MODE"] = "mock"

from switchboard.llm import LLMUnavailable  # noqa: E402


class FakeLLM:
    """A scripted stand-in for the model, so graph wiring is tested without network or quota.

    script: {role: [response, ...]}. Orchestrator responses are (ability, args) tuples; other roles
    return dicts (json) or strings (text). An empty queue raises LLMUnavailable, which exercises
    the code fallbacks (rule chooser, extractive answers).
    """

    def __init__(self, script: dict | None = None):
        self.script = {k: list(v) for k, v in (script or {}).items()}
        self.calls = []

    def _pop(self, role):
        q = self.script.get(role) or []
        if not q:
            raise LLMUnavailable(f"no scripted response for {role}")
        return q.pop(0)

    def chat(self, role, messages, tools=None):
        self.calls.append((role, messages))
        r = self._pop(role)
        if isinstance(r, tuple):
            name, args = r
            return {"content": "", "tool_calls": [{"name": name, "args": args, "id": f"c{len(self.calls)}"}], "model": "fake", "usage": {}}
        return {"content": r if isinstance(r, str) else str(r), "tool_calls": [], "model": "fake", "usage": {}}

    def json(self, role, prompt, system=None):
        self.calls.append((role, prompt))
        r = self._pop(role)
        return r if isinstance(r, dict) else {}

    def text(self, role, prompt, system=None):
        self.calls.append((role, prompt))
        return str(self._pop(role))


@pytest.fixture
def tmpdir_path():
    return pathlib.Path(tempfile.mkdtemp())


@pytest.fixture
def make_app(tmpdir_path):
    from switchboard.app import Switchboard
    from switchboard.guard.ledger import Ledger

    def _make(script, **kw):
        return Switchboard(llm=FakeLLM(script), ledger=Ledger(tmpdir_path / "ledger.db"),
                           checkpoint_path=tmpdir_path / "ckpt.db", **kw)
    return _make
