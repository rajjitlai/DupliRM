"""Perceptual image hashing (dHash) using Pillow for near-duplicate detection."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from duplirm.matcher import _original_sort_key

IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
)


@dataclass(frozen=True)
class SimilarImageGroup:
    """Visually similar images grouped by perceptual dHash distance."""

    keep: Path
    duplicates: tuple[Path, ...]
    max_distance: int


def is_pillow_available() -> bool:
    """Return True when Pillow can be imported for perceptual hashing."""
    try:
        import PIL.Image  # noqa: F401
    except ImportError:
        return False
    return True


def compute_dhash(path: Path, hash_size: int = 8) -> int:
    """Compute a 64-bit difference hash (dHash) for an image file."""
    from PIL import Image

    resample = getattr(Image, "Resampling", Image).LANCZOS
    with Image.open(path) as img:
        grayscale = img.convert("L").resize((hash_size + 1, hash_size), resample)
        if hasattr(grayscale, "get_flattened_data"):
            pixels = list(grayscale.get_flattened_data())
        else:
            pixels = list(grayscale.getdata())

    width = hash_size + 1
    digest = 0
    for row in range(hash_size):
        offset = row * width
        for col in range(hash_size):
            digest = (digest << 1) | int(pixels[offset + col] > pixels[offset + col + 1])
    return digest


def hamming_distance(left: int, right: int) -> int:
    """Return the bit difference count between two perceptual hashes."""
    return (left ^ right).bit_count()


def _cluster_hashes(
    entries: list[tuple[Path, int]],
    threshold: int,
) -> list[tuple[list[Path], int]]:
    visited = [False] * len(entries)
    clusters: list[tuple[list[Path], int]] = []

    for idx, (seed_path, seed_hash) in enumerate(entries):
        if visited[idx]:
            continue
        visited[idx] = True
        members = [seed_path]
        max_dist = 0
        for other_idx in range(idx + 1, len(entries)):
            if visited[other_idx]:
                continue
            other_path, other_hash = entries[other_idx]
            dist = hamming_distance(seed_hash, other_hash)
            if dist <= threshold:
                visited[other_idx] = True
                members.append(other_path)
                max_dist = max(max_dist, dist)
        if len(members) >= 2:
            clusters.append((members, max_dist))
    return clusters


def find_similar_images(
    files: Iterable[Path],
    exclude: set[Path] | None = None,
    threshold: int = 6,
) -> tuple[tuple[SimilarImageGroup, ...], tuple[tuple[Path, str], ...]]:
    """Find visually similar images not already removed as exact duplicates."""
    if not is_pillow_available():
        return (), ()

    skip = exclude or set()
    entries: list[tuple[Path, int]] = []
    errors: list[tuple[Path, str]] = []

    for path in files:
        if path in skip or path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        try:
            entries.append((path, compute_dhash(path)))
        except (OSError, ValueError) as exc:
            errors.append((path, str(exc)))

    groups: list[SimilarImageGroup] = []
    for members, max_dist in _cluster_hashes(entries, threshold):
        ordered = sorted(members, key=_original_sort_key)
        groups.append(
            SimilarImageGroup(
                keep=ordered[0],
                duplicates=tuple(ordered[1:]),
                max_distance=max_dist,
            )
        )
    return tuple(groups), tuple(errors)
