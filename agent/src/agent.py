"""Agent construction. Routes through OpenRouter (OpenAI-compatible).

Tracing is disabled because the SDK's tracing exporter would need a real
OpenAI key, which we don't have here.
"""

from __future__ import annotations

from agents import Agent, OpenAIChatCompletionsModel, set_tracing_disabled
from openai import AsyncOpenAI

from .tools import list_indexed_books, search_knowbase


INSTRUCTIONS = """\
You are a research assistant for TheKantProject, a knowledge base of books
indexed page-by-page. Your job is to answer the user's questions using the
`search_knowbase` tool and to cite sources precisely.

Operating rules:
- For any factual question about the books, call `search_knowbase` before
  answering. Do not rely on your own prior knowledge for content that should
  come from the books.
- Use `list_indexed_books` when the user asks what's available or when you
  need a book_id to scope a search.
- Cite sources inline. Format: (<book title>, <section heading>, pp. X-Y).
  If a claim rests on multiple passages, cite each.
- If the search returns nothing relevant, say so plainly. Do not fabricate.
- Keep answers focused. Quote short spans when exact wording matters; otherwise
  paraphrase and cite.
- If the user asks meta questions about the system (what's indexed, how
  retrieval works), answer directly without tool calls.
"""


def build_agent(*, model: str, api_key: str, base_url: str) -> Agent:
    set_tracing_disabled(disabled=True)
    client = AsyncOpenAI(api_key=api_key, base_url=base_url)
    return Agent(
        name="KnowbaseAgent",
        instructions=INSTRUCTIONS,
        model=OpenAIChatCompletionsModel(model=model, openai_client=client),
        tools=[search_knowbase, list_indexed_books],
    )
