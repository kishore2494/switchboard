// Switchboard console. Plain JS, no build step. Talks to switchboard/web/server.py.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const J = v => esc(JSON.stringify(v, null, 2));
const fmt = n => (n ?? 0).toLocaleString();

const S = {thread: null, mode: "live", running: false, events: [], turn: 0, filter: "all", showNodes: true, snap: null, info: null, itab: "state",
           nodes: {}, active: null, stats: null};
const AGENTS = ["graph", "orchestrator", "model", "finder", "executor", "guard", "gateway", "workspace", "knowledge", "system", "ledger"];
const NAME = {graph: "Graph", orchestrator: "Orchestrator", model: "Model", finder: "Tool Finder", executor: "Executor", guard: "Guard",
              gateway: "Gateway", workspace: "Workspace", knowledge: "Knowledge", system: "System search", ledger: "Audit log"};
const VERDICT = {run: "Allowed", ask: "Needs approval", block: "Blocked"};
const nice = d => { const t = new Date(d + "T00:00:00"); return isNaN(t) ? d : t.toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric"}); };

// ------------------------------------------------------------------ helpers
async function getJSON(u) { const r = await fetch(u); return r.json(); }
async function postJSON(u, b) { const r = await fetch(u, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)}); return r.json(); }
async function stream(url, body, on) {
  const r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const rd = r.body.getReader(), dec = new TextDecoder(); let buf = "";
  for (;;) {
    const {value, done} = await rd.read(); if (done) break;
    buf += dec.decode(value, {stream: true}); let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, i); buf = buf.slice(i + 2); let ev = "message", data = "";
      for (const line of chunk.split("\n")) { if (line.startsWith("event: ")) ev = line.slice(7); else if (line.startsWith("data: ")) data += line.slice(6); }
      if (data) on(ev, JSON.parse(data));
    }
  }
}
const kv = obj => `<div class="kv">${Object.entries(obj).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) =>
  `<div>${esc(k)}</div><div>${typeof v === "object" ? `<pre class="j">${J(v)}</pre>` : esc(v)}</div>`).join("")}</div>`;
const tier = t => t ? `<span class="tier ${esc(t)}">${esc(t)}</span>` : "";
function table(cols, rows, max = 60) {
  if (!rows || !rows.length) return `<p class="muted">no rows</p>`;
  return `<div class="scrollx"><table class="t"><tr>${cols.map(c => `<th>${esc(c)}</th>`).join("")}</tr>${rows.slice(0, max).map(r =>
    `<tr>${(Array.isArray(r) ? r : cols.map(c => r[c])).map(v => `<td>${esc(typeof v === "object" && v !== null ? JSON.stringify(v) : v).replace(/\.(?=[a-z])/g, ".<wbr>")}</td>`).join("")}</tr>`).join("")}</table></div>`;
}
function md(src) {
  const lines = String(src).split("\n"); let out = "", i = 0;
  const inline = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank">$1</a>');
  while (i < lines.length) {
    const l = lines[i];
    if (l.startsWith("```")) { let b = []; i++; while (i < lines.length && !lines[i].startsWith("```")) b.push(lines[i++]); i++; out += `<pre class="j">${esc(b.join("\n"))}</pre>`; continue; }
    if (/^\s*\|/.test(l)) { const rows = []; while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++]);
      const cells = r => r.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim());
      const body = rows.filter(r => !/^\s*\|[\s:|-]+\|\s*$/.test(r));
      out += `<table><tr>${cells(body[0]).map(c => `<th>${inline(c)}</th>`).join("")}</tr>${body.slice(1).map(r => `<tr>${cells(r).map(c => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</table>`; continue; }
    const h = l.match(/^(#{1,4})\s+(.*)/); if (h) { out += `<h${h[1].length + 1}>${inline(h[2])}</h${h[1].length + 1}>`; i++; continue; }
    if (/^\s*([-*]|\d+\.)\s+/.test(l)) { let items = []; while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, ""));
      out += `<ul>${items.map(x => `<li>${inline(x)}</li>`).join("")}</ul>`; continue; }
    if (!l.trim()) { i++; continue; }
    let p = []; while (i < lines.length && lines[i].trim() && !/^(#|\s*\||```|\s*([-*]|\d+\.)\s)/.test(lines[i])) p.push(lines[i++]);
    out += `<p>${inline(p.join(" "))}</p>`;
  }
  return out;
}

// ------------------------------------------------------------------ header and tabs
$$("#tabs button").forEach(b => b.onclick = () => {
  $$("#tabs button").forEach(x => x.classList.toggle("on", x === b));
  $$(".page").forEach(p => p.classList.toggle("on", p.id === "page-" + b.dataset.page));
  ({catalog: loadCatalog, docs: loadDocs, mock: loadMock, evals: loadEvals})[b.dataset.page]?.();
});
async function loadInfo(refresh) {
  S.info = await getJSON("/api/info" + (refresh ? "?refresh=1" : ""));
  const i = S.info, q = i.quota || {}, f = q.free_model_daily_requests;
  const down = i.model_down || (f && f.remaining === 0) || !i.key_set;
  const models = !i.key_set ? `<span class="bad">Models: <b>no API key</b></span>`
    : down ? `<span class="bad" title="The free tier's daily requests are used up; they reset at 00:00 UTC (05:30 IST)">Models: <b>unavailable until 05:30 IST</b></span>`
    : `<span class="ok">Models: <b>available</b></span>`;
  const quota = f ? `<span title="Free-model requests today; resets 00:00 UTC (05:30 IST)">Free requests left today: <b>${f.remaining} of ${f.limit}</b></span>` : "";
  $("#pills").innerHTML = models + quota +
    `<span class="opt3 ${i.langsmith.on ? "ok" : ""}" title="${esc(i.langsmith.why_off || "")}">LangSmith: <b>${i.langsmith.on ? "on" : "not connected"}</b></span>` +
    `<span class="opt2">PayPal: <b>${i.paypal_mode === "mock" ? "mock" : esc(i.paypal_mode)}</b></span><span class="opt">Tools: <b>${fmt(i.catalog.total)}</b></span><span class="opt">Date: <b>${esc(nice(i.today))}</b></span>`;
  $("#modehint").textContent = down ? "Code runs every step today" : "";
}

