"""Scan crawler-data/ and update the manifest."""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from src.config import Settings, setup_logging
from src.database import DatabaseManager
from src.library import build_source_file, iter_pdf_paths

logger = logging.getLogger(__name__)


async def scan(args: argparse.Namespace, settings: Settings) -> None:
    data_dir: Path = args.data_dir or settings.data_dir
    if not data_dir.is_dir():
        print(f"Error: data directory not found: {data_dir}", file=sys.stderr)
        sys.exit(1)

    db = DatabaseManager(settings.database_url)
    seen_hashes: set[str] = set()
    counts = {"inserted": 0, "updated": 0, "unchanged": 0, "duplicate": 0}

    for pdf_path in iter_pdf_paths(data_dir):
        sf = build_source_file(pdf_path, data_dir)
        if sf.file_hash in seen_hashes:
            logger.warning(f"duplicate hash within scan, skipping: {pdf_path}")
            counts["duplicate"] += 1
            continue
        seen_hashes.add(sf.file_hash)

        _, action = await db.upsert_source_file(sf)
        counts[action] += 1
        logger.info(f"{action:>10}  {sf.path}  ({sf.file_hash[:12]}…)")

    print(f"\nScanned {data_dir}")
    print(f"  inserted:   {counts['inserted']}")
    print(f"  updated:    {counts['updated']}")
    print(f"  unchanged:  {counts['unchanged']}")
    print(f"  duplicates: {counts['duplicate']}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="crawler scan",
        description="Walk crawler-data/, hash each PDF, upsert the manifest.",
    )
    parser.add_argument("--data-dir", type=Path, default=None,
                        help="Library directory (default: settings.data_dir)")
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()
    setup_logging(args.log_level)
    asyncio.run(scan(args, Settings()))


if __name__ == "__main__":
    main()
