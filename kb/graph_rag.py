"""Part 6 — GraphRAG: answer by walking the knowledge graph, not by ranking chunks.

    seeds     entities/symbols named in the question  +  pages BM25 likes best
    expand    breadth-first walk up to `hops`, skipping structural edges and hub nodes
    textualize  typed facts  "head -[REL]-> tail  (source; evidence)"  + best chunk per reached page

Global/community summaries (Edge et al., 2024) are a stretch goal; this is the *local* variant.

    python -m kb.graph_rag "Can I use the 3D view together with map mode?"
    python -m kb.graph_rag --related "map mode"
"""
from __future__ import annotations

import argparse
import re
from collections import deque
from functools import lru_cache

from . import llm
from .flat_rag import generate
from .graph_build import canon, load
from .retriever import get_retriever, tokenize

SKIP_RELATIONS = {"IN_SECTION", "NEXT", "MEMBER_OF"}   # structural: they connect everything to everything
HUB_DEGREE = 40                                        # do not expand *through* nodes busier than this
MAX_FACTS = 40
MAX_PAGES = 6


@lru_cache(maxsize=1)
def graph():
    return load()


def _label(g, n: str) -> str:
    return g.nodes[n].get("label", n)


# --------------------------------------------------------------------------- seeds
def seeds(question: str, g=None, k_pages: int = 3) -> list[str]:
    """Return seed node ids for the question, most specific first, no duplicates:
      1. every Symbol / Entity node whose canonical label occurs in the question
         (match whole words; for single-word labels require length >= 4 to avoid noise),
      2. the pages of the top-`k_pages` BM25 chunks for the question ("page:<slug>").
    """
    g = g or graph()
    q_low = canon(question)
    matched: list[tuple[int, str]] = []

    for n, d in g.nodes(data=True):
        if d.get("type") in ("Page", "Section", "Object"):
            continue
        key = canon(d.get("label", ""))
        if not key:
            continue
        if " " not in key and "." not in key and len(key) < 4:
            continue
        if re.search(rf"(?<![a-z0-9_]){re.escape(key)}(?![a-z0-9_])", q_low):
            matched.append((len(key), n))

    # Ưu tiên thực thể dài / cụ thể nhất trước
    matched.sort(key=lambda x: -x[0])
    out: list[str] = [n for _, n in matched]

    # Thêm các trang từ top-k_pages BM25
    for c in get_retriever().search(question, k_pages):
        p_node = f"page:{c['slug']}"
        if p_node in g and p_node not in out:
            out.append(p_node)

    return list(dict.fromkeys(out)) 


# --------------------------------------------------------------------------- expand
def expand(g, start: list[str], hops: int = 2) -> tuple[set[str], list[tuple]]:
    """Breadth-first walk from the seeds over in+out edges up to `hops` steps."""
    seed_set = {s for s in start if s in g}
    visited: set[str] = set(seed_set)
    seen_edges: set[tuple] = set()
    edges: list[tuple] = []
    q: deque[tuple[str, int]] = deque((s, 0) for s in start if s in g)

    while q:
        curr, depth = q.popleft()
        if depth >= hops:
            continue
        if curr not in seed_set and g.degree(curr) > HUB_DEGREE:
            continue

        incident = list(g.out_edges(curr, keys=True, data=True)) + list(g.in_edges(curr, keys=True, data=True))
        for u, v, k, d in incident:
            if d.get("relation") in SKIP_RELATIONS:
                continue
            ekey = (u, v, k)
            if ekey not in seen_edges:
                seen_edges.add(ekey)
                edges.append((u, v, d))
            nxt = v if u == curr else u
            if nxt not in visited:
                visited.add(nxt)
                if depth + 1 < hops and (nxt in seed_set or g.degree(nxt) <= HUB_DEGREE):
                    q.append((nxt, depth + 1))

    return visited, edges


# --------------------------------------------------------------------------- textualize
def _edge_score(d: dict, question_tokens: set[str], g, u, v) -> float:
    """Prefer semantic (llm) edges and edges whose endpoints share words with the question."""
    words = set(tokenize(_label(g, u) + " " + _label(g, v)))
    return {"llm": 3.0, "derived": 1.0}.get(d.get("layer"), 0.5) + len(words & question_tokens)


