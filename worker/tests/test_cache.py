# SPDX-License-Identifier: AGPL-3.0-or-later
"""The cache of what the models found in images (D-258, D-262)."""

import asyncio
import errno
import io
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from test_details import PairStub
from test_runner import FakeCore, StubModule, make_worker

import steward_worker.cache as cache_module
from steward_worker.cache import FORMAT, MB, FeatureCache, digest
from steward_worker.modules import Deferred, ModuleOptions, PairMatch, PermanentError
from steward_worker.modules.details import Picture

POINTS = {
    "keypoints": np.arange(20, dtype=np.float32).reshape(1, 10, 2),
    "descriptors": np.linspace(-1, 1, 1280, dtype=np.float32).reshape(1, 10, 128),
    "image_size": np.array([[1024.0, 768.0]], dtype=np.float32),
}


@pytest.fixture(autouse=True)
def small_disks(monkeypatch: pytest.MonkeyPatch) -> None:
    """The tests use limits of a few MB: below the real minimum of the disk."""
    monkeypatch.setattr(cache_module, "DISK_MIN_MB", 0)


def files(cache: FeatureCache) -> list[str]:
    cache.flush()  # written by a thread of its own
    assert cache.disk is not None
    return sorted(p.name for p in cache.disk.iterdir())


def test_the_same_arrays_come_back_from_memory_and_from_the_disk(tmp_path: Path) -> None:
    cache = FeatureCache(16, 16, tmp_path)
    assert cache.get("points", "a", "v") is None
    cache.put("points", "a", "v", POINTS)
    assert cache.get("points", "a", "v") is POINTS
    # Another variant or another image is another entry.
    assert cache.get("points", "a", "w") is None
    assert cache.get("points", "b", "v") is None

    # After a restart: from the disk, exactly as they were.
    cache.flush()
    again = FeatureCache(16, 16, tmp_path)
    kept = again.get("points", "a", "v")
    assert kept is not None
    for key, value in POINTS.items():
        assert kept[key].dtype == value.dtype
        assert np.array_equal(kept[key], value)
    assert again.tally.found == {"points": [1, 1, 1]}  # from the disk


def test_memory_keeps_the_recently_used_within_its_limit(tmp_path: Path) -> None:
    size = sum(a.nbytes for a in POINTS.values())
    cache = FeatureCache(2.5 * size / 1024 / 1024, 0, None)
    cache.put("points", "a", "", POINTS)
    cache.put("points", "b", "", POINTS)
    cache.get("points", "a", "")  # a used last: b goes first
    cache.put("points", "c", "", POINTS)
    assert cache.get("points", "a", "") is not None
    assert cache.get("points", "b", "") is None
    assert cache.get("points", "c", "") is not None
    assert cache.disk is None


def test_the_disk_keeps_the_recently_used_within_its_limit(tmp_path: Path) -> None:
    probe = FeatureCache(0, 100, tmp_path / "probe")
    probe.put("points", "x", "", POINTS)
    one = (tmp_path / "probe" / FORMAT / files(probe)[0]).stat().st_size

    cache = FeatureCache(0, 2.5 * one / 1024 / 1024, tmp_path / "cache")
    for name in ("a", "b", "c"):
        cache.put("points", name, "", POINTS)
    assert len(files(cache)) == 2
    # Memory is off: everything comes from the disk; the oldest is gone.
    assert cache.get("points", "a", "") is None
    assert cache.get("points", "b", "") is not None
    assert cache.get("points", "c", "") is not None

    # A restart keeps the order and the limit; leftovers of cut writes are removed.
    (cache.disk / "points-x.npz.1.tmp").write_bytes(b"half")  # type: ignore[operator]
    again = FeatureCache(0, 1.5 * one / 1024 / 1024, tmp_path / "cache")
    assert len(files(again)) == 1


