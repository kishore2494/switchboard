"""Check the LangSmith wiring without a LangSmith account.

The LangSmith SDK is pointed at a small local server that records what it receives. Three requests
run with the models switched off (no key needed). The check passes if the LangGraph run tree and
Switchboard's own spans (Tool Finder, Executor, Guard, Gateway, Knowledge Agent) arrive.

    python -m tests.langsmith_capture_check

With a real key, set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env instead: the same spans
go to smith.langchain.com, plus every model call (LangChain traces ChatOpenAI itself).
"""
import gzip
import os
import re
import sys
import tempfile
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

RECEIVED: list[bytes] = []


class Capture(BaseHTTPRequestHandler):
    def _ok(self):
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(b"{}")

    def do_GET(self):
        self._ok()

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        if self.headers.get("content-encoding") == "gzip":
            body = gzip.decompress(body)
        RECEIVED.append(body)
        self._ok()

    do_PATCH = do_POST

    def log_message(self, *args):
        pass


def main() -> int:
    server = HTTPServer(("127.0.0.1", 0), Capture)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ.update(LANGSMITH_TRACING="true", LANGSMITH_API_KEY="local-capture-only",
                      LANGSMITH_ENDPOINT=f"http://127.0.0.1:{server.server_port}", LANGSMITH_PROJECT="switchboard-check")
    os.environ.setdefault("SWITCHBOARD_TODAY", "2026-12-05")
    os.environ["PAYPAL_MODE"] = "mock"

    from switchboard.app import Switchboard
    from switchboard.guard.ledger import Ledger

    tmp = Path(tempfile.mkdtemp())
    sb = Switchboard(ledger=Ledger(tmp / "ledger.db"), checkpoint_path=tmp / "ckpt.db", user_id="langsmith-check")
    sb.llm.off = True
    for q in ["Refund $900 of transaction 8F1CBFNO6B9M80O2R", "Is there a dispute open from user_123?",
              "How many days can one transaction search cover?"]:
        out = sb.send(q)
        print(f"ran: {q} -> {out['type']}")

    from langsmith.run_trees import get_cached_client
    get_cached_client().flush()
    time.sleep(2)

    names = Counter(m.decode(errors="replace") for b in RECEIVED for m in re.findall(rb'"name":\s*"([^"]{1,60})"', b))
    want = ["LangGraph", "intake", "orchestrate", "find", "execute", "answer", "search_docs",
            "Tool Finder", "Executor", "Guard (code only)", "Gateway HTTP call", "Knowledge Agent"]
    print(f"\n{len(RECEIVED)} uploads received")
    ok = True
    for n in want:
        print(f"{'PASS' if names[n] else 'FAIL'}  {n:20s} {names[n]} span(s)")
        ok &= bool(names[n])
    print("\nLangSmith wiring works" if ok else "\nsome spans are missing")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
