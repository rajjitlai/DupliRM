"""Unit tests for duplirm.perceptual and Recycle Bin actions."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from duplirm.actions import recycle_duplicates, recycle_paths
from duplirm.matcher import find_duplicates
from duplirm.perceptual import (
    compute_dhash,
    find_similar_images,
    hamming_distance,
    is_pillow_available,
)


class PerceptualTests(unittest.TestCase):
    def test_hamming_distance(self) -> None:
        self.assertEqual(hamming_distance(0b1010, 0b1010), 0)
        self.assertEqual(hamming_distance(0b1010, 0b1111), 2)

    @unittest.skipUnless(is_pillow_available(), "Pillow is not installed")
    def test_detects_resized_similar_images(self) -> None:
        from PIL import Image, ImageDraw

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            orig = root / "banner.png"
            resized = root / "banner (1).png"
            other = root / "other.png"

            img = Image.new("RGB", (200, 100), color=(20, 40, 80))
            draw = ImageDraw.Draw(img)
            draw.rectangle((0, 0, 100, 100), fill=(240, 200, 40))
            img.save(orig)
            img.resize((100, 50)).save(resized)

            diff_img = Image.new("RGB", (200, 100), color=(220, 220, 220))
            diff_draw = ImageDraw.Draw(diff_img)
            diff_draw.rectangle((0, 0, 200, 50), fill=(10, 10, 10))
            diff_img.save(other)

            self.assertLessEqual(
                hamming_distance(compute_dhash(orig), compute_dhash(resized)), 6
            )

            groups, errors = find_similar_images([resized, orig, other], threshold=6)
            self.assertEqual(errors, ())
            self.assertEqual(len(groups), 1)
            self.assertEqual(groups[0].keep, orig)
            self.assertEqual(groups[0].duplicates, (resized,))


class RecycleBinTests(unittest.TestCase):
    def test_recycle_paths_and_duplicates_delegate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            orig = root / "a.bin"
            dup = root / "a (1).bin"
            orig.write_bytes(b"same")
            dup.write_bytes(b"same")

            result = find_duplicates([orig, dup])
            with patch("duplirm.actions.send_to_recycle_bin") as mock_send:
                recycled = recycle_duplicates(result)
                self.assertEqual(recycled, [dup.resolve()])
                mock_send.assert_called_once_with(dup.resolve())

            with patch("duplirm.actions.send_to_recycle_bin") as mock_send_2:
                out = recycle_paths([orig])
                self.assertEqual(out, [orig])
                mock_send_2.assert_called_once_with(orig)


if __name__ == "__main__":
    unittest.main()
