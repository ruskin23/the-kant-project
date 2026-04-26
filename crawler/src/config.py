"""Configuration settings for the book crawler."""

import logging
import sys
from pathlib import Path

from pydantic_settings import BaseSettings


_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Database
    database_url: str = "postgresql://localhost/knowbase"

    # Library — directory of source PDFs the crawler ingests
    data_dir: Path = _PROJECT_ROOT / "crawler-data"

    # PDF Processing
    max_toc_depth: int = 3

    # Header/Footer Detection
    header_zone_ratio: float = 0.08  # Top 8% of page
    footer_zone_ratio: float = 0.10  # Bottom 10% of page
    min_repetition_ratio: float = 0.5  # Pattern must appear on 50%+ of pages
    header_footer_sample_pages: int = 20

    # Semantic Matching
    embedding_model: str = "all-MiniLM-L6-v2"
    min_heading_confidence: float = 0.6
    adjacent_page_search: bool = True  # Try page+/-1 if heading not found

    # Logging
    log_level: str = "INFO"

    model_config = {"env_prefix": "CRAWLER_", "env_file": ".env"}