def test_a_damaged_file_is_counted_anew(tmp_path: Path) -> None:
    cache = FeatureCache(0, 16, tmp_path)
    cache.put("points", "a", "", POINTS)
    [name] = files(cache)
    (tmp_path / FORMAT / name).write_bytes(b"not a zip")

    again = FeatureCache(0, 16, tmp_path)
    assert again.get("points", "a", "") is None
    assert files(again) == []
    again.put("points", "a", "", POINTS)
    again.flush()
    assert again.get("points", "a", "") is not None


def test_no_disk_when_it_is_off(tmp_path: Path) -> None:
    cache = FeatureCache(16, 0, tmp_path / "cache")
    cache.put("points", "a", "", POINTS)
    assert cache.disk is None
    assert not (tmp_path / "cache").exists()
    assert cache.get("points", "a", "") is not None


def test_a_locked_photo_stays_in_memory_only(tmp_path: Path) -> None:
    cache = FeatureCache(16, 16, tmp_path)
    cache.put("points", "open", "", POINTS)
    with cache.private(["locked", "open"]):
        cache.put("points", "locked", "", POINTS)
        cache.put("labels", "locked", "640x480", {"labels": np.zeros((4, 4), np.uint8)})
        assert cache.get("points", "locked", "") is not None
    assert len(files(cache)) == 1  # only the photo that was open when written

    # A photo locked after it was written: read once more, then off the disk.
    again = FeatureCache(16, 16, tmp_path)
    with again.private(["open"]):
        assert again.get("points", "open", "") is not None
    assert files(again) == []
    assert again.get("points", "open", "") is not None  # still in memory
    # Outside the job, what is computed goes to the disk again.
    again.put("points", "other", "", POINTS)
    assert len(files(again)) == 1


def test_label_maps_are_compressed(tmp_path: Path) -> None:
    cache = FeatureCache(0, 16, tmp_path)
    labels = np.zeros((768, 1024), np.uint8)
    labels[100:300, 200:400] = 1
    cache.put("labels", "a", "1024x768", {"labels": labels})
    [name] = files(cache)
    assert os.path.getsize(tmp_path / FORMAT / name) < labels.nbytes / 20
    kept = FeatureCache(0, 16, tmp_path).get("labels", "a", "1024x768")
    assert kept is not None
    assert np.array_equal(kept["labels"], labels)


# --- The free space on the disk ----------------------------------------------------------------


def test_the_disk_gets_at_most_a_third_of_the_free_space(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cache_module, "DISK_MIN_MB", 4)
    free = {"bytes": 300 * MB}
    cache = FeatureCache(0, 50, tmp_path, free_space=lambda _: free["bytes"])
    assert cache._disk_limit == 50 * MB  # plenty of room: as asked

    free["bytes"] = 30 * MB
    cache = FeatureCache(0, 50, tmp_path, free_space=lambda _: free["bytes"])
    assert cache._disk_limit == 10 * MB  # a third of it
    for name in "abc":
        cache.put("points", name, "", POINTS)
    assert len(files(cache)) == 3

    # The free space shrinks while it runs: looked at again after a minute, the oldest go.
    free["bytes"] = 0
    cache._checked -= cache_module.CHECK_EVERY_S
    cache.put("points", "d", "", POINTS)
    cache.flush()
    assert cache._disk_limit == 0  # a third of what the cache takes is below the minimum
    assert files(cache) == []
    assert cache.get("points", "d", "") is None  # memory is off as well here

    # Space again: the disk is used again.
    free["bytes"] = 300 * MB
    cache._checked -= cache_module.CHECK_EVERY_S
    cache.put("points", "e", "", POINTS)
    assert len(files(cache)) == 1


def test_too_little_free_space_keeps_to_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cache_module, "DISK_MIN_MB", 256)
    cache = FeatureCache(16, 2048, tmp_path, free_space=lambda _: 600 * MB)
    cache.put("points", "a", "", POINTS)
    assert files(cache) == []
    assert cache.get("points", "a", "") is not None


