"""Text processing for header/footer detection and line handling."""

import re
from collections import Counter
from typing import List, Set, Tuple

from .models import LineInfo, PageContent


def split_text_to_lines(
    raw_text: str, text_blocks: List[dict], page_height: float
) -> List[LineInfo]:
    """Split page text into lines with normalized Y-position information.

    Builds a mapping from text content to vertical position using PyMuPDF
    text blocks, then splits the raw text into individual lines, attaching
    the Y-position (normalized to 0.0-1.0 from top of page) where available.

    Lines without a matching block get y_position=None, which causes
    mark_headers_footers() to fall back to line-index-based detection.

    Args:
        raw_text: Full page text as extracted by PyMuPDF.
        text_blocks: List of block dicts with 'bbox' (x0, y0, x1, y1) and 'text'.
        page_height: Page height in points, used to normalize Y-positions.

    Returns:
        List of LineInfo with 1-indexed line numbers and optional y_position.
    """
    lines: List[LineInfo] = []

    # Build a mapping of text to y-position from blocks
    text_positions: dict[str, float] = {}
    for block in text_blocks:
        bbox = block.get("bbox")
        if bbox and block.get("text"):
            # Use top y-coordinate (y0) as position
            y_pos = bbox[1]
            # Normalize y position to 0-1 range
            normalized_y = y_pos / page_height if page_height > 0 else 0
            for line in block["text"].split("\n"):
                if line.strip():
                    text_positions[line.strip()] = normalized_y

    # Split raw text into lines
    raw_lines = raw_text.split("\n")
    for i, line_text in enumerate(raw_lines):
        stripped = line_text.strip()
        if not stripped:
            continue

        # Try to find y-position from blocks
        y_pos = text_positions.get(stripped)

        lines.append(
            LineInfo(
                line_number=len(lines) + 1,  # 1-indexed
                text=stripped,
                y_position=y_pos,
            )
        )

    return lines


def detect_page_number(text: str) -> bool:
    """Detect if a line is likely a standalone page number.

    Matches common page number formats: pure digits, roman numerals,
    "Page X", and "X of Y". Used by mark_headers_footers() to identify
    page numbers in header/footer zones even when they don't appear in
    the repeating patterns set (since their digits change every page).
    """
    text = text.strip()

    # Standalone digits
    if text.isdigit():
        return True

    # Roman numerals (common for front matter)
    if re.match(r"^[ivxlcdmIVXLCDM]+$", text):
        return True

    # "Page X" or "X of Y" patterns
    if re.match(r"^page\s+\d+$", text, re.IGNORECASE):
        return True
    if re.match(r"^\d+\s+of\s+\d+$", text, re.IGNORECASE):
        return True

    return False


def normalize_for_comparison(text: str) -> str:
    """Normalize text for cross-page repetition comparison.

    Strips all digits, collapses whitespace, and lowercases so that lines
    differing only in page/chapter numbers compare as equal. For example,
    "Chapter 5 — Introduction" and "Chapter 12 — Introduction" both
    normalize to "chapter  — introduction".
    """
    # Remove digits (page numbers vary)
    text = re.sub(r"\d+", "", text)
    # Normalize whitespace
    text = " ".join(text.split())
    # Lowercase
    return text.lower().strip()


def find_repeating_patterns(
    pages: List[PageContent], min_occurrence_ratio: float = 0.5
) -> Set[str]:
    """Find normalized text patterns that repeat across pages (Phase 1).

    Scans the first and last 3 lines of each page, normalizes them (via
    normalize_for_comparison), and counts how many pages each pattern
    appears on. Patterns appearing on at least min_occurrence_ratio of
    the sampled pages are returned.

    These patterns are passed to mark_headers_footers() to identify
    which lines in header/footer zones are actual headers/footers vs.
    body text that happens to be near the page edge.

    Args:
        pages: Pages to sample. Typically a subset (first N pages) for
            performance — the pipeline uses header_footer_sample_pages.
        min_occurrence_ratio: Minimum fraction of pages a normalized
            pattern must appear on to be considered repeating (default 0.5).

    Returns:
        Set of normalized pattern strings that exceed the occurrence threshold.
    """
    if not pages:
        return set()

    # Collect patterns from header/footer zones
    pattern_counts: Counter[str] = Counter()
    lines_per_zone = 3  # Check first and last 3 lines

    for page in pages:
        if not page.lines:
            continue

        # Header zone (first few lines)
        header_lines = page.lines[:lines_per_zone]
        for line in header_lines:
            normalized = normalize_for_comparison(line.text)
            if normalized and len(normalized) > 2:  # Skip very short
                pattern_counts[normalized] += 1

        # Footer zone (last few lines)
        footer_lines = page.lines[-lines_per_zone:]
        for line in footer_lines:
            normalized = normalize_for_comparison(line.text)
            if normalized and len(normalized) > 2:
                pattern_counts[normalized] += 1

    # Find patterns appearing on enough pages
    min_occurrences = int(len(pages) * min_occurrence_ratio)
    repeating = {
        pattern
        for pattern, count in pattern_counts.items()
        if count >= min_occurrences
    }

    return repeating


