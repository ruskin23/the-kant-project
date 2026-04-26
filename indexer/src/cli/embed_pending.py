"""Embed every book that doesn't yet have a processed run for an experiment."""

import argparse
import asyncio
import sys

from src.config import Settings, load_experiment, setup_logging
from src.database import DatabaseManager
from src.pipeline import EmbeddingPipeline
from src.registry import build_all


async def embed_pending(args: argparse.Namespace, settings: Settings) -> None:
    try:
        exp = load_experiment(args.experiment, settings.experiments_dir)
    except FileNotFoundError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    embedder, chunker, store, _ = build_all(exp, settings.database_url)
    db = DatabaseManager(settings.database_url)
    pipeline = EmbeddingPipeline(
        experiment=exp, embedder=embedder, chunker=chunker, store=store, db=db,
    )

    book_ids = args.books or None
    result = await pipeline.run(book_ids=book_ids)
    print(
        f"\nDone (experiment={exp.name}). "
        f"processed={result['processed']}  failed={result['failed']}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="indexer embed-pending",
        description="Embed books with no processed run for the given experiment.",
    )
    parser.add_argument(
        "--experiment", default=None,
        help="Experiment name (defaults to INDEXER_ACTIVE_EXPERIMENT)",
    )
    parser.add_argument(
        "--books", nargs="*", type=int, default=None,
        help="Restrict to these book_ids (default: all needed).",
    )
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()
    setup_logging(args.log_level)
    settings = Settings()
    if args.experiment is None:
        args.experiment = settings.active_experiment
    asyncio.run(embed_pending(args, settings))


if __name__ == "__main__":
    main()