def test_a_full_disk_turns_the_disk_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = FeatureCache(16, 16, tmp_path)
    cache.put("points", "a", "", POINTS)
    assert len(files(cache)) == 1

    def full(*args: Any, **kwargs: Any) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(np, "savez", full)
    cache.put("points", "b", "", POINTS)
    # The cache gives its space back and keeps to memory.
    assert files(cache) == []
    assert cache.get("points", "b", "") is not None
    monkeypatch.undo()
    cache._checked -= cache_module.CHECK_EVERY_S
    cache.put("points", "c", "", POINTS)
    assert files(cache) == []  # until a restart


# --- The worker: the photos of the locked folder are marked for the module's run --------------


class PrivacyProbe(PairStub):
    def __init__(self, cache: FeatureCache) -> None:
        super().__init__()
        self.cache = cache
        self.private: frozenset[str] = frozenset()

    def compare(self, image: bytes, others: Sequence[bytes]) -> list[PairMatch | None]:
        self.private = self.cache._private
        self.cache.tally.count("points", True)
        return super().compare(image, others)


def test_the_worker_tells_the_cache_which_photos_are_locked(tmp_path: Path) -> None:
    cache = FeatureCache(16, 16, tmp_path)
    core, module = FakeCore(locked={"", "b"}), PrivacyProbe(cache)
    core.add_job(others=["a", "b"])
    worker, _ = make_worker(core, module, cache=cache)  # type: ignore[arg-type]

    assert asyncio.run(worker.run_once()) is True

    assert module.private == {digest(b"image-bytes"), digest(b"image-b")}
    assert cache._private == frozenset()  # only for that job


# --- With PyTorch (not in CI): `details` and `street` take their points from the cache --------


class Extractor:
    """ALIKED in place: points that depend on the image, and a count of the calls."""

    def __init__(self) -> None:
        self.calls = 0

    def extract(self, image: Any) -> dict[str, Any]:
        import torch

        self.calls += 1
        h, w = image.shape[-2:]
        seed = int(image.mean().item() * 1e6)
        g = torch.Generator().manual_seed(seed)
        n = 60
        return {
            "keypoints": torch.rand(1, n, 2, generator=g) * torch.tensor([w, h]),
            "keypoint_scores": torch.rand(1, n, generator=g),
            "descriptors": torch.rand(1, n, 128, generator=g),
            "image_size": torch.tensor([[float(w), float(h)]]),
        }


class Matcher:
    """LightGlue in place: the points of the same place in both lists."""

    def __call__(self, data: dict[str, Any]) -> dict[str, Any]:
        import torch

        n = min(len(data["image0"]["keypoints"][0]), len(data["image1"]["keypoints"][0]))
        pairs = torch.arange(n)
        return {"matches": [torch.stack([pairs, pairs], dim=1)]}


class Segmenter:
    """YOLO in place: a person in the left half of every image."""

    def __init__(self) -> None:
        self.calls = 0

    def labels_of(self, rgb: Any, size: tuple[int, int]) -> Any:
        self.calls += 1
        w, h = size
        labels = np.zeros((h, w), np.uint8)
        labels[:, : w // 2] = 1
        return labels


def jpeg(color: tuple[int, int, int], size: tuple[int, int] = (400, 300)) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "JPEG")
    return out.getvalue()


def details_with(cache: FeatureCache | None) -> Any:
    pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    from steward_worker.modules.details import DetailsModule

    module = DetailsModule(ModuleOptions(threads=1, device="cpu", cache=cache))
    module._extractor = Extractor()
    module._matcher = Matcher()
    module._objects = Segmenter()
    return module


