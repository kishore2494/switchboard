"""Wires the parts together. One object, used by the CLI, the MCP server, the tests and the evals."""
from __future__ import annotations

import sqlite3
import uuid

from langgraph.types import Command

from . import config
from .catalog.store import load
from .executor.executor import Executor
from .executor.gateway import Gateway
from .finder.finder import ToolFinder
from .finder.index import HybridIndex
from .guard.ledger import Ledger
from .knowledge.agent import KnowledgeAgent
from .orchestrator.graph import OrchestratorGraph
from .system_search import SystemSearch


class Switchboard:
    def __init__(self, llm=None, catalog_size: int | None = None, gateway: Gateway | None = None, ledger: Ledger | None = None,
                 checkpoint_path=None, prefer: tuple = ("paypal",), user_id: str = "demo-user"):
        if llm is None:
            from .llm import LLM
            llm = LLM()
        self.llm = llm
        full = load()
        self.catalog = full.subset(catalog_size) if catalog_size else full
        index = HybridIndex(full.entries())
        if catalog_size:
            keep = {c["id"] for c in self.catalog.cards} | {w["id"] for w in self.catalog.workflows} | {s["id"] for s in self.catalog.skills}
            index = index.subset(keep)
        self.ledger = ledger or Ledger()
        self.gateway = gateway or Gateway()
        self.finder = ToolFinder(self.catalog, index, llm=llm, prefer=prefer)
        self.knowledge = KnowledgeAgent(llm=llm)
        self.executor = Executor(self.catalog, self.gateway, self.ledger, llm=llm, knowledge=self.knowledge)
        self.system = SystemSearch(self.catalog, self.ledger, finder=self.finder, knowledge=self.knowledge)
        acct = self.gateway.mock.data["account"]
        self.account = {"currency": acct["currency"], "merchant_email": acct["merchant_email"]}
        from langgraph.checkpoint.sqlite import SqliteSaver
        conn = sqlite3.connect(str(checkpoint_path or (config.VAR / "checkpoints.db")), check_same_thread=False)
        self.graph = OrchestratorGraph(llm, self.finder, self.executor, self.knowledge, self.system, self.account).build(SqliteSaver(conn))
        self.user_id = user_id

    # ------------------------------------------------------------------ conversation API
    def _cfg(self, thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}, "recursion_limit": 60}

    def _outcome(self, thread_id: str, out: dict) -> dict:
        if out.get("__interrupt__"):
            payload = out["__interrupt__"][0].value
            return {"thread_id": thread_id, "type": payload["kind"], **payload, "state": out}
        return {"thread_id": thread_id, "type": "answer", "text": out.get("final") or "", "state": out}

    def send(self, text: str, thread_id: str | None = None) -> dict:
        thread_id = thread_id or f"t-{uuid.uuid4().hex[:8]}"
        out = self.graph.invoke({"messages": [{"role": "user", "content": text}], "thread_id": thread_id, "user_id": self.user_id},
                                self._cfg(thread_id))
        return self._outcome(thread_id, out)

    def resume(self, thread_id: str, value) -> dict:
        """Answer a question (a string) or an approval ({"approved": bool})."""
        out = self.graph.invoke(Command(resume=value), self._cfg(thread_id))
        return self._outcome(thread_id, out)
