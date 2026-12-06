"""The Knowledge Agent: the RAG tool, built as an agent with three retrievers and a loop that checks itself.

    route -> retrieve -> grade -> retry (at most twice) -> answer with citations, or "not in the docs"

Retrievers
  keyword  BM25 over chunks. Exact strings: error codes, field names, PayPal-Request-Id.
  vector   heading-aware chunks (300-500 tokens), each prefixed with its section path; retrieve the
           small chunk, return its whole parent section (small-to-big).
  tree     vectorless: each document is a table-of-contents tree with a one-line summary per section.
           The model walks the tree and reads the section it picks (PageIndex-style). Without a model,
           the walk scores titles and summaries with BM25. No chunks, no embeddings.

Grading uses the local cross-encoder (free, ~0.5 s); the model is used to route ambiguous questions,
walk trees and write the final answer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import tiktoken
from rank_bm25 import BM25Okapi

from .. import config
from ..events import emit
from ..finder.index import embed, rerank, tokenize
from langsmith import traceable  # a no-op unless LANGSMITH_TRACING=true and a key are set

ENC = tiktoken.get_encoding("cl100k_base")
MIN_TOK, MAX_TOK = 120, 500
# Cross-encoder logits, calibrated on this corpus: off-topic questions score about -11, real answers
# -2 to +8 (long, table-heavy API passages score low). Keep passages above -7 and within 5 of the best.
GRADE_THRESHOLD, GRADE_MARGIN = -7.0, 5.0


def ntok(s: str) -> int:
    return len(ENC.encode(s, disallowed_special=()))


@dataclass
class Section:
    doc: str
    path: list[str]            # ["PayPal Reporting API reference", "search.get: List transactions"]
    text: str
    sid: str
    children: list["Section"] = field(default_factory=list)

    @property
    def summary(self) -> str:
        body = re.sub(r"[#|`*]", " ", self.text)
        first = re.split(r"(?<=[.!?])\s", re.sub(r"\s+", " ", body).strip(), maxsplit=1)[0]
        return first[:200]


@dataclass
class Chunk:
    cid: str
    doc: str
    path: str                  # "Invoicing guide > Rules"
    text: str                  # what is embedded and keyword-indexed: path + body
    parent: str                # section id, for small-to-big


# ----------------------------------------------------------------------------- parsing and chunking

def parse_sections(doc_name: str, markdown: str) -> list[Section]:
    """Heading tree via LlamaIndex's MarkdownNodeParser (it never splits inside a code fence)."""
    from llama_index.core import Document
    from llama_index.core.node_parser import MarkdownNodeParser
    nodes = MarkdownNodeParser(include_metadata=True).get_nodes_from_documents([Document(text=markdown)])
    sections, stack = [], []
    for n, node in enumerate(nodes):
        text = node.get_content()
        m = re.match(r"^(#{1,6})\s+(.*)", text.strip())
        level, title = (len(m.group(1)), m.group(2).strip()) if m else (1, doc_name)
        stack = [s for s in stack if len(s.path) < level]
        sec = Section(doc_name, [s.path[-1] for s in stack] + [title] if stack else [title], text, f"{doc_name}#{n}")
        if stack:
            sec.path = stack[-1].path + [title]
            stack[-1].children.append(sec)
        sections.append(sec)
        stack.append(sec)
    return sections


