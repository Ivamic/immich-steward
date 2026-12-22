# SPDX-License-Identifier: AGPL-3.0-or-later
"""What every module shares: reading the photo, and no NaN in what the model gave."""

import io
import math
import struct
from typing import Any

import pillow_jxl  # noqa: F401  (writes JPEG XL)
import pytest
from PIL import Image

from steward_worker.modules import Candidate
from steward_worker.modules.base import (
    Embedding,
    NotFinite,
    Objects,
    Orientation,
    PairMatch,
    PermanentError,
    read_rgb,
    require_finite,
)


def photo(format_: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 30, 30)).save(out, format_)
    return out.getvalue()


@pytest.mark.parametrize("format_", ["JPEG", "WEBP", "PNG", "JXL"])
def test_reads_what_immich_makes(format_: str) -> None:
    image = read_rgb(photo(format_))
    assert (image.mode, image.size) == ("RGB", (64, 48))
    red, green, _ = image.getpixel((32, 24))
    assert red > 180 and green < 60


@pytest.mark.parametrize(
    "content",
    [b"", b"no image", photo("JXL")[:20], photo("JXL")[:-5], photo("JPEG")[:30], photo("BMP")],
    ids=["empty", "text", "jxl-start", "jxl-cut", "jpeg-start", "other-format"],
)
def test_a_photo_that_cannot_be_read_is_not_tried_again(content: bytes) -> None:
    with pytest.raises(PermanentError, match="cannot read the image"):
        read_rgb(content)


def outputs(x: float) -> list[Any]:
    return [
        [Candidate(1.0, 2.0, 0.5, radius_m=x)],
        [Candidate(1.0, 2.0, 0.5, evidence={"points": [{"distance": x}]})],
        Embedding(struct.pack("<3e", 0.5, x, 0.25), 3),
        Orientation((x, 0.0, 0.0, 0.0)),
        Objects({"person": {"count": 1, "cover": x}}, [], b""),
        Objects({}, [{"class": 0, "confidence": 0.5, "box": [0.0, x, 1.0, 1.0]}], b""),
        {"other": PairMatch(1, 1, [(0.0, 0.0, x, 0.0)])},
    ]


@pytest.mark.parametrize("number", [math.nan, math.inf, -math.inf])
def test_no_nan_in_a_result(number: float) -> None:
    for output in outputs(number):
        with pytest.raises(NotFinite):
            require_finite(output)


def test_numbers_pass() -> None:
    for output in outputs(0.5):
        require_finite(output)
    require_finite([Candidate(1.0, 2.0, 0.5)])