def test_details_counts_each_image_once(tmp_path: Path) -> None:
    cache = FeatureCache(64, 64, tmp_path)
    module = details_with(cache)
    photo, others = jpeg((90, 120, 150)), [jpeg((10, 200, 30)), jpeg((200, 20, 30)), b"x"]

    first = module.compare(photo, others)
    assert module._extractor.calls == 3
    second = module.compare(photo, others)
    assert module._extractor.calls == 3  # all from the cache
    assert second == first
    assert first[2] is None
    # The very same as without any cache.
    assert details_with(None).compare(photo, others) == first

    # Another image misses.
    module.compare(photo, [jpeg((1, 2, 3))])
    assert module._extractor.calls == 4

    # From the disk after a restart, still the same.
    cache.flush()
    fresh = details_with(FeatureCache(64, 64, tmp_path))
    assert fresh.compare(photo, others) == first
    assert fresh._extractor.calls == 0


def test_masks_come_from_label_maps_kept_for_any_groups(tmp_path: Path) -> None:
    cache = FeatureCache(64, 64, tmp_path)
    module = details_with(cache)
    photo, others = jpeg((90, 120, 150)), [jpeg((10, 200, 30))]

    masked = module.compare(photo, others, masks={"groups": ["person"], "grow": 6})
    assert module._objects.calls == 2
    assert masked[0].masked is True
    # Other groups and growth: the same maps, no new run of YOLO.
    again = module.compare(photo, others, masks={"groups": ["person", "animal"], "grow": 2})
    assert module._objects.calls == 2
    assert again[0].masked is True
    assert module.compare(photo, others, masks={"groups": ["person"], "grow": 6}) == masked
    assert details_with(None).compare(photo, others, masks={"groups": ["person"]}) == masked
    # Without masks: the points only.
    plain = module.compare(photo, others)
    assert plain[0].masked is None
    assert module._extractor.calls == 2


def test_street_takes_the_points_of_panorama_views_from_the_cache(tmp_path: Path) -> None:
    pytest.importorskip("torch")
    from test_street_module import FakeSimilar

    from steward_worker.modules.street import PANO_VIEWS, StreetModule

    cache = FeatureCache(64, 64, tmp_path)
    module = StreetModule(ModuleOptions(threads=1, device="cpu", cache=cache))
    module._similar = FakeSimilar()  # type: ignore[assignment]
    module._details = details_with(cache)
    photo, pano = jpeg((90, 120, 150)), jpeg((92, 120, 148), (800, 400))

    first = module.compare(photo, [pano])
    calls = module._details._extractor.calls
    assert calls == 2  # the photo and the best view
    assert module.compare(photo, [pano]) == first
    assert module._details._extractor.calls == calls
    assert first[0] is not None and first[0].view is not None and first[0].view < PANO_VIEWS


def test_the_hits_of_the_last_hour_forget_older_minutes() -> None:
    now = [0.0]
    hits = cache_module.Hits(clock=lambda: now[0])
    hits.count(True)
    hits.count(False)
    now[0] = 30 * 60
    hits.count(True, disk=True)
    assert hits.last_hour() == (3, 2)
    now[0] = 61 * 60
    assert hits.last_hour() == (1, 1)
    assert (hits.asked, hits.found, hits.from_disk) == (3, 2, 1)


def test_the_core_gets_the_state_of_the_cache_once_a_minute(tmp_path: Path) -> None:
    core = FakeCore()
    cache = FeatureCache(64, 0, None)
    worker, _ = make_worker(core, StubModule(), cache=cache)

    async def scenario() -> None:
        await worker.run_once()  # idle: the summary goes with the first state
        cache.put("points", "a", "v", {"x": np.zeros(4)})
        cache.get("points", "a", "v")
        await worker.run_once()  # within the minute: not again

    asyncio.run(scenario())
    assert core.states == [("idle", None)]
    sent = core.caches[0]
    assert sent is not None
    assert (sent["memory_limit_mb"], sent["disk_limit_mb"], sent["asked"]) == (64, 0, 0)


# --- Fingerprints (D-266): a photo fetched before is not fetched again -------------------------