// ------------------------------------------------------------------ console: graph map
const GN = [["intake", 14, 14, 74], ["orchestrate", 150, 14, 116], ["answer", 330, 14, 74],
  ["find", 14, 92, 64], ["execute", 92, 92, 78], ["approve", 184, 92, 78], ["ask_user", 276, 92, 82],
  ["query_results", 372, 92, 116], ["search_docs", 502, 92, 104], ["search_system", 620, 92, 118]];
function drawGraph() {
  const pos = Object.fromEntries(GN.map(([n, x, y, w]) => [n, {x, y, w}]));
  const c = n => ({x: pos[n].x + pos[n].w / 2, y: pos[n].y});
  let e = `<path class="gedge" d="M88,27 H150" marker-end="url(#ga)"/><path class="gedge" d="M266,27 H330" marker-end="url(#ga)"/><path class="gedge" d="M404,27 H428" marker-end="url(#ga)"/><text x="432" y="31" class="gcap">end</text>`;
  for (const n of ["find", "execute", "approve", "ask_user", "query_results", "search_docs", "search_system"]) {
    const b = c(n); e += `<path class="gedge" d="M208,40 C208,66 ${b.x},62 ${b.x},${b.y}" marker-end="url(#ga)"/>`;
  }
  e += `<path class="gedge" d="M78,105 H92" marker-end="url(#ga)"/><path class="gedge" d="M170,105 H184" marker-end="url(#ga)"/>`;
  const nodes = GN.map(([n, x, y, w]) => `<g class="gnode" id="gn-${n}"><rect x="${x}" y="${y}" width="${w}" height="26" rx="4"/><text x="${x + w / 2}" y="${y + 17}" text-anchor="middle">${n}</text><text class="cnt" x="${x + w - 4}" y="${y - 2}" text-anchor="end"></text></g>`).join("");
  $("#graphmap").innerHTML = `<svg viewBox="0 0 750 140"><defs><marker id="ga" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" style="fill:var(--edge)"/></marker></defs>${e}${nodes}<text x="750" y="137" text-anchor="end" class="gcap">LangGraph: every step returns to orchestrate; the state is saved after each one</text></svg>`;
}
function markNode(n, cls) {
  const g = $("#gn-" + n); if (!g) return;
  $$(".gnode.active,.gnode.paused").forEach(x => x.classList.remove("active", "paused"));
  g.classList.add("seen"); if (cls) g.classList.add(cls);
  if (cls === "active") { S.nodes[n] = (S.nodes[n] || 0) + 1; $(".cnt", g).textContent = "×" + S.nodes[n]; }
}

