# SPDX-License-Identifier: AGPL-3.0-or-later
"""Previews of Immich in JPEG XL, which Immich 4 suggests (D-342)."""

import io

import pytest
from PIL import Image
from test_regions import LEFT_HALF, is_red, two_colors

from steward.images import UnreadableImage, crop, turned


def jpeg_xl(orientation: int | None = None) -> bytes:
    """Red on the left, blue on the right, in JPEG XL."""
    exif = Image.Exif()
    if orientation:
        exif[0x0112] = orientation
    out = io.BytesIO()
    with Image.open(io.BytesIO(two_colors())) as image:
        image.convert("RGB").save(out, "JXL", exif=exif.tobytes() if orientation else None)
    return out.getvalue()


def test_a_part_is_cut_and_the_photo_turned() -> None:
    assert is_red(crop(jpeg_xl(), LEFT_HALF))
    with Image.open(io.BytesIO(turned(jpeg_xl(), 90))) as image:
        assert (image.format, image.size) == ("JPEG", (200, 400))


def test_the_orientation_in_its_exif_is_not_applied() -> None:
    # The decoder gives the photo upright already: 6 would turn it once more.
    with Image.open(io.BytesIO(turned(jpeg_xl(orientation=6), 0))) as image:
        assert image.size == (400, 200)


@pytest.mark.parametrize("keep", [2, 12, 100, -20])
def test_a_broken_file_is_unreadable(keep: int) -> None:
    with pytest.raises(UnreadableImage):
        turned(jpeg_xl()[:keep], 0)