def textualize(g, question: str, nodes: set[str], edges: list[tuple]) -> tuple[str, list[str]]:
    """Turn the subgraph into LLM context. Returns (context text, page slugs used).

    * Facts: keep llm-layer and RELATED/LINKS_TO/MENTIONS edges, rank them with _edge_score,
      keep the top MAX_FACTS, one line each:
          Chart.layout -[REQUIRES]-> chart.load   [graph-nexus-api-chart-layout] "evidence..."
      (llm edges carry an evidence quote; other edges just the source slug).
    * Passages: for the reached pages (page:<slug> nodes), rank them by how many kept facts
      cite them, keep MAX_PAGES, and add the best BM25 chunk *from that page* for the question.
      Format passages as "[slug] text" so generate() can cite them.
    """
    q_tokens = set(tokenize(question))

    # 1. Lọc và xếp hạng facts
    kept = [
        (u, v, d) for u, v, d in edges
        if d.get("layer") == "llm" or d.get("relation") in ("RELATED", "LINKS_TO", "MENTIONS")
    ]
    kept.sort(key=lambda e: -_edge_score(e[2], q_tokens, g, e[0], e[1]))
    top_facts = kept[:MAX_FACTS]

    fact_lines: list[str] = []
    page_counts: dict[str, int] = {}
    for u, v, d in top_facts:
        src = d.get("source", "")
        ev = d.get("evidence", "")
        if d.get("layer") == "llm" and ev:
            fact_lines.append(f"{_label(g, u)} -[{d['relation']}]-> {_label(g, v)}   [{src}] \"{ev}\"")
        else:
            fact_lines.append(f"{_label(g, u)} -[{d['relation']}]-> {_label(g, v)}   [{src}]")
        if src:
            page_counts[src] = page_counts.get(src, 0) + 1

    # 2. Chọn tối đa MAX_PAGES từ các node page:<slug> đã đi qua, xếp theo số fact trích dẫn
    reached_slugs = [n[5:] for n in nodes if n.startswith("page:")]
    reached_slugs.sort(key=lambda s: (-page_counts.get(s, 0), s))
    top_pages = reached_slugs[:MAX_PAGES]

    # 3. Lấy chunk BM25 tốt nhất của từng trang trong top_pages
    ret = get_retriever()
    scores = ret.bm25.scores(tokenize(question))
    best_chunk_by_slug: dict[str, tuple[float, dict]] = {}
    for chunk, sc in zip(ret.chunks, scores):
        slug = chunk["slug"]
        if slug in top_pages:
            if slug not in best_chunk_by_slug or sc > best_chunk_by_slug[slug][0]:
                best_chunk_by_slug[slug] = (sc, chunk)

    passages = [
        f"[{slug}] {best_chunk_by_slug[slug][1]['text']}"
        for slug in top_pages if slug in best_chunk_by_slug
    ]

    sections = []
    if fact_lines:
        sections.append("Knowledge graph facts:\n" + "\n".join(fact_lines))
    if passages:
        sections.append("Supporting passages:\n" + "\n\n".join(passages))
    return "\n\n".join(sections), top_pages

# --------------------------------------------------------------------------- answer
def answer(question: str, hops: int = 2, hybrid: bool = False) -> dict:
    """GraphRAG answer. hybrid=True also appends the flat-RAG top-4 chunks (graph + text)."""
    g = graph()
    start = seeds(question, g)
    nodes, edges = expand(g, start, hops)
    context, pages = textualize(g, question, nodes, edges)
    if hybrid:
        extra = [c for c in get_retriever().search(question, 4) if c["slug"] not in pages]
        context += "\n\n" + "\n\n".join(f"[{c['slug']}] {c['text']}" for c in extra)
        pages += list(dict.fromkeys(c["slug"] for c in extra))
    return {"answer": generate(question, context), "pages": pages, "seeds": start[:10],
            "subgraph": {"nodes": len(nodes), "edges": len(edges)},
            "context_tokens": llm.approx_tokens(context)}


def related(entity: str, g=None) -> list[str]:
    """Every semantic (llm-layer) edge touching an entity, for exploration in class."""
    g = g or graph()
    key = canon(entity)
    nodes = [n for n, d in g.nodes(data=True) if canon(d.get("label", "")) == key]
    out = []
    for n in nodes:
        for u, v, d in list(g.out_edges(n, data=True)) + list(g.in_edges(n, data=True)):
            if d.get("layer") == "llm":
                out.append(f"{_label(g, u)} -[{d['relation']}]-> {_label(g, v)}  [{d['source']}]")
    return sorted(set(out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="*")
    ap.add_argument("--related")
    ap.add_argument("--hybrid", action="store_true")
    args = ap.parse_args()
    if args.related:
        print("\n".join(related(args.related)) or "(no semantic edges: did you build with the LLM layer?)")
    else:
        q = " ".join(args.question) or "Can I use the 3D view together with map mode?"
        out = answer(q, hybrid=args.hybrid)
        print(out["answer"], "\n\npages:", ", ".join(out["pages"]))
        print("seeds:", out["seeds"], "| subgraph:", out["subgraph"])