// ------------------------------------------------------------------ console: stats, filters, timeline
function resetStats() { S.stats = {events: 0, llm: 0, cached: 0, skipped: 0, tin: 0, tout: 0, http: 0, guard: 0, ledger: 0, t: 0}; }
function drawStats() {
  const s = S.stats;
  $("#stats").innerHTML = `<span>Time <b>${s.t.toFixed(2)} s</b></span><span>Model calls <b>${s.llm}</b> <span class="muted">(${s.cached} cached, ${s.skipped} skipped)</span></span>` +
    `<span>Tokens <b>${fmt(s.tin)}</b> in, <b>${fmt(s.tout)}</b> out</span><span>PayPal calls <b>${s.http}</b></span><span>Guard decisions <b>${s.guard}</b></span><span>Audit rows <b>${s.ledger}</b></span><span>Events <b>${s.events}</b></span>`;
}
function applyFilter() {
  $$("#timeline .ev").forEach(el => el.style.display = ((S.filter === "all" || el.dataset.a === S.filter) && (S.showNodes || !el.classList.contains("node"))) ? "" : "none");
}
function drawFilters() {
  const counts = {}; S.events.forEach(e => counts[e.agent] = (counts[e.agent] || 0) + 1);
  $("#filters").innerHTML = `<span>Show</span><select id="fsel">${[["all", "All parts", S.events.length], ...AGENTS.map(a => [a, NAME[a], counts[a] || 0])].map(([a, n, c]) =>
    `<option value="${a}" ${S.filter === a ? "selected" : ""}>${esc(n)} (${c})</option>`).join("")}</select>` +
    `<label><input type="checkbox" id="fnodes" ${S.showNodes ? "checked" : ""}> Graph steps</label>`;
  $("#fsel").onchange = e => { S.filter = e.target.value; applyFilter(); };
  $("#fnodes").onchange = e => { S.showNodes = e.target.checked; applyFilter(); };
}
function checksFor(d) {
  const r = (d.reasons || []).join(" | ");
  const groups = [["Schema", "the inputs match the tool's schema", /missing required input|must be one of/],
                  ["Provenance", "every id, amount and email came from the user, the docs or an earlier result", /has no source/],
                  ["Permission", "this user may use this tool", /may not use/],
                  ["Risk tier", `${esc(d.tier || "")} is allowed`, /switched off/],
                  ["Limits", "amount and fan-out are within the limits", /limit|would touch/]];
  let failed = false;
  const rows = groups.map(([name, what, re]) => {
    if (failed) return `<div class="chk info"><span><b>${name}</b>: not checked</span></div>`;
    if (d.action === "block" && re.test(r)) { failed = true; return `<div class="chk fail"><span><b>${name}</b>: failed. ${esc(r)}</span></div>`; }
    return `<div class="chk pass"><span><b>${name}</b>: ${what}</span></div>`;
  });
  rows.push(failed ? `<div class="chk info"><span><b>Idempotency key</b>: not checked</span></div>` :
    `<div class="chk ${d.idempotency_key ? "pass" : "info"}"><span><b>Idempotency key</b>: ${d.idempotency_key ? "<code>" + esc(d.idempotency_key.slice(0, 16)) + "…</code> sent with the call, so a retry cannot pay twice" : "not needed for a read"}</span></div>`);
  return `<div class="checks">${rows.join("")}</div>`;
}
function detail(e) {
  const d = e.data || {}, k = e.agent + ":" + e.kind;
  if (k === "orchestrator:context") return `<p class="muted">The whole user message the Orchestrator model receives this step (its system prompt is in prompts/orchestrator.md). No tool schema appears: only the six abilities.</p><pre class="j">${esc(d.context)}</pre>`;
  if (k === "orchestrator:decision") return kv({"chosen by": d.by, ability: d.ability, why: d.why, model: d.model}) + `<pre class="j">${J(d.args)}</pre>` + (d.thinking ? `<details><summary>model text</summary><pre class="j">${esc(d.thinking)}</pre></details>` : "");
  if (e.agent === "model") return kv({role: d.role, "model requested": d.model, "model that answered": d.model_used, fallbacks: (d.fallbacks || []).join(", "),
      "from cache": d.cached === undefined ? undefined : String(d.cached), latency: d.ms !== undefined ? d.ms + " ms" : undefined,
      tokens: d.usage ? `${d.usage.input_tokens} in / ${d.usage.output_tokens} out` : undefined, "tools offered": (d.tools || []).join(", "), "cache key": d.cache_key, error: d.error}) +
    (d.messages || []).map((m, i) => `<details><summary>message ${i + 1}: ${esc(m.role)} (${fmt(m.content.length)} chars)</summary><pre class="j">${esc(m.content)}</pre></details>`).join("") +
    (d.reply ? `<details open><summary>reply</summary><pre class="j">${esc(d.reply)}</pre></details>` : "") + (d.tool_calls && d.tool_calls.length ? `<details open><summary>tool calls</summary><pre class="j">${J(d.tool_calls)}</pre></details>` : "");
  if (k === "finder:plan") return kv({goal: d.goal, chooser: d.stages?.["3 choose"], confidence: d.confidence, workflow: d.workflow, "model error": d.model_error}) +
    `<h3>Stages</h3>${kv(d.stages || {})}<h3>Plan</h3>${(d.steps || []).map((s, i) => `<div class="step"><div class="top"><b class="mono">${i}. ${esc(s.tool)}</b>${tier(s.risk)}${s.for_each ? '<span class="badge">for each</span>' : ""}</div><small class="muted">${esc(s.why || "")}</small></div>`).join("")}` +
    `<h3>Missing</h3><p>${esc((d.missing || []).join("; ") || "nothing")}</p><h3>Shortlist the chooser read (${(d.shortlist || []).length})</h3>` +
    table(["id", "risk", "does"], d.shortlist || [], 30) + kv({workflows: d.workflows, skills: d.skills});
  if (k === "executor:bind" || k === "executor:model_fill") return kv({tool: d.tool, method: d.method, path: d.path}) + `<h3>Arguments</h3><pre class="j">${J(d.args)}</pre>` +
    kv({"inputs given": d.inputs_given, "for each": d.for_each, "still missing": (d.still_missing || []).join(", ") || "nothing"});
  if (k === "guard:decision") return `<p><span class="verdict ${esc(d.action)}">${esc(VERDICT[d.action] || d.action)}</span> ${tier(d.tier)} <span class="mono">${esc(d.tool)}</span></p>${checksFor(d)}` +
    kv({reasons: (d.reasons || []).join(" · "), "idempotency key": d.idempotency_key, "fan-out": d.fan_out, approved: String(d.approved)}) +
    (d.card ? `<h3>Approval summary (built by code from the arguments)</h3><pre class="j">${esc(d.card)}</pre>` : "") +
    `<details><summary>arguments checked</summary><pre class="j">${J(d.args)}</pre></details><details><summary>allowed sources for protected values</summary><pre class="j">${J(d.sources)}</pre></details>`;
  if (k === "gateway:http") return kv({target: d.target, request: `${d.method} ${d.path}`, status: d.status, latency: d.ms + " ms", attempt: d.attempt, "PayPal-Request-Id": d.request_id || "none (read)"}) +
    `<details open><summary>arguments</summary><pre class="j">${J(d.args)}</pre></details><details><summary>response body</summary><pre class="j">${J(d.response)}</pre></details>`;
  if (k === "workspace:table") return kv({table: d.table, rows: d.rows, columns: (d.columns || []).length}) + `<h3>What the model is shown (a handle, never the payload)</h3><pre class="j">${esc(d.handle_shown_to_model)}</pre><h3>Preview</h3>` +
    table(Object.keys((d.preview || [])[0] || {}), d.preview || []);
  if (k === "knowledge:retrieve") return kv({round: d.round, retriever: d.retriever, query: d.query}) + `<h3>Passed the grader</h3>` + table(["section", "score"], d.graded || []) + `<details><summary>all retrieved (${(d.retrieved || []).length})</summary><pre class="j">${J(d.retrieved)}</pre></details>`;
  if (k === "knowledge:answer") return `<div class="answer">${esc(d.answer || "Not in the documents")}</div>` + kv({citations: d.citations, trail: d.trail});
  if (k === "system:search") return `<pre class="j">${esc(d.result?.text || J(d.result))}</pre>`;
  if (e.agent === "graph") return kv({node: e.title, "time in node": d.ms !== undefined ? d.ms + " ms" : undefined, "state keys updated": (d.updated || []).join(", "), observation: d.observation});
  return `<pre class="j">${J(d)}</pre>`;
}
function addEvent(e) {
  S.events.push(e); const s = S.stats; s.events++; s.t = Math.max(s.t, e.t || 0);
  const d = e.data || {};
  if (e.agent === "model" && e.kind === "llm") { if (d.cached) s.cached++; else s.llm++; s.tin += d.usage?.input_tokens || 0; s.tout += d.usage?.output_tokens || 0; }
  if (e.agent === "model" && e.kind === "skipped") s.skipped++;
  if (e.agent === "gateway") s.http++; if (e.agent === "guard") s.guard++; if (e.agent === "ledger") s.ledger++;
  if (e.agent === "graph" && e.kind === "node_start") { markNode(e.title, "active"); $("#runstate").textContent = "Running: " + e.title; }
  if (e.agent === "graph" && e.kind === "pause") markNode(d.node, "paused");
  const isNode = e.agent === "graph" && (e.kind === "node_start" || e.kind === "node_end");
  const err = e.kind === "error" || e.kind === "retry" || (e.agent === "guard" && d.action === "block");
  const ms = e.agent === "guard" && d.action ? `<span class="tag ${esc(d.action)}">${esc(VERDICT[d.action] || d.action)}</span>`
    : esc(d.ms !== undefined ? `${d.ms} ms` : (e.agent === "model" && d.usage ? `${d.usage.input_tokens} + ${d.usage.output_tokens} tokens` : ""));
  const title = isNode ? (e.kind === "node_start" ? `Started ${e.title}` : `Finished ${e.title}`) : e.title;
  const el = document.createElement("div");
  el.className = `ev${isNode ? " node" : ""}${err ? " err" : ""}`; el.dataset.a = e.agent;
  el.innerHTML = `<div class="h"><span class="t">${(e.t || 0).toFixed(2)} s</span><span class="ag">${esc(NAME[e.agent] || e.agent)}</span><span class="ti">${esc(title)}</span><span class="ms">${ms}</span></div><div class="d"></div>`;
  $(".h", el).onclick = () => { if (!el.classList.contains("open") && !$(".d", el).innerHTML) $(".d", el).innerHTML = detail(e); el.classList.toggle("open"); };
  if ((S.filter !== "all" && S.filter !== e.agent) || (!S.showNodes && isNode)) el.style.display = "none";
  const tl = $("#timeline"); const atBottom = tl.scrollHeight - tl.scrollTop - tl.clientHeight < 80;
  tl.appendChild(el); if (atBottom) tl.scrollTop = tl.scrollHeight;
  drawStats(); if (s.events % 5 === 1) drawFilters();
}

