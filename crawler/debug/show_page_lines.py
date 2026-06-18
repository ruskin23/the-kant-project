#!/usr/bin/env python3
"""Debug script to show lines on a page that will be used for semantic matching."""

import argparse
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.pdf_reader import open_pdf, extract_all_pages, extract_toc as pdf_extract_toc
from src.text_processing import (
    build_page_content,
    find_repeating_patterns,
    mark_headers_footers,
    get_content_lines,
)
from src.heading_locator import (
    normalize_heading,
    preprocess_line_for_matching,
    cosine_similarity,
    HeadingLocator,
)
from src.embedder import Embedder
from src.models import Pages
from src.config import Settings

# Will be lazily loaded if --toc-heading is provided
_locator = None

def get_locator(model_name: str) -> HeadingLocator:
    """Lazily load the heading locator."""
    global _locator
    if _locator is None:
        print("Loading embedding model...")
        _locator = HeadingLocator(Embedder(model_name))
    return _locator


def main():
    parser = argparse.ArgumentParser(
        description="Show lines on a page that will be used for semantic matching"
    )
    parser.add_argument("pdf", type=Path, help="Path to PDF file")
    parser.add_argument("page", type=int, help="Page number to inspect")
    parser.add_argument(
        "--all-lines",
        action="store_true",
        help="Show all lines, not just content lines",
    )
    parser.add_argument(
        "--toc-heading",
        type=str,
        help="Also show how a specific TOC heading would be normalized",
    )
    args = parser.parse_args()

    if not args.pdf.exists():
        print(f"Error: PDF not found: {args.pdf}")
        sys.exit(1)

    settings = Settings()

    # Extract pages (same flow as pipeline.py)
    print(f"Extracting pages from: {args.pdf}")
    doc = open_pdf(args.pdf)
    raw_pages = extract_all_pages(doc)

    # Build PageContent objects
    pages_list = []
    for page_num, raw_text, blocks, height in raw_pages:
        page_content = build_page_content(page_num, raw_text, blocks, height)
        pages_list.append(page_content)

    pages = Pages(pages=pages_list)

    # Find the requested page
    page_map = {p.page_number: p for p in pages.pages}
    if args.page not in page_map:
        print(f"Error: Page {args.page} not found. Available pages: {min(page_map.keys())}-{max(page_map.keys())}")
        sys.exit(1)

    # Detect repeating patterns (header/footer detection)
    sample_pages = pages.pages[: settings.header_footer_sample_pages]
    repeating_patterns = find_repeating_patterns(
        sample_pages, min_occurrence_ratio=settings.min_repetition_ratio
    )

    print(f"\n{'='*70}")
    print(f"REPEATING PATTERNS DETECTED (used for header/footer filtering)")
    print(f"{'='*70}")
    if repeating_patterns:
        for pattern in sorted(repeating_patterns):
            print(f"  - '{pattern}'")
    else:
        print("  (none detected)")

    # Mark headers/footers
    marked_pages = mark_headers_footers(
        pages.pages,
        header_zone_ratio=settings.header_zone_ratio,
        footer_zone_ratio=settings.footer_zone_ratio,
        repeating_patterns=repeating_patterns,
    )

    # Find the marked page
    marked_page = None
    for p in marked_pages:
        if p.page_number == args.page:
            marked_page = p
            break

    print(f"\n{'='*70}")
    print(f"PAGE {args.page} - ALL LINES")
    print(f"{'='*70}")
    print(f"Header zone: y < {settings.header_zone_ratio:.2f}")
    print(f"Footer zone: y > {1 - settings.footer_zone_ratio:.2f}")
    print()

    for line in marked_page.lines:
        y_str = f"{line.y_position:.3f}" if line.y_position is not None else "None "

        status = ""
        if line.is_header:
            status = "[HEADER]"
        elif line.is_footer:
            status = "[FOOTER]"

        print(f"  L{line.line_number:3d} | y={y_str} | {status:8s} | {line.text[:60]}")

    # Get content lines (what semantic matching will use)
    content_lines = get_content_lines(marked_page)

    # If --toc-heading provided, compute similarity scores
    similarity_scores = None
    normalized_heading = None
    if args.toc_heading:
        locator = get_locator(settings.embedding_model)
        normalized_heading = normalize_heading(args.toc_heading)

        # Get normalized line texts
        line_texts = [preprocess_line_for_matching(line.text) for line in content_lines]
        valid_indices = [i for i, text in enumerate(line_texts) if text]
        valid_texts = [line_texts[i] for i in valid_indices]

        if valid_texts and normalized_heading:
            # Compute embeddings
            heading_embedding = locator.encoder.encode([normalized_heading])[0]
            line_embeddings = locator.encoder.encode(valid_texts)

            # Compute similarity for each line
            similarity_scores = {}
            for i, line_emb in enumerate(line_embeddings):
                orig_idx = valid_indices[i]
                score = cosine_similarity(heading_embedding, line_emb)
                similarity_scores[orig_idx] = score

    print(f"\n{'='*70}")
    print(f"CONTENT LINES (used for semantic matching) - {len(content_lines)} lines")
    print(f"{'='*70}")
    if args.toc_heading:
        print(f"Showing similarity to: '{args.toc_heading}' -> '{normalized_heading}'")
        print(f"Min confidence threshold: {settings.min_heading_confidence}")
    print()

    for i, line in enumerate(content_lines):
        normalized = preprocess_line_for_matching(line.text)

        # Build similarity column if available
        sim_str = ""
        if similarity_scores is not None:
            score = similarity_scores.get(i, 0.0)
            # Highlight scores above threshold
            if score >= settings.min_heading_confidence:
                sim_str = f" | sim={score:.3f} ***"
            else:
                sim_str = f" | sim={score:.3f}"

        print(f"  L{line.line_number:3d}{sim_str}")
        print(f"       | Original:   {line.text[:55]}")
        print(f"       | Normalized: {normalized[:55]}")
        print()

    # If a TOC heading was provided, show how it would be normalized
    if args.toc_heading:
        print(f"\n{'='*70}")
        print(f"TOC HEADING NORMALIZATION")
        print(f"{'='*70}")
        print(f"  Original:   {args.toc_heading}")
        print(f"  Normalized: {normalize_heading(args.toc_heading)}")

    # Also show TOC entries for this page if any
    try:
        toc = pdf_extract_toc(doc)
        page_entries = [e for e in toc.entries if e.page_number == args.page]
        if page_entries:
            print(f"\n{'='*70}")
            print(f"TOC ENTRIES POINTING TO PAGE {args.page}")
            print(f"{'='*70}")
            for entry in page_entries:
                normalized = normalize_heading(entry.title)
                print(f"  Level {entry.level}: '{entry.title}'")
                print(f"            -> normalized: '{normalized}'")
                print()
    except Exception:
        pass  # No TOC or error

    doc.close()


if __name__ == "__main__":
    main()
