# SPDX-License-Identifier: AGPL-3.0-or-later
"""Matching details: do two photos show the same scene, point by point.

"Similar photos" (MegaLoc) compares the overall look, and two streets of one town may look alike.
This module looks closer: ALIKED (BSD-3-Clause) finds up to two thousand distinctive points in
each photo, LightGlue (Apache-2.0) pairs them up, and `geometry_inliers` keeps the pairs that fit
one geometry, as points of one rigid scene seen from two places do. A hundred such pairs hardly
happen by chance; a dozen happen between any two photos.

It does not suggest places by itself: the core asks it about a photo and the candidates of
another module, and marks the candidates it confirms.

Needs the extras `details` and `cpu` or `cuda`. On first use the weights (~50 MB) are downloaded
from GitHub into the cache of PyTorch (TORCH_HOME) and checked against their SHA-256.
"""

import contextlib
import gc
import hashlib
import io
import logging
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

from steward_worker.cache import FeatureCache, digest
from steward_worker.modules.base import IMAGE_FORMATS, Deferred, PairMatch, PermanentError
from steward_worker.modules.geoclip import ModuleOptions, resolve_device

log = logging.getLogger(__name__)

# File name in the cache of PyTorch (the names the model code looks for) -> pinned address, SHA-256.
WEIGHTS = {
    "aliked-n16.pth": (
        "https://github.com/Shiaoming/ALIKED/raw/683d7c65197395c0b3f01ebe76e1084a27e73a65/models/aliked-n16.pth",
        "5be8704840ed662d9d8c561bf7279c222092674e7eb05fd0feab94899e9d82f2",
    ),
    "aliked_lightglue_v0-1_arxiv.pth": (
        "https://github.com/cvg/LightGlue/releases/download/v0.1_arxiv/aliked_lightglue.pth",
        "d975e965b105311a6143194852297dff4f02aea5cc2e10cecfed966ca0e22503",
    ),
}
# The longer side the photos are compared at, and the points taken from each: the values the
# thresholds of the core were measured with.
SIDE = 1024
MAX_KEYPOINTS = 2048
# Matched pairs returned for drawing; the count is returned in full.
MAX_LINES = 80
# What the points were counted with, for the cache: the weights of ALIKED.
ALIKED_TAG = WEIGHTS["aliked-n16.pth"][1][:16]
# Masks (D-248): grown by this many pixels of the copy SIDE long; fewer points than this left on
# a photo outside its mask match nothing.
MASK_GROW = 6
MIN_POINTS = 8


def read(image: bytes) -> Any:
    """A photo as a PIL image in RGB."""
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(image), formats=IMAGE_FORMATS) as opened:
            return opened.convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise PermanentError(f"cannot read the image: {exc}") from exc


class Picture:
    """An image to compare: the digest of its bytes, and how to read it, read only when the cache
    has not got what is needed. `variant` tells apart images made from the same bytes (the views
    of a panorama)."""

    def __init__(self, source: str, make: Callable[[], Any], variant: str = "") -> None:
        self.source = source
        self.variant = variant
        self._make = make
        self._rgb: Any = None
        self._ahead: Future[Any] | None = None

    def read_ahead(self, pool: ThreadPoolExecutor, timed: Callable[[str], Any]) -> None:
        """Starts reading the image in the pool, while the GPU works on other images."""

        def make() -> Any:
            with timed("read"):
                return self._make()

        self._ahead = pool.submit(make)

    @property
    def read_ahead_started(self) -> bool:
        return self._ahead is not None

    @classmethod
    def of(cls, image: "bytes | Deferred") -> "Picture":
        if isinstance(image, Deferred):
            # Fetched only when the cache lacks what is needed (D-266).
            return cls(image.source, lambda: read(image.fetch()))
        return cls(digest(image), lambda: read(image))

    @property
    def rgb(self) -> Any:
        """The image as a PIL image in RGB; PermanentError when it cannot be read."""
        if self._rgb is None:
            self._rgb = self._ahead.result() if self._ahead is not None else self._make()
        return self._rgb


