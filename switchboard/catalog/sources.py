"""Stage 1 of the compiler: read any tool source into one common shape, `RawOp`.

Three source formats are supported, because a real catalog mixes them:
  * OpenAPI 3 / Swagger 2 specs (PayPal publishes these; so do Stripe, Square, Plaid, Xero...)
  * Postman v2.1 collections (the format the task points at)
  * MCP tool lists (`tools/list` output of any MCP server): the "southbound" MCP edge
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

try:  # libyaml is ~10x faster on multi-MB specs
    from yaml import CSafeLoader as _Loader
except ImportError:  # pragma: no cover
    from yaml import SafeLoader as _Loader

METHODS = ("get", "post", "put", "patch", "delete")


@dataclass
class RawOp:
    service: str                 # "paypal", "stripe", ...
    family: str                  # "invoicing", "disputes", ...
    op_id: str                   # the source's own operation id, e.g. "invoices.send"
    method: str                  # GET/POST/... ("CALL" for MCP tools)
    path: str
    summary: str
    description: str
    params: list[dict] = field(default_factory=list)   # {name, in, required, type, description, enum}
    body: dict | None = None     # resolved JSON schema of the request body
    response: dict | None = None # resolved JSON schema of the success response
    tags: list[str] = field(default_factory=list)
    source: str = ""             # file the op came from
    executable: bool = False     # True only for services wired to a gateway (PayPal)


# --------------------------------------------------------------------------- helpers

def load_document(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix in (".yml", ".yaml"):
        return yaml.load(text, Loader=_Loader)
    return json.loads(text)


def _pointer(doc: dict, ref: str) -> Any:
    node: Any = doc
    for part in ref.lstrip("#/").split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        node = node[part]
    return node


def resolve(node: Any, doc: dict, depth: int = 0, seen: tuple = (), max_depth: int = 10, _budget: list | None = None) -> Any:
    """Inline local $refs, the way a naive 'put the tool in the prompt' approach would have to.

    `depth` counts $ref hops, not nesting. Cycles get a marker instead of recursing, and a node
    budget stops pathological specs (diamond-shaped refs) from exploding.
    """
    budget = _budget if _budget is not None else [40_000]
    budget[0] -= 1
    if depth > max_depth or budget[0] < 0:
        return {"type": "object", "description": "(nested schema trimmed)"}
    if isinstance(node, dict):
        if "$ref" in node and isinstance(node["$ref"], str) and node["$ref"].startswith("#/"):
            ref = node["$ref"]
            if ref in seen:
                return {"type": "object", "description": f"(recursive: {ref.rsplit('/', 1)[-1]})"}
            try:
                target = _pointer(doc, ref)
            except (KeyError, TypeError):
                return {"type": "object", "description": f"(unresolved {ref})"}
            return resolve(target, doc, depth + 1, seen + (ref,), max_depth, budget)
        return {k: resolve(v, doc, depth, seen, max_depth, budget) for k, v in node.items()
                if k not in ("example", "examples", "x-examples", "externalDocs")}
    if isinstance(node, list):
        return [resolve(v, doc, depth, seen, max_depth, budget) for v in node]
    return node


def _clean(text: str | None, limit: int = 600) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(text))              # html in descriptions
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)    # markdown links -> text
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _schema_type(schema: dict | None) -> str:
    if not isinstance(schema, dict):
        return "string"
    if "type" in schema:
        t = schema["type"]
        return t if isinstance(t, str) else "/".join(map(str, t))
    for key in ("oneOf", "anyOf", "allOf"):
        if key in schema:
            return key
    return "object"


# --------------------------------------------------------------------------- OpenAPI / Swagger

def from_openapi(path: Path, service: str, family: str | None = None, executable: bool = False) -> list[RawOp]:
    doc = load_document(path)
    swagger2 = str(doc.get("swagger", "")).startswith("2")
    fam_default = family or re.sub(r"_v\d+$", "", path.stem)
    ops: list[RawOp] = []
    for p, item in (doc.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        shared = item.get("parameters", [])
        for method in METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            params, body = [], None
            for prm in list(shared) + list(op.get("parameters", [])):
                prm = resolve(prm, doc, max_depth=3)
                if not isinstance(prm, dict) or "name" not in prm:
                    continue
                if prm.get("in") == "header" and prm["name"].lower() in ("authorization", "content-type"):
                    continue
                if swagger2 and prm.get("in") == "body":
                    body = resolve(prm.get("schema", {}), doc)
                    continue
                schema = prm.get("schema", prm)
                params.append({
                    "name": prm["name"], "in": prm.get("in", "query"),
                    "required": bool(prm.get("required")) or prm.get("in") == "path",
                    "type": _schema_type(schema), "description": _clean(prm.get("description"), 240),
                    **({"enum": schema["enum"][:12]} if isinstance(schema, dict) and schema.get("enum") else {}),
                })
            if not swagger2 and isinstance(op.get("requestBody"), dict):
                rb = resolve(op["requestBody"], doc, max_depth=2)
                content = (rb.get("content") or {}) if isinstance(rb, dict) else {}
                media = content.get("application/json") or content.get("application/x-www-form-urlencoded") \
                    or next(iter(content.values()), None)
                if isinstance(media, dict):
                    body = resolve(media.get("schema", {}), doc)
            response = None
            for code in ("200", "201", "202", 200, 201):
                r = (op.get("responses") or {}).get(code)
                if r:
                    r = resolve(r, doc, max_depth=2)
                    if swagger2:
                        response = resolve(r.get("schema"), doc, max_depth=4 if executable else 1) if isinstance(r, dict) else None
                    else:
                        media = ((r.get("content") or {}).get("application/json")) if isinstance(r, dict) else None
                        response = resolve(media.get("schema"), doc, max_depth=4 if executable else 1) if isinstance(media, dict) else None
                    break
            op_id = op.get("operationId") or f"{method}_{re.sub(r'[^a-zA-Z0-9]+', '_', p).strip('_')}"
            ops.append(RawOp(
                service=service, family=fam_default, op_id=op_id, method=method.upper(), path=p,
                summary=_clean(op.get("summary"), 160), description=_clean(op.get("description")),
                params=params, body=body if isinstance(body, dict) else None,
                response=response if isinstance(response, dict) else None,
                tags=[str(t) for t in op.get("tags", [])][:4], source=str(path.name), executable=executable,
            ))
    return ops


# --------------------------------------------------------------------------- Postman v2.1

def _walk_postman(items: list, trail: list[str]):
    for it in items:
        if "item" in it:
            yield from _walk_postman(it["item"], trail + [it.get("name", "")])
        elif "request" in it:
            yield trail, it


def from_postman(path: Path, service: str) -> list[RawOp]:
    """Postman collections carry no schemas, so params are inferred from the URL and example body."""
    doc = load_document(path)
    ops = []
    for trail, it in _walk_postman(doc.get("item", []), []):
        req = it["request"] if isinstance(it["request"], dict) else {"url": it["request"], "method": "GET"}
        url = req.get("url", {})
        if isinstance(url, str):
            url = {"raw": url, "path": url.split("?")[0].split("/")[3:], "query": []}
        segs = [s for s in url.get("path", []) if s]
        p = "/" + "/".join(re.sub(r"^:(\w+)$", r"{\1}", s) for s in segs)
        p = re.sub(r"\{\{(\w+)\}\}", r"{\1}", p)
        params = [{"name": m, "in": "path", "required": True, "type": "string", "description": ""}
                  for m in re.findall(r"\{(\w+)\}", p)]
        params += [{"name": q.get("key"), "in": "query", "required": False, "type": "string",
                    "description": _clean(q.get("description"), 200)} for q in url.get("query", []) if q.get("key")]
        body = None
        raw = (req.get("body") or {}).get("raw")
        if raw:
            try:
                sample = json.loads(re.sub(r"\{\{\w+\}\}", '"x"', raw))
                body = {"type": "object", "properties": {k: {"type": _schema_type({"type": type(v).__name__})}
                                                         for k, v in sample.items()}} if isinstance(sample, dict) else None
            except json.JSONDecodeError:
                pass
        desc = req.get("description")
        desc = desc.get("content") if isinstance(desc, dict) else desc
        family = re.sub(r"[^a-z0-9]+", "_", (trail[0] if trail else "general").lower()).strip("_")
        ops.append(RawOp(service=service, family=family,
                         op_id=re.sub(r"[^a-zA-Z0-9]+", "_", it.get("name", p)).strip("_").lower(),
                         method=req.get("method", "GET").upper(), path=p, summary=_clean(it.get("name"), 160),
                         description=_clean(desc), params=params, body=body, source=path.name))
    return ops


# --------------------------------------------------------------------------- MCP tools/list

def from_mcp_tools(path: Path, service: str) -> list[RawOp]:
    """A third-party MCP server's tool list becomes catalog entries, never prompt text."""
    doc = load_document(path)
    tools = doc.get("tools", doc if isinstance(doc, list) else [])
    ops = []
    for t in tools:
        schema = t.get("inputSchema") or t.get("input_schema") or {}
        req = set(schema.get("required", []))
        params = [{"name": k, "in": "body", "required": k in req, "type": _schema_type(v),
                   "description": _clean(v.get("description"), 200)} for k, v in (schema.get("properties") or {}).items()]
        ops.append(RawOp(service=service, family=service, op_id=t["name"], method="CALL", path=f"mcp://{service}/{t['name']}",
                         summary=_clean(t.get("description"), 160), description=_clean(t.get("description")),
                         params=params, body=schema or None, source=path.name))
    return ops