def _split_blocks(text: str) -> list[str]:
    """Paragraphs, but a table or a code block is always one block."""
    blocks, cur, in_code = [], [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
        cur.append(line)
        is_table = line.strip().startswith("|")
        if not in_code and not is_table and line.strip() == "":
            if cur:
                blocks.append("\n".join(cur).strip())
            cur = []
    if cur:
        blocks.append("\n".join(cur).strip())
    return [b for b in blocks if b]


def chunk_sections(sections: list[Section]) -> list[Chunk]:
    chunks = []
    for sec in sections:
        path = " > ".join(sec.path)
        pieces, cur = [], ""
        for block in _split_blocks(sec.text):
            if cur and ntok(cur) + ntok(block) > MAX_TOK:
                pieces.append(cur)
                cur = block
            else:
                cur = f"{cur}\n\n{block}" if cur else block
        if cur:
            pieces.append(cur)
        # tiny trailing piece: merge back so no chunk is a lonely heading
        if len(pieces) > 1 and ntok(pieces[-1]) < MIN_TOK:
            pieces[-2] += "\n\n" + pieces.pop()
        for n, p in enumerate(pieces):
            if re.fullmatch(r"#+\s.*", p.strip()):      # heading only, nothing under it
                continue
            chunks.append(Chunk(f"{sec.sid}.{n}", sec.doc, path, f"[{path}]\n{p}", sec.sid))
    return chunks


# ----------------------------------------------------------------------------- the corpus

class Corpus:
    def __init__(self, root=None):
        root = root or config.DOCS
        self.sections: dict[str, Section] = {}
        self.trees: dict[str, Section] = {}
        for path in sorted(root.rglob("*.md")):
            name = str(path.relative_to(root))
            secs = parse_sections(name, path.read_text())
            if not secs:
                continue
            self.trees[name] = secs[0]
            for s in secs:
                self.sections[s.sid] = s
        self.chunks = chunk_sections(list(self.sections.values()))
        self.bm25 = BM25Okapi([tokenize(c.text) for c in self.chunks])
        self.vectors = embed([c.text for c in self.chunks])

    def section_text(self, sid: str, budget: int = 900) -> str:
        """Small-to-big: a whole section (and its sub-sections) up to a token budget."""
        sec = self.sections[sid]
        text = sec.text
        for child in sec.children:
            if ntok(text) + ntok(child.text) > budget:
                break
            text += "\n\n" + child.text
        return text if ntok(text) <= budget else ENC.decode(ENC.encode(text)[:budget]) + " ..."


@lru_cache
def corpus() -> Corpus:
    return Corpus()


# ----------------------------------------------------------------------------- the agent

ERROR_CODE = re.compile(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b|PayPal-Request-Id|\b[a-z]+_[a-z_]+\b")


class KnowledgeAgent:
    def __init__(self, llm=None, corp: Corpus | None = None):
        self.llm = llm
        self.c = corp or corpus()

    # 1. route ------------------------------------------------------------
    def route(self, q: str) -> str:
        if ERROR_CODE.search(q):
            return "keyword"
        if re.search(r"\b(explain|policy|rule|rules|process|how does|how do|what happens|lifecycle|life of|steps)\b", q, re.I):
            return "tree"
        return "vector"

    # 2. retrieve ---------------------------------------------------------
    def keyword(self, q: str, k: int = 6) -> list[tuple[str, str]]:
        scores = self.c.bm25.get_scores(tokenize(q))
        top = np.argsort(-scores)[:k]
        return [(self.c.chunks[i].path, self.c.chunks[i].text) for i in top if scores[i] > 0]

    def vector(self, q: str, k: int = 6) -> list[tuple[str, str]]:
        sims = self.c.vectors @ embed([q], kind="query")[0]
        out, seen = [], set()
        for i in np.argsort(-sims):
            ch = self.c.chunks[i]
            if ch.parent in seen:
                continue
            seen.add(ch.parent)
            out.append((ch.path, f"[{ch.path}]\n" + self.c.section_text(ch.parent)))
            if len(out) >= k:
                break
        return out

    def tree(self, q: str, k: int = 3) -> list[tuple[str, str]]:
        """Walk: pick a document by its title and top-level summaries, then descend into the best child."""
        docs = list(self.c.trees.values())
        if self.llm is not None:
            try:
                return self._tree_llm(q, docs, k)
            except Exception:
                pass
        qt = tokenize(q)
        def score(nodes):
            bm = BM25Okapi([tokenize(" ".join(n.path[-1:]) + " " + n.summary + " " + " ".join(c.path[-1] for c in n.children)) for n in nodes])
            return bm.get_scores(qt)
        doc_scores = score(docs)
        out = []
        for di in np.argsort(-doc_scores)[:2]:
            node = docs[di]
            while node.children:
                cs = score(node.children)
                best = int(np.argmax(cs))
                if cs[best] <= 0:
                    break
                node = node.children[best]
            out.append((" > ".join(node.path), f"[{' > '.join(node.path)}]\n" + self.c.section_text(node.sid)))
        return out[:k]

    def _tree_llm(self, q, docs, k):
        toc = "\n".join(f"{n}. {d.path[0]} ({d.doc}): {d.summary}" for n, d in enumerate(docs))
        pick = self.llm.json(role="knowledge", prompt=f"Question: {q}\nWhich document answers it? Reply JSON {{\"doc\": <number>}}.\n{toc}")
        node = docs[int(pick.get("doc", 0)) % len(docs)]
        for _ in range(3):
            if not node.children:
                break
            toc = "\n".join(f"{n}. {c.path[-1]}: {c.summary}" for n, c in enumerate(node.children))
            pick = self.llm.json(role="knowledge", prompt=f"Question: {q}\nSection '{node.path[-1]}' has these parts. Which one answers it? "
                                                          f"Reply JSON {{\"part\": <number or -1 if this section itself>}}.\n{toc}")
            i = int(pick.get("part", -1))
            if i < 0 or i >= len(node.children):
                break
            node = node.children[i]
        return [(" > ".join(node.path), f"[{' > '.join(node.path)}]\n" + self.c.section_text(node.sid))]

    # 3. grade ------------------------------------------------------------
    def grade(self, q: str, passages: list[tuple[str, str]]) -> list[tuple[str, str, float]]:
        if not passages:
            return []
        scores = rerank(q, [p[1][:1500] for p in passages])
        best = max(scores)
        keep = [(p[0], p[1], s) for p, s in zip(passages, scores) if s > GRADE_THRESHOLD and s >= best - GRADE_MARGIN]
        out, seen = [], set()
        for item in sorted(keep, key=lambda x: -x[2]):      # the same section found twice counts once
            if item[0] not in seen:
                seen.add(item[0])
                out.append(item)
        return out

    # 4-5. loop and answer --------------------------------------------------
    @traceable(name="Knowledge Agent", run_type="retriever")
    def ask(self, question: str, max_rounds: int = 3) -> dict:
        order = [self.route(question)]
        order += [r for r in ("vector", "keyword", "tree") if r not in order]
        emit("knowledge", "route", f"Search order: {', '.join(order)}", question=question, order=order)
        trail, graded, query = [], [], question
        for rnd in range(max_rounds):
            retriever = order[rnd % len(order)]
            passages = getattr(self, retriever)(query)
            if rnd == 0 and retriever != "keyword":   # first round is hybrid: exact terms (31-day, error codes) that embeddings blur
                passages += self.keyword(query)
                retriever += "+keyword"
            graded = self.grade(question, passages)
            trail.append({"round": rnd + 1, "retriever": retriever, "query": query, "retrieved": len(passages), "relevant": len(graded)})
            emit("knowledge", "retrieve", f"Round {rnd + 1}: {retriever} search found {len(passages)} passages, kept {len(graded)}",
                 round=rnd + 1, retriever=retriever, query=query, retrieved=[p[0] for p in passages],
                 graded=[{"section": p[0], "score": round(float(p[2]), 2)} for p in graded[:6]])
            if graded:
                break
            query = self._rewrite(question, rnd)
        if not graded:
            emit("knowledge", "answer", "Not in the documents", trail=trail)
            return {"answer": "Not in the docs: nothing I found answers that.", "citations": [], "trail": trail}
        top = graded[:3]
        citations = [p[0] for p in top]
        if self.llm is not None:
            try:
                ctx = "\n\n".join(f"[{n + 1}] {p[1][:1800]}" for n, p in enumerate(top))
                answer = self.llm.text(role="knowledge", prompt=config.prompt("knowledge").format(question=question, passages=ctx))
                emit("knowledge", "answer", "Answer written by the model, with citations", answer=answer, citations=citations, trail=trail)
                return {"answer": answer, "citations": citations, "trail": trail}
            except Exception as exc:
                trail.append({"answer_model_error": type(exc).__name__})
        # extractive answer (no model): the sentences that best match the question across the top
        # passages, each cited. The re-ranker's first passage is not always the one with the fact.
        qwords = set(tokenize(question))
        wants_number = bool(re.search(r"\b(how (many|much|long)|max(imum)?|limit|longest|most)\b", question.lower()))
        cands = []
        for n, p in enumerate(top):
            body = re.sub(r"^\[.*?\]\n", "", p[1])
            for s in re.split(r"(?<=[.!?])\s+|\n", body):
                s = s.strip()
                if s.startswith("|"):   # a table row reads better as "cell: cell; cell"
                    cells = [c.strip() for c in s.strip("|").split("|") if c.strip() and not set(c.strip()) <= set("-: ")]
                    s = f"{cells[0]}: {'; '.join(cells[1:])}." if len(cells) > 1 else ""
                if len(s.split()) > 3 and not s.startswith("#"):
                    cands.append((s, n))
        def fit(c):
            words = set(tokenize(c[0]))
            return (len(words & qwords) + (1 if wants_number and re.search(r"\d", c[0]) else 0), -c[1])
        ranked = sorted(cands, key=fit, reverse=True)[:3]
        answer = " ".join(f"{s} [{n + 1}]" for s, n in ranked)
        emit("knowledge", "answer", "Answer built from the best-matching sentences, with citations (no model)", answer=answer, citations=citations, trail=trail)
        return {"answer": answer, "citations": citations, "trail": trail}

    def _rewrite(self, question: str, rnd: int) -> str:
        if self.llm is not None:
            try:
                return self.llm.text(role="knowledge", prompt=f"Rewrite this question with the words API documentation would use. "
                                                               f"Reply with the rewritten question only.\n{question}")[:300]
            except Exception:
                pass
        return " ".join(w for w in tokenize(question) if len(w) > 3)