def keep_points(features: dict[str, Any], mask: Any) -> dict[str, Any]:
    """The features without the points that lie in the mask (in the pixels of the features'
    image): every per-point tensor cut alike."""
    import torch

    points = features["keypoints"][0]
    n = len(points)
    h, w = mask.shape
    x = points[:, 0].round().long().clamp(0, w - 1).cpu()
    y = points[:, 1].round().long().clamp(0, h - 1).cpu()
    keep = ~torch.from_numpy(mask)[y, x]
    kept: dict[str, Any] = {}
    for key, value in features.items():
        per_point = torch.is_tensor(value) and value.dim() >= 2 and value.shape[:2] == (1, n)
        kept[key] = value[:, keep.to(value.device)] if key != "image_size" and per_point else value
    return kept


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class DetailsModule:
    id = "details"
    # Bump when the weights, the size or the geometry check change: the counts stop being
    # comparable.
    version = "1"
    # Photos to compare with may come not fetched yet (`Deferred`, D-266).
    takes_deferred = True

    def __init__(self, options: ModuleOptions) -> None:
        self._options = options
        self._device = resolve_device(options.device)
        self._extractor: Any = None
        self._matcher: Any = None
        # YOLO26-seg for the masks, loaded on the first job that asks for them.
        self._objects: Any = None
        self._cache: FeatureCache | None = options.cache
        # CPU work beside the GPU: reading images ahead and the geometry of the pairs.
        self._pool: ThreadPoolExecutor | None = None

    @staticmethod
    def _weights_dir() -> Path:
        import torch

        return Path(torch.hub.get_dir()) / "checkpoints"

    def weights_cached(self) -> bool:
        return all((self._weights_dir() / name).is_file() for name in WEIGHTS)

    def _ensure_weights(self) -> None:
        import torch

        folder = self._weights_dir()
        folder.mkdir(parents=True, exist_ok=True)
        for name, (url, expected) in WEIGHTS.items():
            path = folder / name
            if path.is_file() and sha256(path) == expected:
                continue
            # Checks the SHA-256 itself and leaves no file behind when it differs.
            torch.hub.download_url_to_file(url, str(path), hash_prefix=expected, progress=False)

    def load(self) -> None:
        import torch

        from steward_worker.modules.aliked_model import ALIKED
        from steward_worker.modules.lightglue_model import LightGlue

        torch.set_num_threads(self._options.threads)
        self._ensure_weights()
        # Both find their weights in the cache by file name and download nothing.
        extractor = ALIKED(max_num_keypoints=MAX_KEYPOINTS)  # type: ignore[no-untyped-call]
        self._extractor = extractor.eval().to(self._device)
        self._matcher = LightGlue(features="aliked").eval().to(self._device)
        log.info(
            "ALIKED and LightGlue loaded on %s with %d threads", self._device, self._options.threads
        )

    def unload(self) -> None:
        self._extractor = None
        self._matcher = None
        if self._pool is not None:
            self._pool.shutdown(wait=True)
            self._pool = None
        if self._objects is not None:
            self._objects.unload()
            self._objects = None
        gc.collect()
        if self._device == "cuda":
            import torch

            torch.cuda.empty_cache()

    def features(self, image: bytes) -> dict[str, Any]:
        """The distinctive points of a photo, in the pixels of its copy SIDE long."""
        return self.features_of(read(image))

    def features_of(self, rgb: Any) -> dict[str, Any]:
        """The distinctive points of an image already read (a PIL image in RGB)."""
        import torch
        import torchvision.transforms.functional as tfm
        from PIL import Image

        assert self._extractor is not None, "load() first"
        scale = SIDE / max(rgb.size)
        size = (max(1, round(rgb.width * scale)), max(1, round(rgb.height * scale)))
        rgb = rgb.resize(size, Image.Resampling.BILINEAR)
        with torch.inference_mode():
            found: dict[str, Any] = self._extractor.extract(tfm.to_tensor(rgb).to(self._device))
        return found

    @contextlib.contextmanager
    def _timed(self, part: str) -> Iterator[None]:
        if self._cache is None:
            yield
            return
        with self._cache.tally.timed(part):
            yield
            if self._device == "cuda":  # the GPU works on after the call returns
                import torch

                torch.cuda.synchronize()

    @contextlib.contextmanager
    def _timed_cpu(self, part: str) -> Iterator[None]:
        """Timing of work in the pool (no GPU to wait for there)."""
        if self._cache is None:
            yield
            return
        with self._cache.tally.timed(part):
            yield

    def _read(self, picture: Picture) -> Any:
        if picture.read_ahead_started:
            with self._timed("waiting for reading"):
                return picture.rgb
        with self._timed("read"):
            return picture.rgb

    def _cpu(self) -> ThreadPoolExecutor:
        if self._pool is None:
            self._pool = ThreadPoolExecutor(
                max_workers=max(1, self._options.threads), thread_name_prefix="details"
            )
        return self._pool

    @staticmethod
    def _points_variant(picture: Picture) -> str:
        tag = f"aliked:{SIDE}:{MAX_KEYPOINTS}:{DetailsModule.version}:{ALIKED_TAG}"
        return f"{picture.variant}|{tag}"

    def points(self, picture: Picture) -> dict[str, Any]:
        """The distinctive points of an image, from the cache when it has them: the very same
        tensors as counted anew."""
        import torch

        variant = self._points_variant(picture)
        kept = self._cache.get("points", picture.source, variant) if self._cache else None
        if kept is not None:
            # A copy: the matcher must not change what the cache keeps.
            return {k: torch.from_numpy(v.copy()).to(self._device) for k, v in kept.items()}
        rgb = self._read(picture)
        with self._timed("points"):
            found = self.features_of(rgb)
        if self._cache is not None and all(torch.is_tensor(v) for v in found.values()):
            arrays = {k: v.detach().cpu().numpy().copy() for k, v in found.items()}
            self._cache.put("points", picture.source, variant, arrays)
        return found

    def _glue(self, first: dict[str, Any], second: dict[str, Any]) -> tuple[Any, Any]:
        """The points paired up by LightGlue, in the pixels of each copy."""
        import torch

        assert self._matcher is not None, "load() first"
        with self._timed("LightGlue"), torch.inference_mode():
            pairs = self._matcher({"image0": first, "image1": second})["matches"][0]
            a = first["keypoints"][0][pairs[:, 0]].cpu().numpy()
            b = second["keypoints"][0][pairs[:, 1]].cpu().numpy()
        return a, b

    def _geometry(self, a: Any, b: Any) -> Any:
        from steward_worker.modules.geometry import geometry_inliers

        with self._timed_cpu("geometry"):
            return geometry_inliers(a, b)

    def match_points(self, first: dict[str, Any], second: dict[str, Any]) -> tuple[Any, Any, Any]:
        """The points paired up, in the pixels of each copy, and which of the pairs fit one
        geometry."""
        a, b = self._glue(first, second)
        return a, b, self._geometry(a, b)

    def match(self, first: dict[str, Any], second: dict[str, Any]) -> PairMatch:
        a, b = self._glue(first, second)
        return self._pair(_size(first), _size(second), a, b, self._geometry(a, b))

    def _match_later(
        self, first: dict[str, Any], second: dict[str, Any], masked: bool | None
    ) -> Future[PairMatch]:
        """LightGlue now, on the GPU; the geometry in the pool, while the GPU goes on with the
        next pair. The same answer as `match`."""
        a, b = self._glue(first, second)
        # Read off the GPU here: the pool thread never touches it (a GPU call from there waits
        # for the GPU, and fails with it).
        size_a, size_b = _size(first), _size(second)

        def finish() -> PairMatch:
            found = self._pair(size_a, size_b, a, b, self._geometry(a, b))
            return found if masked is None else replace(found, masked=masked)

        return self._cpu().submit(finish)

    @staticmethod
    def _pair(
        size_a: tuple[float, float], size_b: tuple[float, float], a: Any, b: Any, agree: Any
    ) -> PairMatch:
        import numpy as np

        wa, ha = size_a
        wb, hb = size_b
        # The points come sorted by their place in the photo: every n-th of the pairs, so that
        # the ones drawn are spread over it and not all from its top edge.
        fitting = np.flatnonzero(agree)
        shown = fitting[
            np.linspace(0, len(fitting) - 1, min(MAX_LINES, len(fitting))).round().astype(int)
        ]
        lines = [
            (float(xa / wa), float(ya / ha), float(xb / wb), float(yb / hb))
            for (xa, ya), (xb, yb) in zip(a[shown], b[shown], strict=True)
        ]
        return PairMatch(matches=len(a), inliers=int(agree.sum()), lines=lines)

    def compare(
        self,
        image: bytes,
        others: Sequence[bytes | Deferred],
        masks: dict[str, Any] | None = None,
    ) -> list[PairMatch | None]:
        """The photo against each of the others; None where the other photo cannot be read or
        had (a `Deferred` one).

        With `masks` ({"groups": [...], "grow": pixels}, D-248) the points on those groups are
        left out of both photos before the matching; a pair where neither photo has any of them
        is matched exactly as without masks."""
        groups = list((masks or {}).get("groups") or [])
        grow = int((masks or {}).get("grow", MASK_GROW))
        first = Picture.of(image)
        pictures = [Picture.of(other) for other in others]
        # The images whose points are not kept are read ahead, beside the GPU.
        for picture in pictures:
            if self._cache is None or not self._cache.has(
                "points", picture.source, self._points_variant(picture)
            ):
                picture.read_ahead(self._cpu(), self._timed_cpu)
        photo = self.points(first)
        photo_kept = self._masked(first, photo, groups, grow) if groups else None
        # The geometry of each pair is counted in the pool while the GPU takes the next one.
        results: list[Future[PairMatch] | PairMatch | None] = []
        for picture in pictures:
            try:
                found = self.points(picture)
                if not groups:
                    results.append(self._match_later(photo, found, None))
                    continue
                other_kept = self._masked(picture, found, groups, grow)
                if photo_kept is None and other_kept is None:
                    results.append(self._match_later(photo, found, False))
                    continue
                one, two = photo_kept or photo, other_kept or found
                if min(len(one["keypoints"][0]), len(two["keypoints"][0])) < MIN_POINTS:
                    # Next to nothing left outside the masks: no sign of one place.
                    results.append(PairMatch(matches=0, inliers=0, masked=True))
                    continue
                results.append(self._match_later(one, two, True))
            except PermanentError:
                results.append(None)
        with self._timed_cpu("waiting for geometry"):
            return [r.result() if isinstance(r, Future) else r for r in results]

    def _masked(
        self, picture: Picture, features: dict[str, Any], groups: list[str], grow: int
    ) -> dict[str, Any] | None:
        """The features without the points on the groups; None when none of them is there."""
        from steward_worker.modules.objects import mask_from

        w, h = (int(v) for v in features["image_size"][0].tolist())
        mask = mask_from(self.labels(picture, (w, h)), groups, grow)
        return keep_points(features, mask) if mask is not None else None

    def labels(self, picture: Picture, size: tuple[int, int]) -> Any:
        """The label map of YOLO at `size`, from the cache when it has it: the map, not a mask,
        so that other groups or another growth need no new run of YOLO."""
        from steward_worker.modules.objects import ObjectsModule, weights_tag

        w, h = size
        variant = f"{picture.variant}|yolo:{w}x{h}:{ObjectsModule.version}:{weights_tag()}"
        kept = self._cache.get("labels", picture.source, variant) if self._cache else None
        if kept is not None:
            return kept["labels"]
        rgb = self._read(picture)
        if self._objects is None:
            self._objects = ObjectsModule(self._options)
        with self._timed("masks"):
            labels = self._objects.labels_of(rgb, size)
        if self._cache is not None:
            self._cache.put("labels", picture.source, variant, {"labels": labels})
        return labels


def _size(features: dict[str, Any]) -> tuple[float, float]:
    """Width and height of the copy the points were found on."""
    width, height = features["image_size"][0].tolist()
    return float(width), float(height)
