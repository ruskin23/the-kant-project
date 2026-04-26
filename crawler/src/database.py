"""Database operations for PostgreSQL."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator, List, Optional

import psycopg
from psycopg.rows import dict_row

from .models import Extraction, Metadata, PageContent, Pages, SourceFile, TOC


class DatabaseManager:
    """Manages PostgreSQL database operations."""

    def __init__(self, connection_string: str):
        self.connection_string = connection_string

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[psycopg.AsyncConnection]:
        """Async context manager for database connections."""
        async with await psycopg.AsyncConnection.connect(
            self.connection_string
        ) as conn:
            yield conn

    async def init_schema(self, schema_path: Optional[Path] = None) -> None:
        """Initialize database schema from SQL file."""
        if schema_path is None:
            # Repo-root db/schema.sql is the single source of truth.
            schema_path = Path(__file__).resolve().parent.parent.parent.parent / "db" / "schema.sql"

        schema_sql = schema_path.read_text()

        async with self.connection() as conn:
            await conn.execute(schema_sql)
            await conn.commit()

    async def insert_book(self, metadata: Metadata, pdf_path: str | None = None) -> int:
        """Insert book and return book_id."""
        async with self.connection() as conn:
            result = await conn.execute(
                """
                INSERT INTO books (title, authors, total_pages, pdf_path)
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (metadata.title, metadata.authors, metadata.num_pages, pdf_path),
            )
            row = await result.fetchone()
            await conn.commit()
            return row[0]

    async def insert_pages(self, book_id: int, pages: Pages) -> None:
        """Bulk insert all pages for a book."""
        async with self.connection() as conn:
            async with conn.cursor() as cur:
                # Use executemany for batch insert
                await cur.executemany(
                    """
                    INSERT INTO pages (book_id, page_number, content, total_lines)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (book_id, page_number) DO UPDATE
                    SET content = EXCLUDED.content, total_lines = EXCLUDED.total_lines
                    """,
                    [
                        (
                            book_id,
                            page.page_number,
                            page.raw_text.replace("\x00", ""),
                            len(page.lines),
                        )
                        for page in pages.pages
                    ],
                )
            await conn.commit()

    async def insert_toc(self, book_id: int, toc: TOC) -> List[int]:
        """
        Insert TOC entries and return list of toc_ids.

        Handles parent_id relationships using a two-pass approach.
        """
        async with self.connection() as conn:
            toc_ids: List[int] = []

            # First pass: insert all entries without parent_id
            for entry in toc.entries:
                result = await conn.execute(
                    """
                    INSERT INTO toc (book_id, level, title, page_number, parent_id)
                    VALUES (%s, %s, %s, %s, NULL)
                    RETURNING id
                    """,
                    (book_id, entry.level, entry.title, entry.page_number),
                )
                row = await result.fetchone()
                toc_ids.append(row[0])

            # Second pass: update parent_id references
            for i, entry in enumerate(toc.entries):
                if entry.parent_index is not None:
                    parent_db_id = toc_ids[entry.parent_index]
                    await conn.execute(
                        """
                        UPDATE toc SET parent_id = %s WHERE id = %s
                        """,
                        (parent_db_id, toc_ids[i]),
                    )

            await conn.commit()
            return toc_ids

    async def insert_extractions(
        self, book_id: int, extractions: List[Extraction]
    ) -> None:
        """Bulk insert extraction results."""
        async with self.connection() as conn:
            async with conn.cursor() as cur:
                await cur.executemany(
                    """
                    INSERT INTO extractions
                    (book_id, heading, content, level, page_start, page_end, line_start, line_end)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    [
                        (
                            book_id,
                            ext.heading.replace("\x00", ""),
                            ext.content.replace("\x00", ""),
                            ext.level,
                            ext.page_start,
                            ext.page_end,
                            ext.line_start,
                            ext.line_end,
                        )
                        for ext in extractions
                    ],
                )
            await conn.commit()

    async def book_exists(self, title: str) -> Optional[int]:
        """Check if book already processed, return book_id if exists."""
        async with self.connection() as conn:
            result = await conn.execute(
                "SELECT id FROM books WHERE title = %s", (title,)
            )
            row = await result.fetchone()
            return row[0] if row else None

    async def delete_book(self, book_id: int) -> None:
        """Delete book and all related data (cascades)."""
        async with self.connection() as conn:
            await conn.execute("DELETE FROM books WHERE id = %s", (book_id,))
            await conn.commit()

    async def get_extractions(self, book_id: int) -> List[dict]:
        """Get all extractions for a book."""
        async with self.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT heading, content, level, page_start, page_end, line_start, line_end
                    FROM extractions
                    WHERE book_id = %s
                    ORDER BY page_start, line_start
                    """,
                    (book_id,),
                )
                return await cur.fetchall()

    # ── Source file (manifest) operations ─────────────────────────────

    async def upsert_source_file(self, sf: SourceFile) -> tuple[int, str]:
        """Upsert a source file by content hash.

        Returns (id, action), where action is 'inserted', 'updated', or
        'unchanged'. Does not touch segmentation_status / book_id — those
        belong to the processing flow, not the scanner.
        """
        async with self.connection() as conn:
            result = await conn.execute(
                """
                SELECT id, path, file_size, file_name, normalized_name
                FROM source_files WHERE file_hash = %s
                """,
                (sf.file_hash,),
            )
            row = await result.fetchone()

            if row is None:
                result = await conn.execute(
                    """
                    INSERT INTO source_files
                        (file_hash, path, file_size, file_name, normalized_name)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (sf.file_hash, sf.path, sf.file_size, sf.file_name, sf.normalized_name),
                )
                new_row = await result.fetchone()
                await conn.commit()
                return new_row[0], "inserted"

            existing_id, existing_path, existing_size, existing_name, existing_norm = row

            if (
                existing_path == sf.path
                and existing_size == sf.file_size
                and existing_name == sf.file_name
                and existing_norm == sf.normalized_name
            ):
                return existing_id, "unchanged"

            await conn.execute(
                """
                UPDATE source_files
                SET path = %s, file_size = %s, file_name = %s, normalized_name = %s
                WHERE id = %s
                """,
                (sf.path, sf.file_size, sf.file_name, sf.normalized_name, existing_id),
            )
            await conn.commit()
            return existing_id, "updated"

    async def get_pending_source_files(self) -> List[SourceFile]:
        """All source files with segmentation_status = 'pending', oldest first."""
        async with self.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT * FROM source_files
                    WHERE segmentation_status = 'pending'
                    ORDER BY discovered_at
                    """
                )
                rows = await cur.fetchall()
        return [SourceFile(**row) for row in rows]

    async def mark_source_file_processing(self, source_file_id: int) -> None:
        async with self.connection() as conn:
            await conn.execute(
                "UPDATE source_files SET segmentation_status = 'processing' WHERE id = %s",
                (source_file_id,),
            )
            await conn.commit()

    async def mark_source_file_processed(
        self, source_file_id: int, book_id: int
    ) -> None:
        async with self.connection() as conn:
            await conn.execute(
                """
                UPDATE source_files
                SET segmentation_status = 'processed',
                    book_id = %s,
                    segmented_at = NOW(),
                    segmentation_error = NULL
                WHERE id = %s
                """,
                (book_id, source_file_id),
            )
            await conn.commit()

    async def mark_source_file_failed(
        self, source_file_id: int, error: str
    ) -> None:
        async with self.connection() as conn:
            await conn.execute(
                """
                UPDATE source_files
                SET segmentation_status = 'failed',
                    segmentation_error = %s,
                    last_segmentation_error_at = NOW()
                WHERE id = %s
                """,
                (error, source_file_id),
            )
            await conn.commit()

    async def get_library_summary(self) -> dict:
        """Counts of source files grouped by segmentation_status, plus 'total'."""
        async with self.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT segmentation_status, COUNT(*) AS count
                    FROM source_files
                    GROUP BY segmentation_status
                    """
                )
                rows = await cur.fetchall()
        summary = {row["segmentation_status"]: row["count"] for row in rows}
        summary["total"] = sum(summary.values())
        return summary
