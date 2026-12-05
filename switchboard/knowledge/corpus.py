"""Build the document corpus the Knowledge Agent searches.

Two kinds of documents:
  * data/docs/api/*.md      PayPal API reference, generated from PayPal's own OpenAPI text
                             (long, structured: what the tree retriever is for)
  * data/docs/handbook/*.md the merchant's operations handbook (short policy pages and FAQs)
"""
from __future__ import annotations

import re

from .. import config
from ..catalog.build import PAYPAL_FAMILIES
from ..catalog.sources import from_openapi


def _md(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def build_api_reference() -> int:
    out = config.DOCS / "api"
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for spec in sorted((config.SOURCES / "paypal").glob("*.json")):
        family = PAYPAL_FAMILIES.get(spec.stem, spec.stem)
        ops = from_openapi(spec, "paypal", family, executable=True)
        lines = [f"# PayPal {family.title()} API reference", "",
                 f"Generated from PayPal's public OpenAPI specification `{spec.name}`. {len(ops)} operations.", ""]
        for op in ops:
            lines += [f"## {op.op_id}: {op.summary or op.op_id}", "", f"`{op.method} {op.path}`", ""]
            if op.description:
                lines += [_md(op.description), ""]
            if op.params:
                lines += ["### Parameters", "", "| Name | In | Required | Description |", "|---|---|---|---|"]
                for p in op.params:
                    desc = _md(p.get("description", ""))[:220].replace("|", "/")
                    if p.get("enum"):
                        desc += f" One of: {', '.join(map(str, p['enum'][:8]))}."
                    lines.append(f"| `{p['name']}` | {p['in']} | {'yes' if p.get('required') else 'no'} | {desc} |")
                lines.append("")
            if op.body and isinstance(op.body, dict) and op.body.get("properties"):
                req = set(op.body.get("required") or [])
                lines += ["### Request body", ""]
                for k, v in list(op.body["properties"].items())[:14]:
                    d = _md(v.get("description", "") if isinstance(v, dict) else "")[:200]
                    lines.append(f"- `{k}`{' (required)' if k in req else ''}: {d}")
                lines.append("")
        (out / f"{family}.md").write_text("\n".join(lines))
        n += 1
    return n


if __name__ == "__main__":
    print(build_api_reference(), "API reference documents written")
