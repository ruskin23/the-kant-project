"""Shared data shapes for the agent module."""

from __future__ import annotations

from pydantic import BaseModel


class LiveExperiment(BaseModel):
    name: str
    embedder_type: str
    embedder_model: str
    query_prefix: str
    normalize: bool
    table: str


class Hit(BaseModel):
    chunk_id: int
    score: float
    text: str
    book_id: int
    book_title: str
    heading: str
    level: int | None
    page_start: int | None
    page_end: int | None
