"""Unit tests for duplirm.matcher."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from duplirm.matcher import (
    PARTIAL_BYTES,
    find_duplicates,
    parse_copy_name,
)


class ParseCopyNameTests(unittest.TestCase):
    def test_detects_copy_suffix(self) -> None:
        self.assertEqual(parse_copy_name(Path("photo (1).jpg")), ("photo", 1))
        self.assertEqual(parse_copy_name(Path("video(12).mp4")), ("video", 12))

    def test_ignores_non_copy_names(self) -> None:
        self.assertIsNone(parse_copy_name(Path("photo.jpg")))
        self.assertIsNone(parse_copy_name(Path("clip (1080p).mp4")))
        self.assertIsNone(parse_copy_name(Path("file (0).txt")))


class FindDuplicatesTests(unittest.TestCase):
    def test_groups_exact_duplicates_and_keeps_original(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "photo.jpg"
            copy_one = root / "photo (1).jpg"
            copy_two = root / "photo (2).jpg"
            unique = root / "other.jpg"

            original.write_bytes(b"same-image-bytes")
            copy_one.write_bytes(b"same-image-bytes")
            copy_two.write_bytes(b"same-image-bytes")
            unique.write_bytes(b"different-bytes!!")

            result = find_duplicates([copy_two, copy_one, original, unique])

            self.assertEqual(len(result.groups), 1)
            group = result.groups[0]
            self.assertEqual(group.keep, original)
            self.assertEqual(set(group.duplicates), {copy_one, copy_two})
            self.assertEqual(result.conflicts, ())
            self.assertEqual(result.errors, ())

    def test_flags_name_conflict_when_contents_differ(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "doc.pdf"
            copy = root / "doc (1).pdf"

            base.write_bytes(b"version-1")
            copy.write_bytes(b"version-2-different")

            result = find_duplicates([base, copy])

            self.assertEqual(result.groups, ())
            self.assertEqual(len(result.conflicts), 1)
            self.assertEqual(result.conflicts[0].base_file, base.resolve())
            self.assertEqual(result.conflicts[0].copy_file, copy.resolve())

    def test_distinguishes_large_files_differing_only_in_middle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            head = b"A" * PARTIAL_BYTES
            tail = b"Z" * PARTIAL_BYTES
            file_a = root / "a.bin"
            file_b = root / "b.bin"

            file_a.write_bytes(head + b"1111" + tail)
            file_b.write_bytes(head + b"2222" + tail)

            result = find_duplicates([file_a, file_b])
            self.assertEqual(result.groups, ())


if __name__ == "__main__":
    unittest.main()
