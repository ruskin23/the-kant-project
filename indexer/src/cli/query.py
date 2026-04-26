"""Run a retrieval query against an experiment's vector store."""

import argparse
import asyncio
import sys

from src.config import Settings, load_experiment, setup_logging
from src.registry import build_all


async def query(args: argparse.Namespace, settings: Settings) -> None:
    try:
        exp = load_experiment(args.experiment, settings.experiments_dir)
    except FileNotFoundError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    _, _, _, retriever = build_all(exp, settings.database_url)
    # We deliberately don't ensure_ready here — query runs against an existing
    # store. If the table is missing, the caller needs to run embed-pending first.
    results = await retriever.retrieve(args.text, k=args.k, book_ids=args.books or None)
    if not results:
        print("(no results)")
        return

    for i, r in enumerate(results, 1):
        print(f"[{i}] {r.score:.3f}  {r.book_title} — {r.heading}  (p.{r.page_start}-{r.page_end})")
        snippet = r.text.replace("\n", " ").strip()
        if len(snippet) > 200:
            snippet = snippet[:200] + "…"
        print(f"    {snippet}\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="indexer query",
        description="Run a retrieval query against an experiment.",
    )
    parser.add_argument("text", help="Query text")
    parser.add_argument("--experiment", default=None)
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--books", nargs="*", type=int, default=None,
                        help="Restrict retrieval to these book_ids.")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()
    setup_logging(args.log_level)
    settings = Settings()
    if args.experiment is None:
        args.experiment = settings.active_experiment
    asyncio.run(query(args, settings))


if __name__ == "__main__":
    main()
