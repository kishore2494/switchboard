"""The gateway: the only code that talks to PayPal. Mock by default; the real sandbox with PAYPAL_MODE=sandbox.

Handles what a model should never have to think about:
  * retries on 429 / 5xx / timeouts, three at most, with the SAME PayPal-Request-Id (safe to repeat)
  * a circuit breaker per service, so a dead dependency fails fast instead of piling up retries
  * OAuth tokens: fetch, cache, refresh on 401 and replay
"""
from __future__ import annotations

import os
import re
import time

from .. import config
from ..events import emit
from .paypal_mock import MockPayPal
from langsmith import traceable  # a no-op unless LANGSMITH_TRACING=true and a key are set

SANDBOX = "https://api-m.sandbox.paypal.com"


class CircuitOpen(RuntimeError):
    pass


class Gateway:
    def __init__(self, mode: str | None = None, mock: MockPayPal | None = None, backoff: float = 0.5):
        self.mode = mode or config.paypal_mode()
        self.mock = mock or MockPayPal()
        self.backoff = backoff
        self.failures: dict[str, int] = {}
        self.open_until: dict[str, float] = {}
        self._token: tuple[str, float] | None = None

    # ------------------------------------------------------------------ public
    @traceable(name="Gateway HTTP call", run_type="tool")
    def call(self, card: dict, schema: dict, args: dict, request_id: str | None) -> tuple[int, dict]:
        service = card["service"]
        if self.open_until.get(service, 0) > time.time():
            raise CircuitOpen(f"{service} is failing; paused for {int(self.open_until[service] - time.time())}s")
        last = (0, {})
        for attempt in range(4):
            t0 = time.perf_counter()
            try:
                status, body = self._send(card, schema, args, request_id)
            except Exception as exc:          # network error or timeout
                status, body = 599, {"name": "NETWORK_ERROR", "message": str(exc)[:200]}
            emit("gateway", "http", f"{card['method']} {card['path']} → {status}", target="PayPal sandbox" if self.mode == "sandbox" else "mock PayPal",
                 method=card["method"], path=card["path"], args=args, status=status, attempt=attempt + 1, request_id=request_id,
                 ms=round((time.perf_counter() - t0) * 1000, 1), response=body)
            if status == 429 or status >= 500:
                last = (status, body)
                if attempt < 3:
                    time.sleep(self.backoff * 2 ** attempt)
                    continue
                self._trip(service)
                return last
            self.failures[service] = 0
            return status, body
        return last

    def _trip(self, service: str) -> None:
        self.failures[service] = self.failures.get(service, 0) + 1
        if self.failures[service] >= 3:
            self.open_until[service] = time.time() + 30

    # ------------------------------------------------------------------ transports
    def _send(self, card, schema, args, request_id):
        if self.mode != "sandbox":
            return self.mock.call(card["op"], args, request_id)
        return self._sandbox(card, schema, args, request_id)

    def _token_value(self, refresh: bool = False) -> str:
        import httpx
        if self._token and not refresh and self._token[1] > time.time() + 60:
            return self._token[0]
        cid, secret = os.getenv("PAYPAL_CLIENT_ID"), os.getenv("PAYPAL_CLIENT_SECRET")
        if not cid or not secret:
            raise RuntimeError("PAYPAL_MODE=sandbox needs PAYPAL_CLIENT_ID and PAYPAL_CLIENT_SECRET in .env")
        r = httpx.post(f"{SANDBOX}/v1/oauth2/token", auth=(cid, secret), data={"grant_type": "client_credentials"}, timeout=30)
        r.raise_for_status()
        data = r.json()
        self._token = (data["access_token"], time.time() + int(data.get("expires_in", 3000)))
        return self._token[0]

    def _sandbox(self, card, schema, args, request_id, replayed: bool = False):
        import httpx
        path = card["path"]
        query, body = {}, args.get("body")
        for p in (schema or {}).get("params", []):
            if p["name"] in args and p.get("in") == "path":
                path = path.replace("{" + p["name"] + "}", str(args[p["name"]]))
            elif p["name"] in args and p.get("in") == "query":
                query[p["name"]] = args[p["name"]]
        path = re.sub(r"\{(\w+)\}", lambda m: str(args.get(m.group(1), m.group(0))), path)
        headers = {"Authorization": f"Bearer {self._token_value()}", "Content-Type": "application/json",
                   "Prefer": "return=representation"}
        if request_id:
            headers["PayPal-Request-Id"] = request_id
        r = httpx.request(card["method"], SANDBOX + path, params=query, json=body, headers=headers, timeout=60)
        if r.status_code == 401 and not replayed:
            self._token_value(refresh=True)
            return self._sandbox(card, schema, args, request_id, replayed=True)
        try:
            return r.status_code, (r.json() if r.content else {})
        except ValueError:
            return r.status_code, {"raw": r.text[:500]}
