"""Smoke tests that exercise pure helpers without spinning up the SDK or DB."""

from __future__ import annotations

from src.config import Settings
from src.models import Hit
from src.tools import _format_hits


def _hit(**overrides) -> Hit:
    base = dict(
        chunk_id=1,
        score=0.42,
        text="A set is a collection of distinct objects.",
        book_id=7,
        book_title="Foundations of Mathematics",
        heading="1.1 Sets",
        level=2,
        page_start=12,
        page_end=12,
    )
    base.update(overrides)
    return Hit(**base)


def test_format_hits_empty():
    assert _format_hits([]) == "(no results)"


def test_format_hits_single_page():
    rendered = _format_hits([_hit()])
    assert "[1] Foundations of Mathematics — 1.1 Sets (p. 12)" in rendered
    assert "score=0.420" in rendered
    assert "A set is a collection" in rendered


def test_format_hits_page_range():
    rendered = _format_hits([_hit(page_start=12, page_end=14)])
    assert "(pp. 12-14)" in rendered


def test_format_hits_unknown_page():
    rendered = _format_hits([_hit(page_start=None, page_end=None)])
    assert "(p. ?)" in rendered


def test_settings_defaults(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for var in ("AGENT_DATABASE_URL", "AGENT_MODEL", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(var, raising=False)

    settings = Settings()

    assert settings.database_url == "postgresql://localhost/knowbase"
    assert settings.model == "moonshotai/kimi-k2.6"
    assert settings.default_k == 8
    assert settings.max_k == 25
    assert settings.openrouter_base_url == "https://openrouter.ai/api/v1"
