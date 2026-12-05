"""A small event stream: every part of the system reports what it is doing, so the web console can show it live.

Each event is {"ts", "agent", "kind", "title", "data"}. Agents: graph, orchestrator, model, finder, executor,
guard, gateway, knowledge, system, workspace, ledger. Nothing listens by default, and then emit() costs nothing.
The console runs one request at a time, so a single process-wide listener is enough (LangGraph may run a node
on a worker thread, which a thread-local or context variable would not follow).
"""
from __future__ import annotations

import json
import time
from contextlib import contextmanager

_LISTENER = None
_MAX_STR = 6000


def _clip(v):
    if isinstance(v, str):
        return v if len(v) <= _MAX_STR else v[:_MAX_STR] + f"… [{len(v) - _MAX_STR:,} more characters]"
    if isinstance(v, dict):
        return {str(k): _clip(x) for k, x in list(v.items())[:200]}
    if isinstance(v, (list, tuple, set)):
        return [_clip(x) for x in list(v)[:200]]
    if isinstance(v, (int, float, bool)) or v is None:
        return v
    return str(v)


def emit(agent: str, kind: str, title: str, **data) -> None:
    fn = _LISTENER
    if fn is None:
        return
    try:
        fn({"ts": time.time(), "agent": agent, "kind": kind, "title": title, "data": json.loads(json.dumps(_clip(data), default=str))})
    except Exception:   # observing must never break the work being observed
        pass


def listening() -> bool:
    return _LISTENER is not None


@contextmanager
def listen(fn):
    global _LISTENER
    prev, _LISTENER = _LISTENER, fn
    try:
        yield
    finally:
        _LISTENER = prev


class Timer:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.ms = round((time.perf_counter() - self.t0) * 1000, 1)
        return False