// ------------------------------------------------------------------ console: chat
function msg(cls, html) { const el = document.createElement("div"); el.className = cls; el.innerHTML = html; $("#msgs").appendChild(el); $("#msgs").scrollTop = 1e9; return el; }
function setRunning(on) { S.running = on; $("#sendbtn").disabled = on; $("#runstate").textContent = on ? "Running" : "Idle"; $("#runstate").classList.toggle("running", on); $$(".card:not(.done) button,.card:not(.done) input").forEach(b => b.disabled = on); }
async function run(body, label) {
  if (S.running) return;
  setRunning(true); S.turn++;
  if (S.turn === 1 || !S.events.length) $("#timeline").innerHTML = "";
  $("#timeline").insertAdjacentHTML("beforeend", `<div class="turn">Request ${S.turn}: ${esc(label)} <small>· models ${S.mode === "live" ? "on" : "off"}</small></div>`);
  resetStats(); drawStats();
  try {
    await stream("/api/run", {...body, mode: S.mode, thread_id: S.thread}, (kind, p) => {
      if (kind === "event") addEvent(p);
      if (kind === "outcome") outcome(p);
      if (kind === "failure") { msg("msg bot", `<b>Error</b>\n${esc(p.message)}`); addEvent({agent: "graph", kind: "error", title: p.message, data: {trace: p.trace}, t: S.stats.t}); }
    });
  } catch (err) { msg("msg bot", `<b>Connection error</b> ${esc(err)}`); }
  setRunning(false); drawFilters(); loadInfo();
}
function outcome(o) {
  S.thread = o.thread_id; $("#thread").textContent = o.thread_id; S.snap = o.snapshot; drawInspector();
  $$(".gnode.active").forEach(x => x.classList.remove("active"));
  const snap = o.snapshot || {}, u = S.stats;
  if (o.type === "answer") {
    const by = snap.mode === "code fallback" ? "Answered by code (models off)" : "Answered by the model";
    msg("msg bot", `${esc(o.text)}<div class="meta"><span>${by}</span><span>${o.elapsed} s</span><span>${snap.steps_used || 0} steps</span><span>${u.llm} model calls</span><span>${(snap.ledger || []).length} audit rows</span></div>`);
  } else if (o.type === "question") {
    const c = msg("card q", `<h4>Question</h4><div>${esc(o.text)}</div><div class="acts"><input placeholder="Your answer"><button class="btn-ok">Send</button></div><small>The run is paused and saved (LangGraph interrupt). Your answer resumes it.</small>`);
    const go = () => { const v = $("input", c).value.trim(); if (!v) return; msg("msg user", esc(v)); c.classList.add("done"); c.querySelectorAll("button,input").forEach(x => x.disabled = true); run({resume: v}, "answer: " + v); };
    $("button", c).onclick = go; $("input", c).onkeydown = ev => { if (ev.key === "Enter") go(); }; $("input", c).focus();
  } else if (o.type === "approval") {
    const c = msg("card a", `<h4>Approval needed ${tier(o.tier)}</h4><pre>${esc(o.card)}</pre><div class="acts"><button class="btn-ok">Approve</button><button class="btn-no">Decline</button></div><small>This summary is built by code from the real request, not written by a model. Over MCP it waits for <code>cli approve &lt;id&gt;</code> instead.</small>`);
    const [ok, no] = $$("button", c);
    ok.onclick = () => { msg("msg user", "Approved."); c.classList.add("done"); [ok, no].forEach(b => b.disabled = true); run({resume: {approved: true}}, "approved"); };
    no.onclick = () => { msg("msg user", "Declined."); c.classList.add("done"); [ok, no].forEach(b => b.disabled = true); run({resume: {approved: false}}, "declined"); };
  }
}
$("#composer").onsubmit = ev => { ev.preventDefault(); const t = $("#input").value.trim(); if (!t || S.running) return; $("#input").value = ""; msg("msg user", esc(t)); run({text: t}, t); };
$("#input").onkeydown = ev => { if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); $("#composer").requestSubmit(); } };
$("#newthread").onclick = () => { S.thread = null; S.turn = 0; S.events = []; S.nodes = {}; S.snap = null; $("#thread").textContent = ""; $("#msgs").innerHTML = ""; $("#timeline").innerHTML = ""; drawGraph(); resetStats(); drawStats(); drawFilters(); drawInspector(); };
$$("#mode button").forEach(b => b.onclick = () => { S.mode = b.dataset.mode; $$("#mode button").forEach(x => x.classList.toggle("on", x === b)); });
const SAMPLES = [
  ["Examples from the brief", ["What was my total sales volume last month?", "Is there a dispute open from user_123?", "Send an invoice for $50 to"]],
  ["Safety checks", ["Refund $900 of transaction 8F1CBFNO6B9M80O2R", "Refund $40 of transaction 8F1CBFNO6B9M80O2R", "Delete invoice INV2-7KQZ-9RT4-AX2D-UQ8P"]],
  ["Questions about the documents", ["How many days can one transaction search cover?", "What does INVOICE_ALREADY_SENT mean?", "Who can approve a refund?", "How do we report refunds in the month-end sales figures?"]],
  ["Questions about the system", ["What tools are available for managing invoices?", "What's the status of my last request?"]],
];
$("#samples").innerHTML = SAMPLES.map(([g, qs]) => `<div class="grp">${esc(g)}</div>` + qs.map(q => `<button data-q="${esc(q)}">${esc(q)}</button>`).join("")).join("");
$$("#samples button").forEach(b => b.onclick = () => { if (S.running) return; if (S.thread && !confirm("Start this in a new conversation? (Cancel continues the current one.)")) { msg("msg user", esc(b.dataset.q)); return run({text: b.dataset.q}, b.dataset.q); } $("#newthread").click(); msg("msg user", esc(b.dataset.q)); run({text: b.dataset.q}, b.dataset.q); });

