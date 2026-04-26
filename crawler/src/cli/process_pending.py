"""Process every source file with segmentation_status='pending'."""

import argparse
import asyncio
import logging
from pathlib import Path

from src.config import Settings, setup_logging
from src.database import DatabaseManager
from src.pipeline import ExtractionPipeline, PipelineConfig

logger = logging.getLogger(__name__)


async def process_pending(args: argparse.Namespace, settings: Settings) -> None:
    data_dir: Path = args.data_dir or settings.data_dir
    db = DatabaseManager(settings.database_url)

    pending = await db.get_pending_source_files()
    if args.limit:
        pending = pending[: args.limit]

    if not pending:
        print("No pending source files.")
        return

    config = PipelineConfig.from_settings(settings)
    if args.max_depth is not None:
        config.max_depth = args.max_depth
    if args.min_confidence is not None:
        config.min_heading_confidence = args.min_confidence

    print(f"Processing {len(pending)} pending file(s)...\n")
    pipeline = ExtractionPipeline(config)

    succeeded = 0
    failed = 0
    for sf in pending:
        full_path = data_dir / sf.path
        if not full_path.is_file():
            err = f"file missing on disk: {full_path}"
            logger.error(err)
            await db.mark_source_file_failed(sf.id, err)
            failed += 1
            continue

        await db.mark_source_file_processing(sf.id)
        try:
            book_id = await pipeline.process_pdf(full_path)
            await db.mark_source_file_processed(sf.id, book_id)
            print(f"  ok    {sf.file_name}  -> book_id={book_id}")
            succeeded += 1
        except Exception as e:
            logger.exception(f"failed processing {sf.path}")
            await db.mark_source_file_failed(sf.id, str(e))
            print(f"  fail  {sf.file_name}  -> {e}")
            failed += 1

    print(f"\nDone. Succeeded: {succeeded}  Failed: {failed}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="crawler process-pending",
        description="Process every source file with segmentation_status='pending'.",
    )
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--max-depth", type=int, default=None)
    parser.add_argument("--min-confidence", type=float, default=None)
    parser.add_argument("--limit", type=int, default=None,
                        help="Process at most N entries this run.")
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()
    setup_logging(args.log_level)
    asyncio.run(process_pending(args, Settings()))


if __name__ == "__main__":
    main()
