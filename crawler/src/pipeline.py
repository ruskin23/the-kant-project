"""Main extraction pipeline orchestration."""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import List

from .config import Settings
from .content_extractor import build_extractions
from .database import DatabaseManager
from .embedder import Embedder
from .heading_locator import HeadingLocator
from .models import Extraction, HeadingLocation, Metadata, Pages, PageContent, TOC
from .pdf_reader import (
    TOCNotFoundError,
    extract_all_pages,
    extract_metadata,
    extract_toc,
    open_pdf,
)
from .text_processing import (
    build_page_content,
    find_repeating_patterns,
    mark_headers_footers,
)


@dataclass
class PipelineConfig:
    """Configuration for the extraction pipeline."""

    max_depth: int = 3
    min_heading_confidence: float = 0.6
    embedding_model: str = "all-MiniLM-L6-v2"
    header_zone_ratio: float = 0.08
    footer_zone_ratio: float = 0.10
    min_repetition_ratio: float = 0.5
    header_footer_sample_pages: int = 20
    database_url: str = "postgresql://localhost/knowbase"
    search_adjacent_pages: bool = True

    @classmethod
    def from_settings(cls, settings: Settings) -> "PipelineConfig":
        """Create config from Settings object."""
        return cls(
            max_depth=settings.max_toc_depth,
            min_heading_confidence=settings.min_heading_confidence,
            embedding_model=settings.embedding_model,
            header_zone_ratio=settings.header_zone_ratio,
            footer_zone_ratio=settings.footer_zone_ratio,
            min_repetition_ratio=settings.min_repetition_ratio,
            header_footer_sample_pages=settings.header_footer_sample_pages,
            database_url=settings.database_url,
            search_adjacent_pages=settings.adjacent_page_search,
        )


class ExtractionPipeline:
    """Orchestrates the full PDF extraction pipeline."""

    def __init__(self, config: PipelineConfig):
        self.config = config
        self.logger = logging.getLogger(__name__)
        self.db = DatabaseManager(config.database_url)
        self.logger.info(f"Loading embedding model: {config.embedding_model}")
        self.heading_locator = HeadingLocator(Embedder(config.embedding_model))

    def extract_pdf_data(
        self, pdf_path: Path
    ) -> tuple[Metadata, TOC, Pages]:
        """
        Extract all data from PDF without database operations.

        Returns: (metadata, toc, pages)
        """
        self.logger.info(f"Opening PDF: {pdf_path}")
        doc = open_pdf(pdf_path)

        try:
            # Extract metadata
            self.logger.info("Extracting metadata")
            metadata = extract_metadata(doc)
            self.logger.info(f"Title: {metadata.title}, Pages: {metadata.num_pages}")

            # Extract TOC
            self.logger.info(f"Extracting TOC (max depth: {self.config.max_depth})")
            toc = extract_toc(doc, max_depth=self.config.max_depth)
            self.logger.info(f"Found {len(toc.entries)} TOC entries")

            # Extract all pages
            self.logger.info("Extracting page text")
            raw_pages = extract_all_pages(doc)

            # Build PageContent objects
            pages_list: List[PageContent] = []
            for page_num, raw_text, blocks, height in raw_pages:
                page_content = build_page_content(page_num, raw_text, blocks, height)
                pages_list.append(page_content)

            pages = Pages(pages=pages_list)
            self.logger.info(f"Extracted {len(pages.pages)} pages")

            # Detect headers/footers
            self.logger.info("Detecting headers and footers")
            sample_size = min(
                self.config.header_footer_sample_pages, len(pages.pages)
            )
            sample_pages = pages.pages[:sample_size]
            repeating = find_repeating_patterns(
                sample_pages, self.config.min_repetition_ratio
            )
            self.logger.info(f"Found {len(repeating)} repeating patterns")

            # Mark headers/footers on all pages
            marked_pages = mark_headers_footers(
                pages.pages,
                header_zone_ratio=self.config.header_zone_ratio,
                footer_zone_ratio=self.config.footer_zone_ratio,
                repeating_patterns=repeating,
            )
            pages = Pages(pages=marked_pages)

            return metadata, toc, pages

        finally:
            doc.close()

    def locate_headings(
        self, toc: TOC, pages: Pages
    ) -> List[HeadingLocation]:
        """Locate all headings in the document."""
        self.logger.info("Locating headings using semantic similarity")

        locations = self.heading_locator.locate_all_headings(
            toc=toc,
            pages=pages,
            min_confidence=self.config.min_heading_confidence,
            search_adjacent=self.config.search_adjacent_pages,
        )

        found = len(locations)
        total = len(toc.entries)
        self.logger.info(f"Located {found}/{total} headings")

        # Report missing headings
        if found < total:
            found_indices = {loc.toc_index for loc in locations}
            for i, entry in enumerate(toc.entries):
                if i not in found_indices:
                    self.logger.warning(
                        f"Could not locate heading: '{entry.title}' (page {entry.page_number})"
                    )

        return locations

    def extract_content(
        self, heading_locations: List[HeadingLocation], pages: Pages
    ) -> List[Extraction]:
        """Extract content for all located headings."""
        self.logger.info("Extracting content for headings")
        extractions = build_extractions(heading_locations, pages)
        self.logger.info(f"Created {len(extractions)} extractions")
        return extractions

    async def process_pdf(self, pdf_path: Path) -> int:
        """Run the full pipeline and return book_id. Cleans up partial state on failure."""
        metadata, toc, pages = self.extract_pdf_data(pdf_path)

        existing_id = await self.db.book_exists(metadata.title)
        if existing_id:
            self.logger.info(f"Book already exists with ID {existing_id}, replacing")
            await self.db.delete_book(existing_id)

        book_id = await self.db.insert_book(metadata, str(pdf_path.resolve()))
        self.logger.info(f"Created book with ID: {book_id}")

        try:
            await self.db.insert_pages(book_id, pages)
            await self.db.insert_toc(book_id, toc)
            heading_locations = self.locate_headings(toc, pages)
            extractions = self.extract_content(heading_locations, pages)
            await self.db.insert_extractions(book_id, extractions)
        except Exception:
            # Roll back the partial book so the manifest doesn't point at half-ingested state.
            await self.db.delete_book(book_id)
            raise

        self.logger.info(f"Pipeline complete. Book ID: {book_id}")
        return book_id

    def process_pdf_without_db(
        self, pdf_path: Path
    ) -> tuple[Metadata, TOC, Pages, List[Extraction]]:
        """
        Process PDF without database operations.

        Useful for testing or when database is not available.
        Returns: (metadata, toc, pages, extractions)
        """
        metadata, toc, pages = self.extract_pdf_data(pdf_path)
        heading_locations = self.locate_headings(toc, pages)
        extractions = self.extract_content(heading_locations, pages)
        return metadata, toc, pages, extractions
