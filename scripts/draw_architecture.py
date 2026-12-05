"""Draw docs/core-architecture.svg: Switchboard's core architecture, layer by layer.

    python scripts/draw_architecture.py

Seven layers top to bottom, the internals of every component, the stores, the models, the offline
compiler, and red step numbers that follow one request through the layers. Solid boxes are built and
tested; dashed boxes are designed only. Text is sized for Helvetica/Arial, the widest font a viewer
is likely to fall back to, and the script warns when a line would overflow its box.
"""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parents[1] / "docs" / "core-architecture.svg"

W = 1040
X0, X1 = 128, 1024                      # main column; the gutter on the left holds the layer labels
MAIN = X1 - X0
BG, BOX, LINE, LINE2, WHITE, RED = "#0d3a72", "#082a55", "#d9e8ff", "#9fb6d6", "#ffffff", "#e8553a"
KIND = {"LLM": "#ffc857", "CODE": "#5fe0c4", "HUMAN": "#ff9478", "STORE": "#a9c3ee", "LOCAL MODEL": "#5fe0c4"}
SANS = "'Schibsted Grotesk','Helvetica Neue',Helvetica,Arial,sans-serif"
DISPLAY = "'Barlow Condensed','Helvetica Neue',Helvetica,Arial,sans-serif"
MONO = "'DM Mono','SF Mono',Menlo,Consolas,monospace"
CHAR = {"body": 5.75, "mono": 6.05, "head": 8.7, "small": 5.3}   # rough px per character, Helvetica metrics

out: list[str] = []
warnings: list[str] = []


def t(x, y, s, cls="body", anchor="start", fill=None, weight=None):
    extra = (f' fill="{fill}"' if fill else "") + (f' font-weight="{weight}"' if weight else "")
    keep = ' xml:space="preserve"' if "  " in s else ""
    out.append(f'<text x="{x:.0f}" y="{y:.0f}" class="{cls}" text-anchor="{anchor}"{extra}{keep}>{escape(s)}</text>')


def fits(s, cls, width, where):
    est = len(s) * CHAR.get(cls, 5.75)
    if est > width:
        warnings.append(f"{where}: '{s[:40]}…' ~{est:.0f}px > {width:.0f}px")


def tag(x, y, kind):
    w = len(kind) * 6.2 + 12
    out.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="15" rx="2" fill="{KIND[kind]}"/>')
    t(x + w / 2, y + 11, kind, "tag", "middle", fill=BOX)
    return w


def box(x, y, w, h, title, lines=(), kinds=(), dashed=False, sub=None, mono_from=None, lh=14.5):
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    out.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="3" fill="{BOX}" fill-opacity=".78" '
               f'stroke="{LINE}" stroke-width="1.4"{dash}/>')
    tx = x + 12
    for k in kinds:
        tx += tag(tx, y + 10, k) + 5
    if dashed:
        t(x + w - 10, y + 21, "DESIGNED", "tagline", "end", fill=LINE2)
    t(x + 12, y + 44, title.upper(), "head")
    fits(title.upper(), "head", w - 24, title)
    yy = y + 44
    if sub:
        yy += 16
        t(x + 12, yy, sub, "small", fill=LINE2)
        fits(sub, "small", w - 24, title)
    yy += 8
    for i, s in enumerate(lines):
        cls = "mono" if (mono_from is not None and i >= mono_from[0] and i < mono_from[1]) or s.startswith("$ ") else "body"
        s = s[2:] if s.startswith("$ ") else s
        yy += lh
        t(x + 12, yy, s, cls)
        fits(s, cls, w - 24, title)
    if yy + 10 > y + h:
        warnings.append(f"{title}: text ends at {yy + 10:.0f}, box ends at {y + h:.0f}")


def pill(x, y, w, label, fill=BOX, stroke=LINE, ink=WHITE):
    out.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="24" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')
    t(x + w / 2, y + 16, label, "pill", "middle", fill=ink)


def arrow(x1, y1, x2, y2, dashed=False, color=LINE):
    dash = ' stroke-dasharray="4 4"' if dashed else ""
    out.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="{color}" stroke-width="1.4"{dash} marker-end="url(#ah)"/>')


def line(x1, y1, x2, y2, color=LINE, dashed=False):
    dash = ' stroke-dasharray="4 4"' if dashed else ""
    out.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="{color}" stroke-width="1.4"{dash}/>')