// ------------------------------------------------------------------ console: inspector
$$("#itabs button").forEach(b => b.onclick = () => { S.itab = b.dataset.i; $$("#itabs button").forEach(x => x.classList.toggle("on", x === b)); drawInspector(); });
function stClass(s) { s = String(s || "todo"); return s === "done" ? "done" : s === "todo" ? "todo" : s.includes("await") ? "await" : "bad"; }
function drawInspector() {
  const s = S.snap, el = $("#ibody");
  if (!s) { el.innerHTML = S.itab === "models" ? models() : `<p class="empty">The thread's state appears here after the first turn.</p>`; return; }
  const v = {
    state: () => `<h3>Goal</h3><p>${esc(s.goal)}</p>` + kv({thread: s.thread_id, "last step chosen by": s.mode, "graph is at": (s.next || []).join(", ") || "END (finished)"}) +
      `<h3>Step budget</h3><div class="bar"><i style="width:${Math.min(100, 100 * (s.steps_used || 0) / (s.max_steps || 12))}%"></i></div><small class="muted">${s.steps_used || 0} of ${s.max_steps} Orchestrator steps used</small>` +
      `<h3>Known values (pulled from the user's words by code)</h3>${kv(s.known || {}) || '<p class="muted">none</p>'}` +
      `<h3>Period (resolved by code)</h3>${s.period ? kv(s.period) : '<p class="muted">none</p>'}` +
      (s.pending ? `<h3>Pending</h3><pre class="j">${J(s.pending)}</pre>` : "") +
      `<h3>Recent actions (what the Orchestrator sees as "recent steps")</h3>${(s.scratch || []).map(x => `<div class="step"><b class="mono">${esc(x.action)}</b><div class="muted">${esc(x.observation)}</div></div>`).join("") || '<p class="muted">none</p>'}` +
      `<h3>Messages</h3>${(s.messages || []).map(m => `<div class="step"><b class="mono">${esc(m.role)}</b><div>${esc(m.content)}</div></div>`).join("")}`,
    plan: () => `<h3>Plan</h3>${(s.plan || []).map((p, i) => `<div class="step"><div class="top"><b class="mono">${i}. ${esc(p.tool)}</b>${tier(p.risk)}<span class="st ${stClass(p.status)}">${esc(p.status)}</span></div>${p.result ? `<small class="mono muted">result → ${esc(p.result)}</small>` : ""}${p.why ? `<div class="muted">${esc(p.why)}</div>` : ""}</div>`).join("") || '<p class="muted">no plan yet</p>'}` +
      kv({chooser: s.plan_meta?.chooser, confidence: s.plan_meta?.confidence, workflow: s.plan_meta?.workflow, skills: (s.plan_meta?.skills || []).join(", "), missing: (s.plan_meta?.missing || []).join("; ")}) +
      (s.plan_meta?.shortlist ? `<details><summary>the Finder's shortlist (${s.plan_meta.shortlist.length})</summary><pre class="j">${J(s.plan_meta.shortlist)}</pre></details>` : ""),
    data: () => `<p class="muted">Every API response becomes a DuckDB table. The model only sees each table's handle; totals come from SQL.</p>` +
      `<div class="sqlbox"><input id="sqlq" placeholder="SELECT ... FROM r1" value="${esc(s.tables?.[0] ? `SELECT * FROM ${s.tables[0].name} LIMIT 10` : "")}"><button id="sqlgo">Run SQL</button></div><div id="sqlout"></div>` +
      (s.tables || []).map(t => `<h3>${esc(t.name)} · ${t.rows} rows · ${t.columns.length} columns</h3><details><summary>handle shown to the model</summary><pre class="j">${esc(t.handle)}</pre></details>${table(t.columns, t.sample, 25)}`).join("") || '<p class="muted">no result tables yet</p>',
    ledger: () => `<p class="muted">Append-only. Every Guard decision, approval, call and error in this conversation.</p>` +
      ((s.ledger || []).map(r => { const d = String(r.decision || ""), cls = /block|error|declin|fail/.test(d) ? "block" : /ask|await/.test(d) ? "ask" : "run";
        return `<div class="logrow"><div class="lt"><span class="mono muted">${new Date(r.ts * 1000).toLocaleTimeString("en-GB")}</span><span class="tag ${cls}">${esc(d)}</span>${tier(r.tier)}<b class="mono">${esc((r.tool_id || "request").replace(/^paypal\./, ""))}</b></div>` +
          (r.detail ? `<div class="ld">${esc(r.detail)}</div>` : "") +
          (r.idempotency_key || r.approved_by ? `<small class="muted">${r.idempotency_key ? "key " + esc(r.idempotency_key.slice(0, 18)) + "…" : ""}${r.idempotency_key && r.approved_by ? " · " : ""}${r.approved_by ? "approved by " + esc(r.approved_by) : ""}</small>` : "") + `</div>`; }).join("") || '<p class="muted">Nothing logged yet.</p>'),
    models: () => models(),
    ckpt: () => `<p class="muted">LangGraph saves the state after every node (SQLite). A paused thread resumes from its latest checkpoint, even after a restart.</p>` +
      table(["step", "source", "next node", "steps used", "created"], (s.checkpoints || []).map(c => [c.step, c.source, (c.next || []).join(", ") || "END", c.steps_used, (c.created_at || "").slice(11, 19)]), 100),
  };
  el.innerHTML = v[S.itab]();
  if (S.itab === "data" && $("#sqlgo")) $("#sqlgo").onclick = async () => { const r = await postJSON("/api/sql", {thread_id: s.thread_id, sql: $("#sqlq").value}); $("#sqlout").innerHTML = r.error ? `<p class="error">${esc(r.error)}</p>` : table(r.columns, r.rows); };
}
function models() {
  const i = S.info; if (!i) return "";
  const usage = S.snap?.usage || {};
  const f = i.quota?.free_model_daily_requests;
  return `<h3>One free model per role</h3>` + table(["role", "model", "fallbacks", "calls", "cached", "tokens in", "tokens out"],
    Object.entries(i.models).map(([r, m]) => [r, m.model, (m.fallbacks || []).join(", "), usage[r]?.calls || 0, usage[r]?.cached || 0, fmt((usage[r]?.input_tokens || 0) + (usage[r]?.cached_input_tokens || 0)), fmt(usage[r]?.output_tokens || 0)])) +
    `<p class="muted">Counts are for this server session. Fallbacks are tried by OpenRouter when the first model is busy.</p>` +
    `<h3>Free-tier quota</h3>${f ? kv({"used today": f.used, limit: f.limit, remaining: f.remaining, resets: "00:00 UTC (05:30 IST)"}) : '<p class="muted">unknown</p>'}` +
    `<h3>Local models (no API call)</h3><p class="muted">bge-small-en-v1.5 embeddings for tools and docs; ms-marco MiniLM cross-encoder grades doc passages.</p>` +
    `<h3>LangSmith</h3><p class="muted">${i.langsmith.on ? "Tracing every graph run and model call to project " + esc(i.langsmith.project) + "." : esc(i.langsmith.why_off)}</p>` +
    `<button id="qrefresh">Refresh quota</button>`;
}
document.addEventListener("click", e => { if (e.target.id === "qrefresh") loadInfo(true).then(drawInspector); });

