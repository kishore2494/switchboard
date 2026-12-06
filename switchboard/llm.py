"""Model access: free OpenRouter models through LangChain's ChatOpenAI, one model per role.

What this layer adds, because the free tier allows 20 requests/minute and 50 (or 1,000) a day:
  * a disk cache: the same request is never paid for twice; committed caches make runs replayable
  * replay mode (SWITCHBOARD_REPLAY=1): answer only from the cache, never touch the network
  * OpenRouter fallbacks: if a free model is down or rate-limited upstream, the next one answers
  * a client-side rate limiter and retries with backoff on 429/5xx
  * token accounting per role, so evals can report what each agent really used
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import defaultdict
from pathlib import Path

from . import config
from .events import emit

CACHE_DIR = config.ROOT / "cache" / "llm"
USAGE: dict[str, dict[str, int]] = defaultdict(lambda: {"calls": 0, "cached": 0, "input_tokens": 0, "output_tokens": 0,
                                                        "cached_input_tokens": 0})


class LLMUnavailable(RuntimeError):
    pass


class ReplayMiss(LLMUnavailable):
    pass


def reset_usage() -> None:
    USAGE.clear()


class _RateLimiter:
    def __init__(self, per_minute: int):
        self.per_minute, self.stamps, self.lock = per_minute, [], threading.Lock()

    def wait(self) -> None:
        with self.lock:
            now = time.time()
            self.stamps = [t for t in self.stamps if now - t < 60]
            if len(self.stamps) >= self.per_minute:
                time.sleep(60 - (now - self.stamps[0]) + 0.1)
            self.stamps.append(time.time())


def extract_json(text: str) -> dict:
    """Free models wrap JSON in prose or code fences. Take the first balanced object."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S)
    if fence:
        text = fence.group(1)
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                esc = (ch == "\\") and not esc
                if ch == '"' and not esc:
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    raise ValueError("no JSON object in model output")


def _who(role: str) -> str:
    return {"orchestrator": "the Orchestrator", "finder": "the Tool Finder", "executor": "the Executor",
            "knowledge": "the Knowledge Agent"}.get(role, role)