def step(x, y, n):
    out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="10" fill="{RED}" stroke="{BG}" stroke-width="2"/>')
    t(x, y + 4, str(n), "step", "middle", fill=WHITE)


def layer(y, h, code, name, what):
    out.append(f'<rect x="10" y="{y:.0f}" width="{W - 20}" height="{h:.0f}" fill="#ffffff" fill-opacity=".035"/>')
    line(10, y, W - 10, y, LINE2)
    t(22, y + 30, code, "lnum")
    t(22, y + 50, name, "lname")
    for i, s in enumerate(what):
        t(22, y + 68 + i * 13, s, "small", fill=LINE2)
        fits(s, "small", X0 - 30, name)


def connector(y, label):
    cx = X0 + 40
    arrow(cx, y - 2, cx, y + 20)
    t(cx + 12, y + 14, label, "small", fill=LINE2)


def chevrons(x, y, w, h, items, last_flat=False):
    n = len(items)
    cw = w / n
    for i, (head, *rest) in enumerate(items):
        x0 = x + i * cw
        tip = 10
        pts = [(x0, y), (x0 + cw - 4, y), (x0 + cw - 4 + tip, y + h / 2), (x0 + cw - 4, y + h), (x0, y + h)]
        if i:
            pts.append((x0 + tip, y + h / 2))
        if last_flat and i == n - 1:
            pts = [(x0, y), (x0 + cw - 4, y), (x0 + cw - 4, y + h), (x0, y + h), (x0 + tip, y + h / 2)]
        out.append('<polygon points="' + " ".join(f"{a:.0f},{b:.0f}" for a, b in pts) +
                   f'" fill="{BOX}" fill-opacity=".85" stroke="{LINE}" stroke-width="1.3"/>')
        tx = x0 + (18 if i else 10)
        t(tx, y + 19, head, "chev")
        fits(head, "head", cw - 30, head)
        for j, s in enumerate(rest):
            t(tx, y + 35 + j * 13, s, "small")
            fits(s, "small", cw - 26, head)


def cols(n, gap=12):
    w = (MAIN - gap * (n - 1)) / n
    return [(X0 + i * (w + gap), w) for i in range(n)]


# ------------------------------------------------------------------------------------------ drawing
def need(lines, sub=None, lh=14.5):
    """Height a box needs for its tag row, title, optional subtitle and body lines."""
    return 44 + (16 if sub else 0) + 8 + len(lines) * lh + 14


def row_of_boxes(y, specs, ncols):
    """specs: (title, lines, kinds, opts). Lays them out ncols per row; returns the bottom y."""
    c = cols(ncols)
    for r0 in range(0, len(specs), ncols):
        row = specs[r0:r0 + ncols]
        h = max(need(sp[1], sp[3].get("sub"), sp[3].get("lh", 14.5)) for sp in row)
        for i, (title, lines, kinds, opts) in enumerate(row):
            x, w = c[i]
            box(x, y, w, h, title, lines, kinds, **{k: v for k, v in opts.items() if not k.startswith('_')})
            for n, dx in opts.get("_steps", []):
                step(x + w - dx, y + 2, n)
        y += h + 10
    return y - 10