def mark_headers_footers(
    pages: List[PageContent],
    header_zone_ratio: float = 0.08,
    footer_zone_ratio: float = 0.10,
    repeating_patterns: Set[str] = None,
) -> List[PageContent]:
    """Mark lines as headers or footers based on position and content (Phase 2).

    Uses a two-condition approach to avoid false positives: a line must be
    both in a header/footer zone AND match a known repeating pattern or
    page number format.

    Primary method (when y_position is available):
        - Header zone: y_position < header_zone_ratio (top of page)
        - Footer zone: y_position > 1 - footer_zone_ratio (bottom of page)
        - Line is marked only if its normalized text is in repeating_patterns
          or it matches detect_page_number()

    Fallback method (when y_position is None):
        - Uses line_number / total_lines as a proxy for vertical position
        - Only checks for page numbers (not repeating patterns), since
          line-index position is less spatially reliable

    Args:
        pages: All pages to mark (not just the sample used for pattern discovery).
        header_zone_ratio: Fraction of page height defining the header zone
            from the top (default 0.08 = top 8%).
        footer_zone_ratio: Fraction of page height defining the footer zone
            from the bottom (default 0.10 = bottom 10%).
        repeating_patterns: Set of normalized patterns from find_repeating_patterns().

    Returns:
        New list of PageContent with is_header/is_footer flags set on lines.
    """
    if repeating_patterns is None:
        repeating_patterns = set()

    marked_pages: List[PageContent] = []

    for page in pages:
        marked_lines: List[LineInfo] = []

        for line in page.lines:
            is_header = False
            is_footer = False

            y_pos = line.y_position

            if y_pos is not None:
                # Check if in header zone
                if y_pos < header_zone_ratio:
                    normalized = normalize_for_comparison(line.text)
                    if (
                        normalized in repeating_patterns
                        or detect_page_number(line.text)
                    ):
                        is_header = True

                # Check if in footer zone
                elif y_pos > (1 - footer_zone_ratio):
                    normalized = normalize_for_comparison(line.text)
                    if (
                        normalized in repeating_patterns
                        or detect_page_number(line.text)
                    ):
                        is_footer = True
            else:
                # Fallback: use line position in list
                total_lines = len(page.lines)
                line_ratio = line.line_number / total_lines if total_lines > 0 else 0

                if line_ratio < 0.1:  # First 10% of lines
                    if detect_page_number(line.text):
                        is_header = True
                elif line_ratio > 0.9:  # Last 10% of lines
                    if detect_page_number(line.text):
                        is_footer = True

            marked_lines.append(
                LineInfo(
                    line_number=line.line_number,
                    text=line.text,
                    is_header=is_header,
                    is_footer=is_footer,
                    y_position=line.y_position,
                )
            )

        marked_pages.append(
            PageContent(
                page_number=page.page_number,
                lines=marked_lines,
                raw_text=page.raw_text,
            )
        )

    return marked_pages


def get_content_lines(page: PageContent) -> List[LineInfo]:
    """Return only body lines from a page, excluding headers and footers.

    Filters out lines where is_header or is_footer is True (as set by
    mark_headers_footers()). Used by HeadingLocator for semantic matching
    and by extract_content_text() for content extraction.

    Args:
        page: A PageContent whose lines have been through mark_headers_footers().

    Returns:
        List of LineInfo where both is_header and is_footer are False.
    """
    return [
        line for line in page.lines if not line.is_header and not line.is_footer
    ]


def build_page_content(
    page_number: int,
    raw_text: str,
    text_blocks: List[dict],
    page_height: float,
) -> PageContent:
    """Build a PageContent from raw PDF extraction data.

    Delegates to split_text_to_lines() for line parsing and Y-position
    mapping, then wraps the result into a PageContent. Called once per page
    in ExtractionPipeline.extract_pdf_data().

    Args:
        page_number: 1-indexed PDF page number.
        raw_text: Full page text as extracted by PyMuPDF.
        text_blocks: PyMuPDF text block dicts with 'bbox' and 'text' keys.
        page_height: Page height in points, used to normalize Y-positions.

    Returns:
        PageContent with lines that have Y-positions attached (where available)
        but is_header/is_footer not yet set (that happens in mark_headers_footers).
    """
    lines = split_text_to_lines(raw_text, text_blocks, page_height)
    return PageContent(
        page_number=page_number,
        lines=lines,
        raw_text=raw_text,
    )