class LLM:
    def __init__(self, replay: bool | None = None, cache_dir: Path = CACHE_DIR):
        self.cfg = config.models()
        self.replay = replay if replay is not None else os.getenv("SWITCHBOARD_REPLAY") == "1"
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.limiter = _RateLimiter(self.cfg["limits"]["requests_per_minute"])
        self._clients = {}
        self.off = False      # the console's "code only" switch
        self.down = None      # set once the free daily limit is hit, so later calls fail fast instead of burning time

    # ------------------------------------------------------------------ plumbing
    def _client(self, role: str):
        if role not in self._clients:
            from langchain_openai import ChatOpenAI
            key = os.getenv("OPENROUTER_API_KEY")
            if not key:
                raise LLMUnavailable("OPENROUTER_API_KEY is not set (put it in .env)")
            r = self.cfg["roles"][role]
            self._clients[role] = ChatOpenAI(
                model=r["model"], base_url=self.cfg["base_url"], api_key=key, temperature=r.get("temperature", 0),
                timeout=120, max_retries=0,
                default_headers={"X-Title": "Switchboard"},
                extra_body={"models": [r["model"], *r.get("fallbacks", [])]} if r.get("fallbacks") else None)
        return self._clients[role]

    def _key(self, role: str, messages: list[dict], tools: list | None) -> str:
        r = self.cfg["roles"][role]
        blob = json.dumps({"m": r["model"], "f": r.get("fallbacks"), "msgs": messages, "tools": tools}, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:24]

    # ------------------------------------------------------------------ public API
    def chat(self, role: str, messages: list[dict], tools: list | None = None) -> dict:
        """messages: [{"role": "system"|"user"|"assistant"|"tool", "content": str, ...}]
        Returns {"content", "tool_calls": [{"name", "args", "id"}], "model", "usage"}."""
        key = self._key(role, messages, tools)
        path = self.cache_dir / f"{key}.json"
        r = self.cfg["roles"][role]
        seen = {"role": role, "model": r["model"], "fallbacks": r.get("fallbacks", []), "cache_key": key,
                "messages": [{"role": m["role"], "content": str(m.get("content", ""))} for m in messages],
                "tools": [t["function"]["name"] for t in tools or []]}
        if self.off:   # code-only means no model output at all, not even a cached one
            emit("model", "skipped", f"No model call for {_who(role)}: models are switched off", **seen)
            raise LLMUnavailable("switched off in the console (code-only mode)")
        if path.exists():
            USAGE[role]["cached"] += 1
            hit = json.loads(path.read_text())
            USAGE[role]["cached_input_tokens"] += (hit.get("usage") or {}).get("input_tokens", 0)   # so a replay reports the same tokens
            emit("model", "llm", f"Cached answer for {_who(role)}; no request sent", **seen, cached=True, ms=0,
                 model_used=hit.get("model"), usage=hit.get("usage"), reply=hit.get("content"), tool_calls=hit.get("tool_calls"))
            return hit
        if self.replay:
            emit("model", "error", f"No cached answer for {_who(role)} in replay mode", **seen)
            raise ReplayMiss(f"no cached answer for this {role} request (replay mode)")
        if self.down:
            emit("model", "skipped", f"No model call for {_who(role)}: {self.down}", **seen)
            raise LLMUnavailable(self.down)
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
        lc = []
        for m in messages:
            if m["role"] == "system":
                lc.append(SystemMessage(m["content"]))
            elif m["role"] == "user":
                lc.append(HumanMessage(m["content"]))
            elif m["role"] == "assistant":
                lc.append(AIMessage(m.get("content", ""), tool_calls=m.get("tool_calls", [])))
            elif m["role"] == "tool":
                lc.append(ToolMessage(m["content"], tool_call_id=m["tool_call_id"]))
        client = self._client(role)
        runnable = client.bind_tools(tools, tool_choice="auto") if tools else client
        last = None
        t0 = time.perf_counter()
        for attempt in range(4):
            self.limiter.wait()
            try:
                msg = runnable.invoke(lc)
                break
            except Exception as exc:   # 429 / 5xx / timeouts: back off, OpenRouter's fallbacks cover provider outages
                last = exc
                text = str(exc)
                emit("model", "retry", f"Model call for {_who(role)} failed (attempt {attempt + 1})", **seen, error=text[:600])
                if "401" in text or "invalid api key" in text.lower():
                    raise LLMUnavailable("OpenRouter rejected the API key") from exc
                if "free-models-per-day" in text or "daily" in text.lower() and "429" in text:
                    self.down = "free-tier daily request limit reached (50/day, or 1,000/day with $10 of credit)"
                    emit("model", "error", f"Model unavailable for {_who(role)}: {self.down}", **seen)
                    raise LLMUnavailable(self.down) from exc
                time.sleep(min(30, 3 * 2 ** attempt))
        else:
            emit("model", "error", f"Model call for {_who(role)} failed after retries", **seen, error=str(last)[:600])
            raise LLMUnavailable(f"model call failed after retries: {last}")
        usage = getattr(msg, "usage_metadata", None) or {}
        out = {"content": msg.content if isinstance(msg.content, str) else json.dumps(msg.content),
               "tool_calls": [{"name": t["name"], "args": t.get("args") or {}, "id": t.get("id") or f"call_{n}"}
                              for n, t in enumerate(getattr(msg, "tool_calls", []) or [])],
               "model": (msg.response_metadata or {}).get("model_name", self.cfg["roles"][role]["model"]),
               "usage": {"input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0)}}
        USAGE[role]["calls"] += 1
        USAGE[role]["input_tokens"] += out["usage"]["input_tokens"]
        USAGE[role]["output_tokens"] += out["usage"]["output_tokens"]
        path.write_text(json.dumps(out, indent=1))
        emit("model", "llm", f"{out['model']} answered for {_who(role)}", **seen, cached=False, ms=round((time.perf_counter() - t0) * 1000),
             model_used=out["model"], usage=out["usage"], reply=out["content"], tool_calls=out["tool_calls"])
        return out

    def json(self, role: str, prompt: str, system: str | None = None) -> dict:
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        out = self.chat(role, msgs)
        try:
            return extract_json(out["content"])
        except ValueError:
            # one repair attempt: show the model its own output
            msgs += [{"role": "assistant", "content": out["content"][:2000]},
                     {"role": "user", "content": "That was not valid JSON. Reply with the JSON object only."}]
            return extract_json(self.chat(role, msgs)["content"])

    def text(self, role: str, prompt: str, system: str | None = None) -> str:
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        return re.sub(r"<think>.*?</think>", "", self.chat(role, msgs)["content"], flags=re.S).strip()


def quota() -> dict:
    """Ask OpenRouter how many free-model requests are left today. Never prints the key."""
    import httpx
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        return {"error": "OPENROUTER_API_KEY not set"}
    r = httpx.get("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {key}"}, timeout=20)
    if r.status_code != 200:
        return {"error": f"HTTP {r.status_code}"}
    data = r.json().get("data", {})
    return {k: data.get(k) for k in ("label", "usage", "limit", "is_free_tier", "free_model_daily_requests", "rate_limit") if k in data}
