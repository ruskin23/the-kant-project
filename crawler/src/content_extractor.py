"""Content range computation and text extraction."""

from typing import List, Optional

from .models import ContentRange, Extraction, HeadingLocation, PageContent, Pages
from .text_processing import get_content_lines


def compute_content_ranges(
    heading_locations: List[HeadingLocation],
    pages: Pages,
) -> List[ContentRange]:
    """
    Compute content ranges for each heading.

    For heading at level N, content runs until next heading at level <= N.
    This implements inclusive nesting.
    """
    if not heading_locations:
        return []

    # Sort by (page_number, line_number) to get document order
    sorted_locations = sorted(
        heading_locations,
        key=lambda h: (h.page_number, h.line_number),
    )

    # Get document end (last page, last line)
    last_page = pages.pages[-1] if pages.pages else None
    if not last_page:
        return []

    doc_end_page = last_page.page_number
    doc_end_line = len(last_page.lines) if last_page.lines else 1

    ranges: List[ContentRange] = []

    for i, loc in enumerate(sorted_locations):
        # Content starts on the line after the heading
        start_page = loc.page_number
        start_line = loc.line_number + 1  # Skip heading line itself

        # Find end: next heading at level <= current level
        end_page = doc_end_page
        end_line = doc_end_line

        for j in range(i + 1, len(sorted_locations)):
            next_loc = sorted_locations[j]
            if next_loc.level <= loc.level:
                # Found the end boundary
                end_page = next_loc.page_number
                # End at the line before the next heading
                end_line = next_loc.line_number - 1

                # Handle case where next heading is on line 1
                if end_line < 1:
                    # Content ends on previous page
                    end_page -= 1
                    if end_page >= 1:
                        page_map = {p.page_number: p for p in pages.pages}
                        prev_page = page_map.get(end_page)
                        if prev_page and prev_page.lines:
                            end_line = len(prev_page.lines)
                        else:
                            end_line = 1
                    else:
                        # Edge case: no content
                        end_page = start_page
                        end_line = start_line - 1

                break

        # Handle edge case where start_line exceeds page lines
        page_map = {p.page_number: p for p in pages.pages}
        start_page_obj = page_map.get(start_page)
        if start_page_obj and start_line > len(start_page_obj.lines):
            # Heading was on last line, content starts on next page
            if start_page + 1 in page_map:
                start_page += 1
                start_line = 1

        ranges.append(
            ContentRange(
                heading=loc.heading,
                level=loc.level,
                page_start=start_page,
                line_start=start_line,
                page_end=end_page,
                line_end=end_line,
            )
        )

    return ranges


def extract_content_text(
    content_range: ContentRange,
    pages: Pages,
) -> str:
    """Extract body text for a content range, skipping headers and footers.

    Iterates over the pages spanned by the content range and collects text
    from lines within the specified line-number bounds. Header and footer
    lines (as marked by mark_headers_footers()) are excluded via
    get_content_lines(), so repeating page numbers and running titles do
    not appear in the extracted content.

    Handles single-page ranges (start and end on the same page), multi-page
    ranges (partial first page, full middle pages, partial last page), and
    edge cases where the range is empty or inverted.

    Args:
        content_range: Defines the page/line boundaries to extract from.
        pages: All pages in the document (with header/footer flags set).

    Returns:
        Newline-joined text of the body lines within the range. Empty string
        if the range is empty or invalid.
    """
    page_map = {p.page_number: p for p in pages.pages}

    text_parts: List[str] = []

    start_page = content_range.page_start
    end_page = content_range.page_end
    start_line = content_range.line_start
    end_line = content_range.line_end

    # Validate range
    if end_page < start_page:
        return ""
    if end_page == start_page and end_line < start_line:
        return ""

    for page_num in range(start_page, end_page + 1):
        page = page_map.get(page_num)
        if not page:
            continue

        content_lines = get_content_lines(page)

        # Determine line range for this page
        if page_num == start_page and page_num == end_page:
            # Single page - extract from start_line to end_line
            lines_to_extract = [
                line
                for line in content_lines
                if start_line <= line.line_number <= end_line
            ]
        elif page_num == start_page:
            # First page - from start_line to end
            lines_to_extract = [
                line for line in content_lines if line.line_number >= start_line
            ]
        elif page_num == end_page:
            # Last page - from start to end_line
            lines_to_extract = [
                line for line in content_lines if line.line_number <= end_line
            ]
        else:
            # Middle page - all content lines
            lines_to_extract = content_lines

        # Add text
        for line in lines_to_extract:
            text_parts.append(line.text)

    return "\n".join(text_parts)


def build_extractions(
    heading_locations: List[HeadingLocation],
    pages: Pages,
) -> List[Extraction]:
    """
    Build final Extraction objects with content.

    Computes content ranges and extracts text for each heading.
    """
    content_ranges = compute_content_ranges(heading_locations, pages)

    # Match ranges back to locations (same order after sorting)
    sorted_locations = sorted(
        heading_locations,
        key=lambda h: (h.page_number, h.line_number),
    )

    extractions: List[Extraction] = []

    for loc, content_range in zip(sorted_locations, content_ranges):
        content = extract_content_text(content_range, pages)

        extractions.append(
            Extraction(
                heading=loc.heading,
                content=content,
                level=loc.level,
                page_start=content_range.page_start,
                page_end=content_range.page_end,
                line_start=content_range.line_start,
                line_end=content_range.line_end,
            )
        )

    return extractions