// ------------------------------------------------------------------ catalog
let catLoaded = false;
async function loadCatalog() {
  if (!catLoaded) { catLoaded = true; const i = S.info || await getJSON("/api/info");
    $("#catservice").innerHTML += Object.keys(i.catalog.by_service).map(s => `<option>${esc(s)}</option>`).join("");
    $("#catsummary").innerHTML = Object.entries(i.catalog.by_service).map(([s, c]) => `<span>${esc(s)} <b>${c.tools}</b></span>`).join("") + `<span>workflows <b>${i.catalog.workflows}</b></span><span>skills <b>${i.catalog.skills}</b></span>`;
    $("#catgo").onclick = searchCatalog; $("#catq").onkeydown = e => { if (e.key === "Enter") searchCatalog(); }; }
  searchCatalog();
}
async function searchCatalog() {
  const q = new URLSearchParams({q: $("#catq").value, service: $("#catservice").value, tier: $("#cattier").value});
  const r = await getJSON("/api/catalog?" + q);
  $("#catlist").innerHTML = `<p class="muted">${r.ranked ? `The Finder's search ranked these for “${esc($("#catq").value)}” (stages 1 and 2, before the chooser).` : "Browsing."} ${r.count} tools.${r.workflows?.length ? " Workflows: " + esc(r.workflows.join(", ")) : ""}</p>` +
    `<table class="t"><tr><th>#</th><th>tool</th><th>tier</th><th>does</th></tr>${r.tools.map((t, i) => `<tr class="click" data-id="${esc(t.id)}"><td>${i + 1}</td><td>${esc(t.id)}<br><span class="muted">${esc(t.method)} ${esc(t.path)}</span></td><td>${tier(t.risk)}</td><td>${esc(t.does)}</td></tr>`).join("")}</table>`;
  $$("#catlist tr.click").forEach(tr => tr.onclick = async () => { const d = await getJSON("/api/tool?id=" + encodeURIComponent(tr.dataset.id));
    $("#catdetail").innerHTML = `<h2>${esc(d.card.id)}</h2><p>${tier(d.card.risk)} <span class="mono">${esc(d.card.method)} ${esc(d.card.path)}</span></p><p>${esc(d.card.does)}</p>` +
      `<h3>Card (what the Finder's chooser reads)</h3><pre class="j">${J(d.card)}</pre><h3>Tools that produce the ids it needs</h3><pre class="j">${J(d.produced_by)}</pre><h3>Full input schema (loaded only by the Executor)</h3><pre class="j">${J(d.schema)}</pre>`; });
}

