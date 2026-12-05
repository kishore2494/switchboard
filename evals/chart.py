"""Draw the proof chart from evals/results/retrieval.json: docs/proof-light.svg and docs/proof-dark.svg.

Left: share of requests whose right tool is in the top 5, as the catalog grows (log x).
Right: tool-related tokens one request puts in front of models, log y.
Palette: validated categorical order (blue, orange, aqua, yellow); every line is direct-labelled
and the same numbers are in the README table, so identity is never colour alone.
"""
from __future__ import annotations

import json
import math

from switchboard import config

THEMES = {
    "light": {"bg": "#ffffff", "ink": "#191919", "ink2": "#666666", "grid": "#e6e6e6",
              "s": {"ctx": "#257de0", "cold": "#f47230", "vec": "#00b894", "all": "#f2a600"}},
    "dark": {"bg": "#191919", "ink": "#efefef", "ink2": "#9c9c9c", "grid": "#383838",
             "s": {"ctx": "#338ced", "cold": "#e76624", "vec": "#00a888", "all": "#d28e05"}},
}
W, H = 980, 400
FONT = "-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


def build(theme: str, r: dict) -> str:
    t = THEMES[theme]
    sizes = [int(s) for s in r["sizes"]]
    S = r["setups"]
    top5 = {k: [S[str(s)][key]["hit@5"] * 100 for s in sizes] for k, key in
            (("ctx", "switchboard_search_ctx"), ("cold", "switchboard_search"), ("vec", "vector"))}
    tok = {"all": [r["tokens"][str(s)]["A_all_tools_in_prompt"] for s in sizes],
           "ctx": [sum(r["tokens"][str(s)][k] for k in ("D_orchestrator_tools", "D_finder_context", "D_executor_schemas")) for s in sizes]}

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}" role="img" '
           f'aria-label="Right tool in top 5 versus catalog size, and tokens per request versus catalog size">',
           f'<rect width="{W}" height="{H}" fill="{t["bg"]}"/>']

    def panel(x0, title, sub):
        out.append(f'<text x="{x0}" y="30" font-size="15" font-weight="600" fill="{t["ink"]}">{title}</text>')
        out.append(f'<text x="{x0}" y="49" font-size="12" fill="{t["ink2"]}">{sub}</text>')

    lx = lambda s, x0, w: x0 + (math.log10(s) - math.log10(100)) / (math.log10(2200) - math.log10(100)) * w

    def xaxis(x0, w, y):
        for s in sizes:
            x = lx(s, x0, w)
            out.append(f'<text x="{x:.1f}" y="{y + 18}" font-size="11" fill="{t["ink2"]}" text-anchor="middle">{s:,}</text>')
        out.append(f'<text x="{x0 + w / 2:.1f}" y="{y + 36}" font-size="11" fill="{t["ink2"]}" text-anchor="middle">tools in the catalog (log scale)</text>')

    def line(points, color, label, value_fmt, label_dy=0):
        d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y, _) in enumerate(points))
        out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
        for x, y, v in points:
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{color}" stroke="{t["bg"]}" stroke-width="2"><title>{label}: {value_fmt(v)}</title></circle>')
        x, y, v = points[-1]
        out.append(f'<text x="{x + 10:.1f}" y="{y + 4 + label_dy:.1f}" font-size="12" fill="{t["ink"]}">{label} <tspan fill="{t["ink2"]}">{value_fmt(v)}</tspan></text>')

    # ---------------- left panel: right tool in top 5
    x0, w, y0, h = 56, 270, 74, 260
    panel(20, "Right tool in the top 5", "share of 72 merchant requests, PayPal tools + real decoy APIs")
    for pct in (0, 25, 50, 75, 100):
        y = y0 + h - pct / 100 * h
        out.append(f'<line x1="{x0}" x2="{x0 + w}" y1="{y:.1f}" y2="{y:.1f}" stroke="{t["grid"]}" stroke-width="1"/>')
        out.append(f'<text x="{x0 - 8}" y="{y + 4:.1f}" font-size="11" fill="{t["ink2"]}" text-anchor="end">{pct}%</text>')
    xaxis(x0, w, y0 + h)
    pts = lambda vals: [(lx(s, x0, w), y0 + h - v / 100 * h, v) for s, v in zip(sizes, vals)]
    ends = {k: v[-1] for k, v in top5.items()}
    order = sorted(ends, key=lambda k: -ends[k])
    nudges = {order[0]: -6, order[1]: 0, order[2]: 6}
    line(pts(top5["ctx"]), t["s"]["ctx"], "Switchboard", lambda v: f"{v:.0f}%", nudges["ctx"])
    line(pts(top5["cold"]), t["s"]["cold"], "Switchboard, no account context", lambda v: f"{v:.0f}%", nudges["cold"])
    line(pts(top5["vec"]), t["s"]["vec"], "Vector search only", lambda v: f"{v:.0f}%", nudges["vec"])

    # ---------------- right panel: tokens per request
    x0, w = 560, 250
    panel(520, "Tool tokens in front of the model, per request", "all schemas in the prompt vs Switchboard (cl100k tokens, log scale)")
    lo, hi = 3, 6
    ly = lambda v: y0 + h - (math.log10(v) - lo) / (hi - lo) * h
    for e, lab in ((3, "1k"), (4, "10k"), (5, "100k"), (6, "1M")):
        y = ly(10 ** e)
        out.append(f'<line x1="{x0}" x2="{x0 + w}" y1="{y:.1f}" y2="{y:.1f}" stroke="{t["grid"]}" stroke-width="1"/>')
        out.append(f'<text x="{x0 - 8}" y="{y + 4:.1f}" font-size="11" fill="{t["ink2"]}" text-anchor="end">{lab}</text>')
    xaxis(x0, w, y0 + h)
    fmt = lambda v: f"{v / 1000:.0f}k" if v < 999_500 else f"{v / 1e6:.2f}M"
    line([(lx(s, x0, w), ly(v), v) for s, v in zip(sizes, tok["all"])], t["s"]["all"], "Every tool in the prompt", fmt)
    line([(lx(s, x0, w), ly(v), v) for s, v in zip(sizes, tok["ctx"])], t["s"]["ctx"], "Switchboard", fmt)
    out.append(f'<text x="20" y="{H - 10}" font-size="11" fill="{t["ink2"]}">Search-only measurement, no model calls. Data: evals/results/retrieval.json. '
               f'Switchboard = six ability definitions + ~36 compact cards + 2 trimmed schemas.</text>')
    out.append("</svg>")
    return "\n".join(out)


def main() -> None:
    r = json.loads((config.ROOT / "evals" / "results" / "retrieval.json").read_text())
    for theme in THEMES:
        (config.ROOT / "docs" / f"proof-{theme}.svg").write_text(build(theme, r))
    print("wrote docs/proof-light.svg and docs/proof-dark.svg")


if __name__ == "__main__":
    main()