def draw() -> str:
    # header
    t(22, 40, "SWITCHBOARD · CORE ARCHITECTURE, LAYER BY LAYER", "title")
    t(22, 62, "Seven layers, top to bottom. Solid boxes are built and tested; dashed boxes are designed only. "
              "Red numbers follow one request,", "small", fill=LINE2)
    t(22, 78, "“Send an invoice for $50 to …” (the recipient is missing), through every layer: the steps are listed "
              "under the plate.", "small", fill=LINE2)
    y = 96

    def section(code, name, what, body):
        """Draw a layer: body(y_top) draws the content and returns its bottom y."""
        nonlocal y
        mark = len(out)
        bottom = body(y + 14)
        h = bottom - y + 14
        saved = out[mark:]
        del out[mark:]
        layer(y, h, code, name, what)
        out.extend(saved)
        y = y + h
        return y

    def gap(label):
        nonlocal y
        connector(y + 2, label)
        y += 26

    # ---- L1 interface
    section("L1", "INTERFACE", ["who calls in"], lambda y0: row_of_boxes(y0, [
        ("Terminal chat", ["$ cli chat  ·  Rich panels", "Questions and approval cards", "appear inline; --trace prints",
                           "every node as it runs."], ["HUMAN"], {"_steps": [(1, 8)]}),
        ("MCP server", ["stdio · exactly six tools for any", "harness: Claude Code, Cursor…", "R2 and above come back as an",
                        "approval card, never auto-run."], ["CODE"], {}),
        ("Out-of-band approval", ["$ cli approve <id>", "A person approves the card.", "Single use. The client model",
                                  "can never approve for itself."], ["HUMAN"], {}),
        ("Eval harness", ["$ run_retrieval · run_e2e", "72 requests + 8 chains; whole", "requests through the graph.",
                          "Replays from cache, no key."], ["CODE"], {})], 4))
    gap("Switchboard app · one Python process · a thread_id and user_id per conversation")

    # ---- L2 orchestration
    def l2(y0):
        gx, gw = X0, 478
        gh = 300
        out.append(f'<rect x="{gx}" y="{y0}" width="{gw}" height="{gh}" rx="3" fill="{BOX}" fill-opacity=".55" stroke="{LINE}" stroke-width="1.4"/>')
        tx = gx + 12 + tag(gx + 12, y0 + 10, "CODE") + 5
        tag(tx, y0 + 10, "LLM")
        t(gx + 12, y0 + 44, "THE GRAPH", "head")
        t(gx + gw - 12, y0 + 44, "every node is checkpointed", "small", "end", fill=LINE2)
        r1 = y0 + 62
        pill(gx + 14, r1, 76, "intake")
        step(gx + 14, r1 + 2, 2)
        arrow(gx + 92, r1 + 12, gx + 168, r1 + 12)
        pill(gx + 170, r1, 120, "orchestrate", fill=LINE, ink=BOX)
        step(gx + 290, r1 + 2, 3)
        arrow(gx + 292, r1 + 12, gx + 356, r1 + 12)
        pill(gx + 358, r1, 70, "answer")
        step(gx + 428, r1 + 2, 10)
        arrow(gx + 430, r1 + 12, gx + 450, r1 + 12)
        t(gx + 453, r1 + 16, "end", "small", fill=LINE2)
        bus = r1 + 50
        line(gx + 230, r1 + 24, gx + 230, bus)
        line(gx + 34, bus, gx + 446, bus)
        row2 = [("find", 46), ("execute", 66), ("approve", 68), ("ask_user", 70)]
        row3 = [("query_results", 102), ("search_docs", 92), ("search_system", 104)]
        ax = gx + 14
        for n, w in row2:
            arrow(ax + w / 2, bus, ax + w / 2, bus + 13)
            pill(ax, bus + 14, w, n)
            if n == "ask_user":
                step(ax + w, bus + 16, 5)
            ax += w + 40
        line(gx + 446, bus, gx + 446, bus + 48)
        line(gx + 65, bus + 48, gx + 446, bus + 48)
        ax = gx + 14
        for n, w in row3:
            arrow(ax + w / 2, bus + 48, ax + w / 2, bus + 59)
            pill(ax, bus + 60, w, n)
            ax += w + 14
        notes = ["Every ability returns to orchestrate. find → execute directly when a saved",
                 "workflow fits; execute → approve when the Guard says ASK. approve and",
                 "ask_user pause the graph with interrupt() until a person answers.",
                 "",
                 "intake is code: amounts, emails and ids are pulled from the text, and dates",
                 "are resolved (“last month” → 2026-11-01 to 11-30) before any model runs."]
        for i, s in enumerate(notes):
            t(gx + 14, bus + 112 + i * 14, s, "small", fill=LINE2)
            fits(s, "small", gw - 28, "graph notes")
        rx, rw = gx + gw + 12, MAIN - gw - 12
        a = ["The only agent that talks to the user. It sees the goal, known",
             "values, the plan, result handles (columns, row count, 3 rows)",
             "and skill notes only for the skills the plan needs.",
             "It never sees a tool schema: it calls one of six abilities, or",
             "answers. A step budget stops loops."]
        ha = need(a)
        box(rx, y0, rw, ha, "Orchestrator model", a, ["LLM"])
        b = ["$ messages goal known period plan results pending",
             "Saved to SQLite after every node. interrupt() pauses for a",
             "question or an approval; the same thread_id resumes it,",
             "even after a restart. Only the last few actions stay in the",
             "prompt; results stay in the workspace as handles."]
        box(rx, y0 + ha + 10, rw, gh - ha - 10, "Thread state", b, ["STORE"])
        return y0 + gh
    section("L2", "ORCHESTRATION", ["LangGraph", "StateGraph:", "plans, asks,", "decides"], l2)
    gap("plain function calls with typed results: no protocol inside one process")

    # ---- L3 capabilities
    section("L3", "CAPABILITIES", ["the agents behind", "the six abilities"], lambda y0: row_of_boxes(y0, [
        ("Tool Finder", ["0 scope   code  drop tools this user may not use",
                         "1 recall  code  BM25 + vectors, RRF, account vote  2,000→30",
                         "2 expand  code  add producers of the ids needed      30→36",
                         "3 choose  LLM   pick 1–5 tools, in order, from cards  36→1–5",
                         "4 cover   code  does every required input have a source?",
                         "Invented ids are dropped; without a model a rule chooser takes over.",
                         "Out: plan · missing inputs · skills (domain rules for the Orchestrator)."],
         ["CODE", "LLM"], {"sub": "goal in, an ordered plan of 1–5 tools out", "mono_from": (0, 5), "lh": 14, "_steps": [(4, 8)]}),
        ("Executor", ["1 bind inputs by code: ref(r1).id, the user's words, dates",
                      "2 model only if required inputs are still missing (trimmed schema)",
                      "3 the Guard decides: run, ask or block (L4)",
                      "4 call the gateway; follow pages; fan out for_each in code",
                      "5 400/422: look the error up in the docs, fix once, retry once",
                      "6 store the response as table rN; return a handle, not the payload"],
         ["CODE", "LLM"], {"sub": "runs one step, bound to that step's 1–5 tools only", "lh": 14, "_steps": [(6, 30), (8, 8)]}),
        ("Knowledge Agent · the RAG tool", ["route     keyword (error codes) · vector · tree (how-tos)",
                                            "retrieve  round 1 = vector + keyword; small chunk → parent",
                                            "grade     local cross-encoder; keep passages over a bar",
                                            "retry     rewrite the query, at most twice more",
                                            "answer    cited [1][2], or “not in the docs”",
                                            "Chunks follow headings; a table never loses its header row."],
         ["CODE", "LLM"], {"sub": "search_docs: answers from PayPal's docs, with citations", "mono_from": (0, 5), "lh": 14}),
        ("System Search · the system search tool", ["Catalog questions: “what can you do with invoices?”",
                                                    "→ 22 tools, each with its risk tier and what it needs.",
                                                    "Run questions: “what happened to my last request?”",
                                                    "→ ledger + checkpoints: waiting for approval, failed, done.",
                                                    "Pure code: no model call, so it answers even in an outage."],
         ["CODE"], {"sub": "search_system: what the system can do, and what it did", "lh": 14})], 2))
    gap("every call, no exceptions")

    # ---- L4 safety
    def l4(y0):
        chevrons(X0, y0, MAIN, 60, [("1 SCHEMA", "required inputs there,", "enums respected"),
                                    ("2 PROVENANCE", "every id, amount, email", "traced to a source"),
                                    ("3 PERMISSION", "may this user use", "this tool?"),
                                    ("4 RISK TIER", "R0–R4 from the", "policy file"),
                                    ("5 LIMITS", "$500 a call for R3,", "fan-out 25 items"),
                                    ("6 IDEMPOTENCY", "key = hash(thread,", "tool, args)")], last_flat=True)
        step(X0 + 6, y0, 7)
        r = y0 + 72
        dw = 206
        out.append(f'<rect x="{X0}" y="{r}" width="{dw}" height="40" rx="3" fill="{BOX}" stroke="{LINE}" stroke-width="1.4"/>')
        t(X0 + 10, r + 25, "DECIDE", "chev")
        pill(X0 + 64, r + 8, 40, "RUN", fill="#1d6b5c", stroke=KIND["CODE"])
        pill(X0 + 108, r + 8, 40, "ASK", fill="#6b5216", stroke=KIND["LLM"])
        pill(X0 + 152, r + 8, 48, "BLOCK", fill="#6b2a1d", stroke=KIND["HUMAN"])
        step(X0 + 128, r + 2, 8)
        tiers = [("R0", "read", "run"), ("R1", "draft, undoable", "run"), ("R2", "reaches a person", "ask"),
                 ("R3", "moves money", "ask + limit"), ("R4", "cannot be undone", "ask; can be off")]
        tx0 = X0 + dw + 10
        tw = (X1 - tx0) / 5
        for i, (rr, what, act) in enumerate(tiers):
            x = tx0 + i * tw
            out.append(f'<rect x="{x:.0f}" y="{r}" width="{tw - 6:.0f}" height="40" rx="2" fill="none" stroke="{LINE2}" stroke-width="1"/>')
            t(x + 9, r + 25, rr, "chev")
            t(x + 34, r + 17, what, "small")
            t(x + 34, r + 31, "→ " + act, "small", fill=KIND["LLM"] if act != "run" else KIND["CODE"])
            fits(what, "small", tw - 42, rr)
            fits("→ " + act, "small", tw - 42, rr)
        t(X0, r + 60, "Free-text fields (notes, memos) never count as a source: an invoice note cannot supply a refund "
                      "amount. The approval card is", "small", fill=LINE2)
        t(X0, r + 74, "built from the arguments by code, not written by a model. Every decision, with its reasons, goes "
                      "to the ledger.", "small", fill=LINE2)
        return r + 78
    section("L4", "SAFETY", ["the Guard:", "code only, so no", "model can talk", "past it"], l4)
    gap("approved calls only")

    # ---- L5 execution
    section("L5", "EXECUTION", ["calls out, keeps", "results out of", "prompts"], lambda y0: row_of_boxes(y0, [
        ("Gateway", ["The only code that calls an API.", "OAuth token cached, renewed on 401.", "429/5xx: 3 retries, same",
                     "PayPal-Request-Id. Circuit", "breaker per service."], ["CODE"], {"_steps": [(9, 8)]}),
        ("PayPal mock", ["Default. Enforces PayPal's rules:", "31-day search window, paging,", "draft before send, business",
                         "errors, idempotent replays."], ["CODE"], {}),
        ("PayPal sandbox", ["$ PAYPAL_MODE=sandbox", "api-m.sandbox.paypal.com", "Same calls, the real API. Built;",
                            "doctor checks the login; not yet", "run live end to end."], ["CODE"], {}),
        ("Result workspace", ["DuckDB. Each response → table rN.", "The model sees columns, row", "count and 3 rows, and asks in",
                              "read-only SQL. Totals come from", "the engine, never from a model."], ["STORE"], {})], 4))
    gap("reads and writes")

    # ---- L6 data and state
    section("L6", "DATA & STATE", ["what the layers", "above read and", "write"], lambda y0: row_of_boxes(y0, [
        ("Catalog", ["1,947 tool cards (cards.jsonl)", "deps.json · workflows · skills", "schemas/<id>.json, loaded",
                     "only by the Executor"], ["STORE"], {}),
        ("Tool index", ["BM25 + bge-small vectors over", "the cards, in memory;", "embeddings cached on disk"], ["STORE"], {}),
        ("Knowledge index", ["Heading-aware chunks · BM25", "· vectors · document trees", "(table-of-contents walk)"], ["STORE"], {}),
        ("Policies & prompts", ["policies/*.yaml: tiers, limits,", "dependency overrides · prompts/", "· config/models.yaml"], ["STORE"], {}),
        ("Checkpoints", ["SQLite (LangGraph SqliteSaver).", "Thread state after every node:", "pause, resume, replay."], ["STORE"], {}),
        ("Run ledger", ["SQLite, append-only. Every", "decision, approval, call and", "error, per thread and user."], ["STORE"], {}),
        ("Model cache", ["cache/llm/: every model answer,", "keyed by a hash of the request.", "SWITCHBOARD_REPLAY=1 replays",
                         "a run without a key."], ["STORE"], {}),
        ("Long-term memory", ["User defaults, aliases,", "learned examples."], ["STORE"], {"dashed": True})], 4))

    # ---- L7 models
    section("L7", "MODELS", ["free and local,", "one per role"], lambda y0: row_of_boxes(y0, [
        ("OpenRouter · free models", ["One model per role, from config/models.yaml:", "Orchestrator: nemotron-3-ultra (tool calls)",
                                      "Finder, Executor, Knowledge: nemotron-3.5-", "super-vl. Fallbacks: Gemma 4 26B / 31B.",
                                      "20 requests a minute, 50 a day."], ["LLM"], {}),
        ("Local CPU models", ["fastembed + ONNX, no API call:", "bge-small-en-v1.5 embeddings", "(tools and docs) · ms-marco MiniLM",
                              "cross-encoder grades doc passages", "(measured worse for tools: off there)."], ["LOCAL MODEL"], {}),
        ("QLoRA router", ["Qwen2.5-1.5B, 4-bit, LoRA rank 16.", "Would replace Finder stage 3 only", "if it matches accuracy at lower",
                          "cost and delay. Notebook ready,", "not trained yet."], ["LLM"], {"dashed": True})], 3))

    # ---- observe and learn (cross-cutting)
    section("↔", "ACROSS ALL", ["observe and", "learn"], lambda y0: row_of_boxes(y0, [
        ("Observe", ["LangSmith traces (env switch) · the ledger · tokens per role,",
                     "cached ones counted · the eval gate on every change."], ["CODE"], {}),
        ("Learn", ["Worked examples → cards · repeated plans → workflows ·",
                   "DSPy-tuned Finder prompt · QLoRA router. Promote if scores hold."], ["CODE", "LLM"], {"dashed": True})], 2))

    # ---- offline compiler
    def comp(y0):
        chevrons(X0, y0, MAIN, 78, [("SOURCES", "PayPal's 13 OpenAPI", "specs · 7 decoy APIs", "· Postman · MCP lists"),
                                    ("PARSE", "sources.py: one", "operation per", "endpoint"),
                                    ("DERIVE", "risk tier from verb", "+ policy overrides;", "dependency map"),
                                    ("ENRICH", "compact cards; model", "phrasings optional", "(cached)"),
                                    ("FILES IN GIT", "cards · deps ·", "schemas · stats,", "reviewed like code"),
                                    ("INDEX", "BM25 + vectors,", "built at start-up")], last_flat=True)
        return y0 + 78
    section("⚙", "OFFLINE", ["the compiler", "builds L6"], comp)

    # ---- legend
    ly = y + 18
    lx = 22
    for k in ("LLM", "CODE", "HUMAN", "STORE"):
        lx += tag(lx, ly, k) + 8
    out.append(f'<rect x="{lx + 6}" y="{ly}" width="28" height="15" fill="none" stroke="{LINE}" stroke-width="1.4"/>')
    t(lx + 40, ly + 12, "built and tested", "small")
    lx += 140
    out.append(f'<rect x="{lx}" y="{ly}" width="28" height="15" fill="none" stroke="{LINE}" stroke-width="1.4" stroke-dasharray="5 4"/>')
    t(lx + 34, ly + 12, "designed only", "small")
    step(lx + 138, ly + 7, 1)
    t(lx + 154, ly + 12, "a step of the example request", "small")
    t(X1, ly + 12, "SWITCHBOARD · REV 1.0 · 6 DEC 2026", "tagline", "end", fill=LINE2)
    return finish(int(ly + 34))