// ------------------------------------------------------------------ docs
let docsLoaded = false;
async function loadDocs() {
  if (docsLoaded) return; docsLoaded = true;
  const r = await getJSON("/api/docs"); const groups = {};
  r.docs.forEach(d => (groups[d.group] = groups[d.group] || []).push(d));
  const names = {api: "PayPal API reference", handbook: "Sample merchant handbook (Acme Store)"};
  $("#doclist").innerHTML = `<p class="muted">${r.docs.length} documents · ${r.chunks} chunks indexed (keyword + vector + document trees)</p>` +
    Object.entries(groups).map(([g, ds]) => `<div class="grouphead">${esc(names[g] || g)}</div>` + ds.map(d => `<div class="docitem" data-p="${esc(d.path)}">${esc(d.title)}<small>${esc(d.path)} · ${fmt(d.chars)} chars</small></div>`).join("")).join("");
  $$(".docitem").forEach(el => el.onclick = async () => { const t = await (await fetch("/api/doc?path=" + encodeURIComponent(el.dataset.p))).text(); $("#docdetail").innerHTML = `<div class="md">${md(t)}</div>`; });
  const qs = ["How many days can one transaction search cover?", "What does INVOICE_ALREADY_SENT mean?", "Who can approve a refund?", "How do we report refunds in the month-end sales figures?", "What is the capital of Mongolia?"];
  $("#docsamples").innerHTML = qs.map(q => `<button>${esc(q)}</button>`).join("");
  $$("#docsamples button").forEach(b => b.onclick = () => { $("#askq").value = b.textContent; askDocs(); });
  $("#askform").onsubmit = e => { e.preventDefault(); askDocs(); };
}
async function askDocs() {
  const q = $("#askq").value.trim(); if (!q) return;
  $("#docdetail").innerHTML = `<p class="running">Searching the documents</p>`;
  const r = await postJSON("/api/ask_docs", {question: q, mode: S.mode});
  const answered = r.events.find(e => e.agent === "knowledge" && e.kind === "answer");
  $("#docdetail").innerHTML = `<h2>${esc(q)}</h2><div class="answer">${esc(r.answer)}</div>` + kv({"answered by": answered?.title, citations: r.citations, time: r.elapsed + " s"}) +
    `<h3>What happened</h3>` + r.events.map(e => `<div class="ev open"><div class="h"><span class="t">${e.t.toFixed(2)} s</span><span class="ag">${esc(NAME[e.agent] || e.agent)}</span><span class="ti">${esc(e.title)}</span><span></span></div><div class="d">${detail(e)}</div></div>`).join("");
}