class DeferredProbe(PairStub):
    """A module that takes photos not fetched yet, as `details`: it keeps something of each
    photo in the cache by its digest and fetches a photo only when the cache lacks it."""

    takes_deferred = True

    def __init__(self, cache: FeatureCache) -> None:
        super().__init__()
        self.cache = cache
        self.read: list[bytes] = []

    def compare(self, image: bytes, others: Sequence[bytes | Deferred]) -> list[PairMatch | None]:
        found: list[PairMatch | None] = []
        for other in others:
            source = other.source if isinstance(other, Deferred) else digest(other)
            if self.cache.get("points", source, "") is None:
                try:
                    data = other.fetch() if isinstance(other, Deferred) else other
                except PermanentError:
                    found.append(None)
                    continue
                self.read.append(data)
                self.cache.put("points", source, "", POINTS)
            found.append(PairMatch(matches=10, inliers=5))
        return found


def run_jobs(core: FakeCore, cache: FeatureCache, *jobs: dict[str, str]) -> DeferredProbe:
    module = DeferredProbe(cache)
    worker, _ = make_worker(core, module, cache=cache)  # type: ignore[arg-type]
    for marks in jobs:
        core.add_job(others=list(marks), fingerprints=marks)
        assert asyncio.run(worker.run_once()) is True
    return module


def test_a_photo_fetched_before_is_not_fetched_again() -> None:
    core, cache = FakeCore(), FeatureCache(16, 0, None)

    run_jobs(core, cache, {"a": "fa", "b": "fb"}, {"a": "fa", "b": "fb", "c": "fc"})

    assert core.fetched == ["a", "b", "c"]
    assert [len(result["pairs"]) for result in core.results.values()] == [2, 3]
    # The look at the fingerprints is not a look of the module.
    assert cache.hits.asked == 5


def test_a_photo_changed_since_is_fetched_again() -> None:
    core, cache = FakeCore(), FeatureCache(16, 0, None)

    run_jobs(core, cache, {"a": "fa"}, {"a": "fa-edited"})

    assert core.fetched == ["a", "a"]


def test_the_module_fetches_a_photo_whose_points_the_cache_lost() -> None:
    core, cache = FakeCore(), FeatureCache(16, 0, None)
    run_jobs(core, cache, {"a": "fa"})
    cache._memory.pop(cache._name("points", digest(b"image-a"), ""))

    module = run_jobs(core, cache, {"a": "fa"})

    assert core.fetched == ["a", "a"]
    assert module.read == [b"image-a"]


def test_a_photo_gone_since_is_left_out_of_the_pairs() -> None:
    core, cache = FakeCore(), FeatureCache(16, 0, None)
    run_jobs(core, cache, {"a": "fa", "b": "fb"})
    cache._memory.pop(cache._name("points", digest(b"image-a"), ""))
    core.missing_others = {"a"}

    run_jobs(core, cache, {"a": "fa", "b": "fb"})

    *_, last = core.results.values()
    assert [pair["other"] for pair in last["pairs"]] == ["b"]


def test_a_locked_photo_or_one_without_a_fingerprint_is_always_fetched() -> None:
    core, cache = FakeCore(locked={"b"}), FeatureCache(16, 0, None)
    module = DeferredProbe(cache)
    worker, _ = make_worker(core, module, cache=cache)  # type: ignore[arg-type]
    for _ in range(2):
        # An older core sends no fingerprints; a locked photo's is never kept (D-262).
        core.add_job(others=["a", "b"], fingerprints={"b": "fb"})
        assert asyncio.run(worker.run_once()) is True

    assert core.fetched == ["a", "b", "a", "b"]


def test_a_picture_not_fetched_yet_is_read_only_when_needed() -> None:
    asked: list[str] = []

    def fetch() -> bytes:
        asked.append("a")
        raise PermanentError("gone")

    picture = Picture.of(Deferred("digest-of-a", fetch))

    assert (picture.source, asked) == ("digest-of-a", [])
    with pytest.raises(PermanentError):
        _ = picture.rgb
    assert asked == ["a"]
