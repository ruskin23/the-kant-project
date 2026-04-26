"""Heading location using semantic similarity."""

import re
from typing import List, Optional, Protocol, Tuple

import numpy as np

from .models import HeadingLocation, PageContent, Pages, TOC
from .text_processing import get_content_lines


class TextEncoder(Protocol):
    def encode(self, texts: List[str]) -> np.ndarray: ...


def normalize_heading(text: str) -> str:
    """
    Normalize heading text for comparison.

    - Remove leading section numbers (1.1, 1.1.1, Chapter 1, etc.)
    - Normalize whitespace
    - Lowercase
    """
    text = re.sub(r"^(chapter|section|appendix)\s+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^[\d.]+\s*", "", text)
    text = re.sub(r"^[A-Z]\.\d*\s*", "", text)  # A.1, B.2, etc.

    text = text.rstrip(":")
    text = " ".join(text.split())
    return text.lower().strip()


def preprocess_line_for_matching(line: str) -> str:
    """Same normalization as `normalize_heading`, plus PDF-artifact cleanup."""
    normalized = normalize_heading(line)
    normalized = re.sub(r"\s*\.\s*\.\s*\.\s*", " ", normalized)  # dot leaders
    return normalized


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two vectors. Returns 0.0 for zero-norm inputs."""
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


class HeadingLocator:
    """Locates headings in document pages using semantic similarity."""

    def __init__(self, encoder: TextEncoder):
        self.encoder = encoder

    def find_heading_on_page(
        self,
        heading: str,
        page: PageContent,
    ) -> Tuple[int, float]:
        """
        Find which line on the page matches the heading.

        Returns (line_number, confidence_score). Returns (-1, 0.0) if no good match.
        """
        content_lines = get_content_lines(page)
        if not content_lines:
            return -1, 0.0

        normalized_heading = normalize_heading(heading)
        if not normalized_heading:
            return -1, 0.0

        line_texts = [preprocess_line_for_matching(line.text) for line in content_lines]

        valid_indices = [i for i, text in enumerate(line_texts) if text]
        if not valid_indices:
            return -1, 0.0

        valid_texts = [line_texts[i] for i in valid_indices]

        heading_embedding = self.encoder.encode([normalized_heading])[0]
        line_embeddings = self.encoder.encode(valid_texts)

        best_idx = -1
        best_score = 0.0
        for i, line_emb in enumerate(line_embeddings):
            score = cosine_similarity(heading_embedding, line_emb)
            if score > best_score:
                best_score = score
                best_idx = i

        if best_idx == -1:
            return -1, 0.0

        original_idx = valid_indices[best_idx]
        return content_lines[original_idx].line_number, best_score

    def locate_heading(
        self,
        toc_index: int,
        heading: str,
        level: int,
        expected_page: int,
        pages: Pages,
        min_confidence: float = 0.6,
        search_adjacent: bool = True,
    ) -> Optional[HeadingLocation]:
        """Locate a single heading, optionally searching adjacent pages."""
        page_map = {p.page_number: p for p in pages.pages}

        pages_to_try = [expected_page]
        if search_adjacent:
            if expected_page + 1 in page_map:
                pages_to_try.append(expected_page + 1)
            if expected_page - 1 in page_map and expected_page - 1 > 0:
                pages_to_try.append(expected_page - 1)

        best_result: Optional[HeadingLocation] = None
        best_confidence = 0.0

        for page_num in pages_to_try:
            page = page_map.get(page_num)
            if not page:
                continue

            line_num, confidence = self.find_heading_on_page(heading, page)
            if confidence > best_confidence:
                best_confidence = confidence
                if confidence >= min_confidence:
                    best_result = HeadingLocation(
                        toc_index=toc_index,
                        heading=heading,
                        level=level,
                        page_number=page_num,
                        line_number=line_num,
                        confidence=confidence,
                    )

        return best_result

    def locate_all_headings(
        self,
        toc: TOC,
        pages: Pages,
        min_confidence: float = 0.6,
        search_adjacent: bool = True,
    ) -> List[HeadingLocation]:
        """Locate every TOC heading. Returns only the ones found above threshold."""
        locations: List[HeadingLocation] = []
        for i, entry in enumerate(toc.entries):
            location = self.locate_heading(
                toc_index=i,
                heading=entry.title,
                level=entry.level,
                expected_page=entry.page_number,
                pages=pages,
                min_confidence=min_confidence,
                search_adjacent=search_adjacent,
            )
            if location:
                locations.append(location)
        return locations
