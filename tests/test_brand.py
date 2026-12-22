"""Tests for the bundled Home Assistant brand assets."""

from __future__ import annotations

import struct
import unittest
from pathlib import Path

BRAND_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "unipolmove" / "brand"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _read_png_ihdr(path: Path) -> tuple[int, int, int]:
    """Return (width, height, color_type) from a PNG file header."""
    raw = path.read_bytes()
    if not raw.startswith(PNG_MAGIC):
        raise AssertionError(f"{path.name} is not a valid PNG file")
    if raw[12:16] != b"IHDR":
        raise AssertionError(f"{path.name} is missing an IHDR chunk")
    width, height, _bit_depth, color_type = struct.unpack(">IIBB", raw[16:26])
    return width, height, color_type


class BrandAssetTests(unittest.TestCase):
    """Validate bundled icon sizes and PNG color format for HA and HACS."""

    def test_brand_icons_exist_and_match_spec(self) -> None:
        expected = {
            "icon.png": (256, 256),
            "icon@2x.png": (512, 512),
        }
        for filename, expected_size in expected.items():
            path = BRAND_DIR / filename
            self.assertTrue(path.is_file(), f"Missing brand asset: {path}")
            width, height, color_type = _read_png_ihdr(path)
            self.assertEqual((width, height), expected_size, f"Unexpected size for {filename}")
            # Color type 6 is RGBA (truecolor with alpha transparency).
            self.assertEqual(color_type, 6, f"{filename} must be RGBA PNG (color type 6)")


if __name__ == "__main__":
    unittest.main()
