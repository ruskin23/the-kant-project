"""Tool definitions exposed to the Agents SDK.

A single module-level `Retriever` is bound via `bind_retriever()` before the
agent runs. This keeps tool signatures simple (no context plumbing) and works
because each CLI invocation has exactly one agent + one live experiment.
"""

from __future__ import annotations

import json
from typing import Optional

from agents import function_tool

from .database import list_books
from .retriever import Retriever


_retriever: Retriever | None = None
_database_url: str | None = None
_max_k: int = 25


def bind(retriever: Retriever, database_url: str, max_k: int) -> None:
    global _retriever, _database_url, _max_k
    _retriever = retriever
    _database_url = database_url
    _max_k = max_k


def _require_retriever() -> Retriever:
    if _retriever is None:
        raise RuntimeError("retriever not bound; call bind() before running the agent")
    return _retriever


def _format_hits(hits: list) -> str:
    if not hits:
        return "(no results)"
    lines = []
    for i, h in enumerate(hits, 1):
        pages = (
            f"pp. {h.page_start}-{h.page_end}"
            if h.page_start and h.page_end and h.page_start != h.page_end
            else f"p. {h.page_start}"
            if h.page_start
            else "p. ?"
        )
        header = f"[{i}] {h.book_title} — {h.heading} ({pages}) | score={h.score:.3f}"
        lines.append(header)
        lines.append(h.text.strip())
        lines.append("")
    return "\n".join(lines).rstrip()


@function_tool
async def search_knowbase(
    query: str, k: int = 8, book_ids: Optional[list[int]] = None
) -> str:
    """Search TheKantProject knowledge base for passages relevant to `query`.

    Use this tool whenever the user asks a factual question that might be
    answered by the indexed books. Pass natural-language queries — paraphrasing
    the user's question or including key technical terms both help.

    Args:
        query: Natural-language search query.
        k: Number of passages to return (1-25, default 8).
        book_ids: Optional list of book ids to restrict the search to. Use the
            `list_indexed_books` tool first if you want to scope a search.

    Returns:
        A numbered list of passages with citations (book title, section heading,
        page range, similarity score) followed by the passage text. Cite these
        in your answer using the book title and page range.
    """
    retriever = _require_retriever()
    k = max(1, min(k, _max_k))
    hits = await retriever.retrieve(query, k=k, book_ids=book_ids)
    return _format_hits(hits)


@function_tool
async def list_indexed_books() -> str:
    """List the books currently available in the knowledge base.

    Returns each book's id, title, authors, and page count. Use the book ids
    with the `search_knowbase` tool's `book_ids` parameter to scope a search.
    """
    assert _database_url is not None
    books = await list_books(_database_url)
    if not books:
        return "(no books indexed)"
    return json.dumps(books, default=str, indent=2)
