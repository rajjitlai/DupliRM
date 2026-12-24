"""Multi-stage duplicate detection and copy-suffix filename heuristics."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

COPY_SUFFIX_RE = re.compile(r"^(?P<base>.+?)\s*\((?P<num>[1-9]\d*)\)$")
PARTIAL_BYTES = 65_536
CHUNK_BYTES = 1_048_576


@dataclass(frozen=True)
class DuplicateGroup:
    """Confirmed exact-content duplicates with one chosen original."""

    digest: str
    size: int
    keep: Path
    duplicates: tuple[Path, ...]


@dataclass(frozen=True)
class NameConflict:
    """A copy-suffixed filename whose content differs from its base file."""

    base_file: Path
    copy_file: Path


@dataclass(frozen=True)
class ScanResult:
    """Aggregated duplicate groups, name-only conflicts, and unreadable files."""

    groups: tuple[DuplicateGroup, ...]
    conflicts: tuple[NameConflict, ...]
    errors: tuple[tuple[Path, str], ...]


def parse_copy_name(path: Path) -> tuple[str, int] | None:
    """Return ``(base_stem, copy_number)`` if filename ends with ``(n)``."""
    match = COPY_SUFFIX_RE.match(path.stem)
    if not match:
        return None
    return match.group("base"), int(match.group("num"))


def _original_sort_key(path: Path) -> tuple[int, int, int, str]:
    parsed = parse_copy_name(path)
    is_copy = 1 if parsed is not None else 0
    copy_num = parsed[1] if parsed is not None else 0
    return (is_copy, copy_num, len(str(path)), str(path).lower())


def compute_partial_hash(path: Path, size: int) -> str:
    """Compute BLAKE2b digest of the first and last 64 KB of a file."""
    hasher = hashlib.blake2b(digest_size=32)
    with path.open("rb") as handle:
        head = handle.read(PARTIAL_BYTES)
        hasher.update(head)
        if size > PARTIAL_BYTES:
            tail_start = max(PARTIAL_BYTES, size - PARTIAL_BYTES)
            handle.seek(tail_start)
            hasher.update(handle.read(PARTIAL_BYTES))
    return hasher.hexdigest()


def compute_full_hash(path: Path) -> str:
    """Compute streaming BLAKE2b digest of the entire file."""
    hasher = hashlib.blake2b(digest_size=32)
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_BYTES):
            hasher.update(chunk)
    return hasher.hexdigest()


def _group_by_size(
    files: Iterable[Path], errors: list[tuple[Path, str]]
) -> dict[int, list[Path]]:
    by_size: dict[int, list[Path]] = defaultdict(list)
    for path in files:
        try:
            size = path.stat().st_size
        except OSError as exc:
            errors.append((path, str(exc)))
            continue
        by_size[size].append(path)
    return by_size


def _group_by_hash(
    paths: list[Path],
    hash_fn,
    errors: list[tuple[Path, str]],
) -> dict[str, list[Path]]:
    grouped: dict[str, list[Path]] = defaultdict(list)
    for path in paths:
        try:
            digest = hash_fn(path)
        except OSError as exc:
            errors.append((path, str(exc)))
            continue
        grouped[digest].append(path)
    return grouped


def find_name_conflicts(
    files: Iterable[Path],
    confirmed_duplicates: set[Path],
) -> list[NameConflict]:
    """Flag copy-suffixed files whose base sibling exists but differs in content."""
    existing = {p.resolve() for p in files}
    conflicts: list[NameConflict] = []
    for path in existing:
        if path in confirmed_duplicates:
            continue
        parsed = parse_copy_name(path)
        if parsed is None:
            continue
        base_stem, _ = parsed
        candidate = path.with_name(f"{base_stem}{path.suffix}")
        if candidate in existing and candidate != path:
            conflicts.append(NameConflict(base_file=candidate, copy_file=path))
    return sorted(conflicts, key=lambda c: str(c.copy_file).lower())


def find_duplicates(files: Iterable[Path]) -> ScanResult:
    """Run size -> partial hash -> full hash pipeline and detect name conflicts."""
    file_list = list(files)
    errors: list[tuple[Path, str]] = []
    by_size = _group_by_size(file_list, errors)

    groups: list[DuplicateGroup] = []
    confirmed_dups: set[Path] = set()

    for size, candidates in sorted(by_size.items()):
        if len(candidates) < 2:
            continue
        by_partial = _group_by_hash(
            candidates,
            lambda p, s=size: compute_partial_hash(p, s),
            errors,
        )
        for partial_group in by_partial.values():
            if len(partial_group) < 2:
                continue
            by_full = _group_by_hash(partial_group, compute_full_hash, errors)
            for digest, exact_group in by_full.items():
                if len(exact_group) < 2:
                    continue
                ordered = sorted(exact_group, key=_original_sort_key)
                keep, dups = ordered[0], tuple(ordered[1:])
                confirmed_dups.update(dups)
                groups.append(
                    DuplicateGroup(digest=digest, size=size, keep=keep, duplicates=dups)
                )

    conflicts = find_name_conflicts(file_list, confirmed_dups)
    return ScanResult(
        groups=tuple(groups),
        conflicts=tuple(conflicts),
        errors=tuple(errors),
    )
