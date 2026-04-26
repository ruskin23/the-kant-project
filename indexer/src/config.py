"""Indexer settings + experiment config loading."""

import logging
import sys
import tomllib
from pathlib import Path

from pydantic_settings import BaseSettings

from .models import ExperimentConfig

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_INDEXER_DIR = Path(__file__).resolve().parent.parent


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


class Settings(BaseSettings):
    database_url: str = "postgresql://localhost/knowbase"
    experiments_dir: Path = _INDEXER_DIR / "experiments"
    active_experiment: str = "baseline"
    log_level: str = "INFO"

    model_config = {"env_prefix": "INDEXER_", "env_file": ".env"}


def load_experiment(name: str, experiments_dir: Path | None = None) -> ExperimentConfig:
    """Load an experiment config by name from <experiments_dir>/<name>.toml."""
    experiments_dir = experiments_dir or Settings().experiments_dir
    path = experiments_dir / f"{name}.toml"
    if not path.is_file():
        raise FileNotFoundError(f"experiment config not found: {path}")
    with path.open("rb") as f:
        raw = tomllib.load(f)
    if raw.get("name") != name:
        raise ValueError(
            f"experiment file name ({path.name}) does not match 'name' field ({raw.get('name')!r})"
        )
    return ExperimentConfig.model_validate(raw)
