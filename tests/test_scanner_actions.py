"""Unit tests for duplirm.scanner, duplirm.actions, and duplirm.cli."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from duplirm.actions import (
    delete_duplicates,
    format_bytes,
    format_report,
    quarantine_duplicates,
)
from duplirm.cli import main
from duplirm.matcher import find_duplicates
from duplirm.scanner import normalize_extensions, scan_sources


class ScannerTests(unittest.TestCase):
    def test_normalize_extensions(self) -> None:
        self.assertEqual(
            normalize_extensions(["JPG", ".png", " "]),
            frozenset({".jpg", ".png"}),
        )
        self.assertIsNone(normalize_extensions([]))

    def test_scan_sources_filters_and_excludes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.jpg").write_bytes(b"1")
            (root / "b.txt").write_bytes(b"2")
            sub = root / "sub"
            sub.mkdir()
            (sub / "c.jpg").write_bytes(b"3")
            ignored = root / ".git"
            ignored.mkdir()
            (ignored / "d.jpg").write_bytes(b"4")

            recursive = scan_sources([root], recursive=True, extensions=["jpg"])
            self.assertEqual(
                {p.name for p in recursive},
                {"a.jpg", "c.jpg"},
            )

            non_recursive = scan_sources([root], recursive=False, extensions=[".jpg"])
            self.assertEqual({p.name for p in non_recursive}, {"a.jpg"})

    def test_scan_sources_missing_path_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            scan_sources([Path("D:/does_not_exist_duplirm_test")])


class ActionsAndCliTests(unittest.TestCase):
    def test_format_bytes(self) -> None:
        self.assertEqual(format_bytes(512), "512 B")
        self.assertEqual(format_bytes(2048), "2.00 KB")

    def test_quarantine_and_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            trash = Path(tmp) / "trash"
            root.mkdir()
            orig = root / "pic.png"
            dup = root / "pic (1).png"
            orig.write_bytes(b"payload")
            dup.write_bytes(b"payload")

            result = find_duplicates([orig, dup])
            report = format_report(result, dry_run=True)
            self.assertIn("[DRY-RUN]", report)
            self.assertIn("KEEP:", report)
            self.assertIn("DUP:", report)

            moved = quarantine_duplicates(result, trash)
            self.assertEqual(len(moved), 1)
            self.assertTrue(orig.exists())
            self.assertFalse(dup.exists())
            self.assertTrue(moved[0][1].exists())

    def test_cli_dry_run_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            orig = root / "clip.mp4"
            dup = root / "clip (1).mp4"
            orig.write_bytes(b"video-data")
            dup.write_bytes(b"video-data")

            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main([str(root)])
            self.assertEqual(code, 0)
            self.assertTrue(dup.exists())
            self.assertIn("[DRY-RUN]", buf.getvalue())

            buf_del = io.StringIO()
            with redirect_stdout(buf_del):
                code_del = main([str(root), "--delete", "--yes"])
            self.assertEqual(code_del, 0)
            self.assertTrue(orig.exists())
            self.assertFalse(dup.exists())

    def test_delete_duplicates_direct(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            orig = root / "a.dat"
            dup = root / "a (1).dat"
            orig.write_bytes(b"xyz")
            dup.write_bytes(b"xyz")
            result = find_duplicates([orig, dup])
            deleted = delete_duplicates(result)
            self.assertEqual(deleted, [dup.resolve()])
            self.assertTrue(orig.exists())
            self.assertFalse(dup.exists())


if __name__ == "__main__":
    unittest.main()