def finish(h: int) -> str:
    style = (f"<style>.title{{font:700 24px {DISPLAY};letter-spacing:.06em;fill:{WHITE}}}"
             f".head{{font:700 13px {DISPLAY};letter-spacing:.06em;fill:{WHITE}}}"
             f".chev{{font:700 12.5px {DISPLAY};letter-spacing:.06em;fill:{WHITE}}}"
             f".body{{font:400 11.5px {SANS};fill:{LINE}}}.small{{font:400 10.5px {SANS};fill:{LINE}}}"
             f".mono{{font:400 10.5px {MONO};fill:{LINE}}}.pill{{font:500 11px {MONO}}}"
             f".tag{{font:700 9px {MONO};letter-spacing:.06em}}.tagline{{font:500 9px {MONO};letter-spacing:.12em}}"
             f".step{{font:700 11px {SANS}}}.lnum{{font:700 26px {DISPLAY};fill:{WHITE}}}"
             f".lname{{font:700 11px {DISPLAY};letter-spacing:.01em;fill:{WHITE}}}</style>")
    defs = (f'<defs><pattern id="dots" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" '
            f'fill="{LINE}" fill-opacity=".14"/></pattern><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/></marker></defs>')
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" role="img" '
            f'aria-label="Switchboard core architecture in seven layers: interface, orchestration, capabilities, safety, '
            f'execution, data and state, models; plus observability, learning and the offline compiler.">')
    return "\n".join([head, style, defs, f'<rect width="{W}" height="{h}" fill="{BG}"/>',
                      f'<rect width="{W}" height="{h}" fill="url(#dots)"/>', *out, "</svg>"])


if __name__ == "__main__":
    svg = draw()
    OUT.write_text(svg)
    for w in warnings:
        print("WARN", w)
    print(f"wrote {OUT} ({len(svg):,} bytes, {len(warnings)} warnings)")
