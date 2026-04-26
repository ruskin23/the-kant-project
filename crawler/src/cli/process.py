"""Process a single PDF through the extraction pipeline."""

import argparse
import asyncio
import sys
from pathlib import Path

from src.config import Settings, setup_logging
from src.pipeline import ExtractionPipeline, PipelineConfig


async def process(args: argparse.Namespace, settings: Settings) -> None:
    if not args.pdf_path.exists():
        print(f"Error: PDF not found: {args.pdf_path}", file=sys.stderr)
        sys.exit(1)

    config = PipelineConfig.from_settings(settings)
    if args.max_depth is not None:
        config.max_depth = args.max_depth
    if args.min_confidence is not None:
        config.min_heading_confidence = args.min_confidence

    pipeline = ExtractionPipeline(config)
    book_id = await pipeline.process_pdf(args.pdf_path)
    print(f"Processed. Book ID: {book_id}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="crawler process",
        description="Process a single PDF (does not touch the manifest).",
    )
    parser.add_argument("pdf_path", type=Path)
    parser.add_argument("--max-depth", type=int, default=None)
    parser.add_argument("--min-confidence", type=float, default=None)
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()
    setup_logging(args.log_level)
    asyncio.run(process(args, Settings()))


if __name__ == "__main__":
    main()