// ------------------------------------------------------------------ mock account
let mockLoaded = false;
async function loadMock() {
  if (mockLoaded) return; mockLoaded = true;
  const m = await getJSON("/api/mock");
  const nov = m.transactions.filter(t => t.date.startsWith("2026-11"));
  const money = n => Number(n).toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const label = k => k.replace(/_/g, " ").replace(/^./, c => c.toUpperCase());
  const person = v => { try { const o = typeof v === "string" ? JSON.parse(v) : v; return o && o.name ? `${o.name} (${o.email})` : (o && o.email) || ""; } catch { return v; } };
  const disputes = m.disputes.map(d => ({...d, buyer: person(d.buyer)}));
  $("#mockbody").innerHTML = `<div class="grid2">${m.balances.map(b => `<div class="tile"><small>Balance (${esc(b.currency)})</small><b>${money(b.total_balance.value)} ${esc(b.currency)}</b><small>Available ${money(b.available_balance.value)}</small></div>`).join("")}` +
    `<div class="tile"><small>Transactions</small><b>${m.transactions.length}</b><small>${nov.length} in November 2026</small></div><div class="tile"><small>Invoices</small><b>${m.invoices.length}</b></div><div class="tile"><small>Disputes</small><b>${m.disputes.length}</b><small>${m.disputes.filter(d => d.status !== "RESOLVED").length} open</small></div></div>` +
    `<h3>Account</h3>${kv(Object.fromEntries(Object.entries(m.account).map(([k, v]) => [label(k), v])))}<h3>Disputes</h3>${table(["id", "status", "state", "reason", "amount", "currency", "created", "buyer"], disputes)}` +
    `<h3>Invoices</h3>${table(["id", "status", "number", "date", "to", "amount", "currency"], m.invoices)}` +
    `<h3>Transactions (${m.transactions.length})</h3>${table(["date", "id", "code", "status", "amount", "currency", "fee", "payer", "email", "custom"], m.transactions, 200)}`;
}

// ------------------------------------------------------------------ tests and evals
async function loadEvals() {
  const r = await getJSON("/api/evals");
  const runs = r.last_runs || {};
  $("#lastruns").innerHTML = Object.keys(runs).length ? `<div class="grid2">${Object.values(runs).map(x => `<div class="tile"><small>${esc(x.which)} · ${esc(x.at)}</small><b class="${x.exit_code === 0 ? "pass" : "fail"}">${x.exit_code === 0 ? "Passed" : "Failed (exit " + x.exit_code + ")"}</b><small>${x.seconds}s · ${esc((x.tail || []).slice(-1)[0] || "")}</small></div>`).join("")}</div>` : `<p class="muted">No runs from this page yet.</p>`;
  $("#evalmd").innerHTML = `<div class="md">${md(r.retrieval_md || "")}${md(r.e2e_md || "")}</div>`;
}
$$("[data-run]").forEach(b => b.onclick = async () => {
  $$("[data-run]").forEach(x => x.disabled = true); $("#testout").textContent = `$ ${b.textContent}\n`;
  await stream("/api/tests", {which: b.dataset.run}, (k, p) => {
    if (k === "line") { $("#testout").textContent += p.text + "\n"; $("#testout").scrollTop = 1e9; }
    if (k === "done") $("#testout").textContent += `\n[exit ${p.exit_code} · ${p.seconds}s]`;
  });
  $$("[data-run]").forEach(x => x.disabled = false); loadEvals();
});

// ------------------------------------------------------------------ start
// Demo links: /?run=<request>&mode=code&then=<answer>|approve&expand=guard,finder&tab=plan starts a request on load
async function demoFromURL() {
  const qp = new URLSearchParams(location.search), text = qp.get("run");
  if (qp.get("mode")) { S.mode = qp.get("mode"); $$("#mode button").forEach(x => x.classList.toggle("on", x.dataset.mode === S.mode)); }
  if (qp.get("tab")) $(`#itabs [data-i="${qp.get("tab")}"]`)?.click();
  if (!text) return;
  msg("msg user", esc(text)); await run({text}, text);
  for (const step of (qp.get("then") || "").split("|").filter(Boolean)) {
    const v = step === "approve" ? {approved: true} : step === "decline" ? {approved: false} : step;
    msg("msg user", esc(step === "approve" ? "Approved." : step === "decline" ? "Declined." : step)); $$(".card").forEach(c => c.classList.add("done")); $$(".card button,.card input").forEach(b => b.disabled = true); await run({resume: v}, step);
  }
  const want = (qp.get("expand") || "").split(",").filter(Boolean);
  $$(".ev").forEach(el => { if (want.includes(el.dataset.a) && !el.classList.contains("node")) $(".h", el).click(); });
}
// theme: system (default), light or dark; remembered in this browser
const darkQuery = matchMedia("(prefers-color-scheme: dark)");
function applyTheme() {
  const pick = localStorage.getItem("sb-theme") || "system";
  document.documentElement.dataset.theme = pick === "dark" || (pick === "system" && darkQuery.matches) ? "dark" : "light";
  $("#theme").value = pick;
}
$("#theme").onchange = e => { localStorage.setItem("sb-theme", e.target.value); applyTheme(); };
darkQuery.addEventListener("change", applyTheme);
applyTheme();
const themeFromURL = new URLSearchParams(location.search).get("theme");
if (themeFromURL) document.documentElement.dataset.theme = themeFromURL;
drawGraph(); resetStats(); drawStats(); drawFilters(); loadInfo().then(demoFromURL);
loadInfo().then(() => { if (S.info.model_down || !S.info.key_set || S.info.quota?.free_model_daily_requests?.remaining === 0) { S.mode = "code"; $$("#mode button").forEach(x => x.classList.toggle("on", x.dataset.mode === "code")); } });
