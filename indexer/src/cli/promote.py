"""Promote an experiment to the live slot.

The only code path that writes to `source_files.embedding_*`. Sets
embedding_status='processed' for books that have a processed embedding_run
under the given experiment, and 'pending' for those that don't.
"""

import argparse
import asyncio
import sys

from src.config import Settings, load_experiment, setup_logging
from src.database import DatabaseManager


async def promote(args: argparse.Namespace, settings: Settings) -> None:
    # Load the config only to validate the experiment exists; we don't build
    # the adapters here because promotion is purely a DB operation.
    try:
        exp = load_experiment(args.experiment, settings.experiments_dir)
    except FileNotFoundError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    if not args.yes:
        print(
            f"This will set experiment={exp.name!r} as live in source_files.\n"
            "Every source_files row will be updated to point at this experiment.\n"
            "Re-run with --yes to proceed."
        )
        sys.exit(2)

    db = DatabaseManager(settings.database_url)
    result = await db.promote_experiment(exp.name)
    print(
        f"Promoted experiment={result['experiment']!r}. "
        f"source_files rows marked 'processed': {result['promoted']}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="indexer promote",
        description="Promote an experiment to the live source_files slot.",
    )
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--yes", action="store_true",
                        help="Confirm the promotion.")
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()
    setup_logging(args.log_level)
    asyncio.run(promote(args, Settings()))


if __name__ == "__main__":
    main()
