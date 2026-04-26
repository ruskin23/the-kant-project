"""Viewer for displaying extraction results in a hierarchical format."""

from typing import List

from .models import Extraction


def get_indent(level: int) -> str:
    """Get indentation string for a given level."""
    return "  " * (level - 1)


def get_content_preview(content: str, max_chars: int = 60) -> tuple[str, str]:
    """
    Get first and last lines of content.

    Returns: (first_line, last_line)
    """
    if not content or not content.strip():
        return ("(empty)", "(empty)")

    lines = [line.strip() for line in content.split("\n") if line.strip()]

    if not lines:
        return ("(empty)", "(empty)")

    first_line = lines[0][:max_chars]
    if len(lines[0]) > max_chars:
        first_line += "..."

    if len(lines) == 1:
        return (first_line, "(same)")

    last_line = lines[-1][:max_chars]
    if len(lines[-1]) > max_chars:
        last_line += "..."

    return (first_line, last_line)


def format_extraction_tree(extractions: List[Extraction], show_pages: bool = True) -> str:
    """
    Format extractions as a hierarchical tree view.

    Args:
        extractions: List of extractions sorted by page/line
        show_pages: Whether to show page numbers

    Returns:
        Formatted string representation
    """
    lines = []

    for ext in extractions:
        indent = get_indent(ext.level)
        first_line, last_line = get_content_preview(ext.content)

        # Level indicator
        level_marker = "─" * ext.level

        # Heading line
        if show_pages:
            page_info = f"[p{ext.page_start}"
            if ext.page_end != ext.page_start:
                page_info += f"-{ext.page_end}"
            page_info += "]"
            heading_line = f"{indent}├{level_marker} {ext.heading} {page_info}"
        else:
            heading_line = f"{indent}├{level_marker} {ext.heading}"

        lines.append(heading_line)

        # Content preview
        content_indent = indent + "│" + " " * ext.level + " "
        lines.append(f"{content_indent}↳ {first_line}")
        if last_line != "(same)":
            lines.append(f"{content_indent}⋮")
            lines.append(f"{content_indent}↲ {last_line}")

        lines.append("")  # Blank line between entries

    return "\n".join(lines)


def format_toc_tree(extractions: List[Extraction]) -> str:
    """
    Format extractions as a simple TOC-style tree (no content preview).

    Args:
        extractions: List of extractions sorted by page/line

    Returns:
        Formatted string representation
    """
    lines = []

    for ext in extractions:
        indent = "  " * (ext.level - 1)
        page_info = f"p{ext.page_start}"
        if ext.page_end != ext.page_start:
            page_info += f"-{ext.page_end}"

        # Count content lines
        content_lines = len([l for l in ext.content.split("\n") if l.strip()]) if ext.content else 0

        lines.append(f"{indent}L{ext.level}: {ext.heading} [{page_info}, {content_lines} lines]")

    return "\n".join(lines)


def print_extraction_summary(extractions: List[Extraction]) -> None:
    """Print a summary of extractions."""
    if not extractions:
        print("No extractions found.")
        return

    total = len(extractions)
    by_level = {}
    total_content_lines = 0

    for ext in extractions:
        by_level[ext.level] = by_level.get(ext.level, 0) + 1
        if ext.content:
            total_content_lines += len([l for l in ext.content.split("\n") if l.strip()])

    print(f"Total extractions: {total}")
    print(f"Total content lines: {total_content_lines}")
    print("By level:")
    for level in sorted(by_level.keys()):
        count = by_level[level]
        print(f"  Level {level}: {count}")
