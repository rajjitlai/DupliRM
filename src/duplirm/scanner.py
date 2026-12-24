"""Recursive file discovery and filtering for dynamic source paths."""

from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path

DEFAULT_EXCLUDES: frozenset[str] = frozenset(
    {".git", ".hg", ".svn", "__pycache__", "node_modules", ".duplirm_trash"}
)


def normalize_extensions(extensions: Iterable[str] | None) -> frozenset[str] | None:
    """Normalize extension strings to lowercase with a leading dot."""
    if not extensions:
        return None
    normalized: set[str] = set()
    for ext in extensions:
        cleaned = ext.strip().lower()
        if not cleaned:
            continue
        normalized.add(cleaned if cleaned.startswith(".") else f".{cleaned}")
    return frozenset(normalized) if normalized else None


def _matches_extension(path: Path, extensions: frozenset[str] | None) -> bool:
    if extensions is None:
        return True
    return path.suffix.lower() in extensions


def _iter_source(
    source: Path,
    recursive: bool,
    excludes: frozenset[str],
    extensions: frozenset[str] | None,
) -> Iterable[Path]:
    if not recursive:
        with os.scandir(source) as entries:
            for entry in entries:
                if entry.is_file(follow_symlinks=False):
                    path = Path(entry.path)
                    if _matches_extension(path, extensions):
                        yield path
        return

    for root, dirs, files in os.walk(source, followlinks=False):
        dirs[:] = [d for d in dirs if d not in excludes]
        root_path = Path(root)
        for filename in files:
            path = root_path / filename
            if _matches_extension(path, extensions):
                yield path


def scan_sources(
    sources: Iterable[Path],
    recursive: bool = True,
    extensions: Iterable[str] | None = None,
    excludes: Iterable[str] | None = None,
) -> list[Path]:
    """Collect unique, existing files across one or more source directories."""
    ext_filter = normalize_extensions(extensions)
    exclude_set = DEFAULT_EXCLUDES | frozenset(excludes or ())
    seen: set[Path] = set()
    results: list[Path] = []

    for source in sources:
        resolved = source.resolve()
        if not resolved.exists():
            raise FileNotFoundError(f"Source path does not exist: {source}")
        if resolved.is_file():
            if _matches_extension(resolved, ext_filter) and resolved not in seen:
                seen.add(resolved)
                results.append(resolved)
            continue
        for file_path in _iter_source(resolved, recursive, exclude_set, ext_filter):
            canonical = file_path.resolve()
            if canonical not in seen:
                seen.add(canonical)
                results.append(canonical)

    return sorted(results)
