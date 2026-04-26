"""View extraction results from PDF (preview) or database."""

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import List, Optional

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import Settings
from src.database import DatabaseManager
from src.models import Extraction
from src.pipeline import ExtractionPipeline, PipelineConfig
from src.viewer import format_extraction_tree, format_toc_tree, print_extraction_summary


def extractions_to_dict(extractions: List[Extraction]) -> List[dict]:
    """Convert extractions to JSON-serializable dicts."""
    return [
        {
            "heading": ext.heading,
            "level": ext.level,
            "page_start": ext.page_start,
            "page_end": ext.page_end,
            "line_start": ext.line_start,
            "line_end": ext.line_end,
            "content": ext.content,
        }
        for ext in extractions
    ]


def dict_to_extractions(data: List[dict]) -> List[Extraction]:
    """Convert dicts back to Extraction objects."""
    return [Extraction(**d) for d in data]


def display_extractions(
    extractions: List[Extraction],
    title: str,
    view_mode: str,
    metadata: Optional[dict] = None,
) -> None:
    """Display extractions in the specified format."""
    # Header
    print(f"\n{'═' * 70}")
    print(f"  {title}")
    if metadata:
        if metadata.get("authors"):
            print(f"  by {', '.join(metadata['authors'])}")
        if metadata.get("num_pages"):
            print(f"  {metadata['num_pages']} pages | {len(extractions)} extractions")
    else:
        print(f"  {len(extractions)} extractions")
    print(f"{'═' * 70}\n")

    if view_mode == "tree":
        print(format_extraction_tree(extractions))
    elif view_mode == "toc":
        print(format_toc_tree(extractions))
    elif view_mode == "summary":
        print_extraction_summary(extractions)

    print()


def preview_pdf(
    pdf_path: Path,
    config: PipelineConfig,
    view_mode: str,
    output_path: Optional[Path],
) -> None:
    """Extract from PDF and display/save results."""
    pipeline = ExtractionPipeline(config)
    metadata, toc, pages, extractions = pipeline.process_pdf_without_db(pdf_path)

    if output_path:
        # Save to JSON
        output_data = {
            "source": "preview",
            "pdf_path": str(pdf_path),
            "metadata": {
                "title": metadata.title,
                "authors": metadata.authors,
                "num_pages": metadata.num_pages,
            },
            "toc_entries": len(toc.entries),
            "extractions": extractions_to_dict(extractions),
        }
        output_path.write_text(json.dumps(output_data, indent=2))
        print(f"Saved {len(extractions)} extractions to {output_path}")
    else:
        # Display
        display_extractions(
            extractions,
            title=metadata.title,
            view_mode=view_mode,
            metadata={
                "authors": metadata.authors,
                "num_pages": metadata.num_pages,
            },
        )


async def view_from_db(
    book_name: str,
    db_url: str,
    view_mode: str,
    output_path: Optional[Path],
) -> None:
    """Query database and display/save results."""
    db = DatabaseManager(db_url)

    # Search for book
    async with db.connection() as conn:
        # Search by title (case-insensitive partial match)
        result = await conn.execute(
            """
            SELECT id, title, authors, total_pages
            FROM books
            WHERE LOWER(title) LIKE LOWER(%s)
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (f"%{book_name}%",),
        )
        book = await result.fetchone()

        if not book:
            print(f"Error: No book found matching '{book_name}'", file=sys.stderr)
            sys.exit(1)

        book_id, title, authors, total_pages = book

        # Get extractions
        extraction_rows = await db.get_extractions(book_id)

    extractions = [
        Extraction(
            heading=row["heading"],
            content=row["content"] or "",
            level=row["level"] or 1,
            page_start=row["page_start"] or 0,
            page_end=row["page_end"] or 0,
            line_start=row["line_start"] or 0,
            line_end=row["line_end"] or 0,
        )
        for row in extraction_rows
    ]

    if output_path:
        # Save to JSON
        output_data = {
            "source": "database",
            "book_id": book_id,
            "metadata": {
                "title": title,
                "authors": authors,
                "num_pages": total_pages,
            },
            "extractions": extractions_to_dict(extractions),
        }
        output_path.write_text(json.dumps(output_data, indent=2))
        print(f"Saved {len(extractions)} extractions to {output_path}")
    else:
        # Display
        display_extractions(
            extractions,
            title=title,
            view_mode=view_mode,
            metadata={
                "authors": authors,
                "num_pages": total_pages,
            },
        )


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="View extraction results from PDF or database"
    )

    # Source - mutually exclusive
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument(
        "--preview",
        type=Path,
        metavar="PDF_PATH",
        help="Preview extraction from a PDF file (no database)",
    )
    source_group.add_argument(
        "--db",
        type=str,
        metavar="BOOK_NAME",
        help="View extractions from database by book name (partial match)",
    )

    # View mode
    parser.add_argument(
        "--mode",
        type=str,
        default="toc",
        choices=["tree", "toc", "summary"],
        help="View mode: tree (with content), toc (headings only), summary (stats)",
    )

    # Output
    parser.add_argument(
        "--output",
        type=Path,
        metavar="FILE",
        help="Save results to JSON file instead of printing",
    )

    # Config overrides
    parser.add_argument(
        "--max-depth",
        type=int,
        default=None,
        help="Maximum TOC depth (preview mode only)",
    )
    parser.add_argument(
        "--min-confidence",
        type=float,
        default=None,
        help="Minimum heading match confidence (preview mode only)",
    )

    args = parser.parse_args()

    # Quiet logging for clean output
    logging.basicConfig(level=logging.WARNING)

    settings = Settings()

    if args.preview:
        # Preview from PDF
        if not args.preview.exists():
            print(f"Error: PDF file not found: {args.preview}", file=sys.stderr)
            sys.exit(1)

        config = PipelineConfig.from_settings(settings)
        if args.max_depth is not None:
            config.max_depth = args.max_depth
        if args.min_confidence is not None:
            config.min_heading_confidence = args.min_confidence

        preview_pdf(args.preview, config, args.mode, args.output)

    elif args.db:
        # View from database
        asyncio.run(
            view_from_db(args.db, settings.database_url, args.mode, args.output)
        )


if __name__ == "__main__":
    main()
