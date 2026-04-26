"""File-system operations for the source file library (crawler-data/).

Pure functions that walk the data directory, compute SHA-256 hashes, and
build SourceFile records. Database persistence lives in database.py.
"""

import hashlib
import re
from pathlib import Path
from typing import Iterator

from .models import SourceFile

CHUNK_SIZE = 1024 * 1024  # 1 MB — streaming hash for large PDFs


def compute_file_hash(path: Path) -> str:
    """SHA-256 hex digest of a file, streamed in chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK_SIZE):
            h.update(chunk)
    return h.hexdigest()


def normalize_name(file_name: str) -> str:
    """Slugify a filename: drop extension, collapse non-alphanumerics to hyphens, lowercase."""
    stem = Path(file_name).stem
    return re.sub(r"[^a-zA-Z0-9]+", "-", stem).strip("-").lower()


def iter_pdf_paths(data_dir: Path) -> Iterator[Path]:
    """Yield every .pdf under data_dir (recursive, sorted for deterministic order)."""
    if not data_dir.is_dir():
        return
    yield from sorted(data_dir.rglob("*.pdf"))


def build_source_file(path: Path, data_dir: Path) -> SourceFile:
    """Compute hash + metadata for a PDF and return an unsaved SourceFile."""
    return SourceFile(
        file_hash=compute_file_hash(path),
        path=str(path.relative_to(data_dir)),
        file_size=path.stat().st_size,
        file_name=path.name,
        normalized_name=normalize_name(path.name),
    )
