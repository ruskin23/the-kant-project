"""Print manifest counts grouped by segmentation_status."""

import argparse
import asyncio

from src.config import Settings, setup_logging
from src.database import DatabaseManager


async def status(settings: Settings) -> None:
    db = DatabaseManager(settings.database_url)
    summary = await db.get_library_summary()
    print("Library status:")
    print(f"  total:       {summary.get('total', 0)}")
    print(f"  pending:     {summary.get('pending', 0)}")
    print(f"  processing:  {summary.get('processing', 0)}")
    print(f"  processed:   {summary.get('processed', 0)}")
    print(f"  failed:      {summary.get('failed', 0)}")
    print(f"  skipped:     {summary.get('skipped', 0)}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="crawler status",
        description="Print manifest counts by segmentation_status.",
    )
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()
    setup_logging(args.log_level)
    asyncio.run(status(Settings()))


if __name__ == "__main__":
    main()
