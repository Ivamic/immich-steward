# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the models found in an image, kept for the next time the same image comes (D-258).

"Matching details" compares a photo with twenty others, and the same photos come again and again
with the photos around them: their points (ALIKED) and their label maps (YOLO, for the masks)
were counted anew for every pair. Now they are kept by the content of the image: the SHA-256 of
its bytes and what they were counted with (the size, the version of the module, the weights).
The same arrays come back, so the numbers of matches stay exactly as they were.

Two places, both on by default and both limited in size: the memory of the worker, and a folder
on its disk (in the models volume in Docker), so that they last across restarts. The least
recently used go first. The disk gets at most a third of the space there is for it (free, plus
what the cache takes itself), checked at the start and then at most once a minute while it
writes; below DISK_MIN_MB, or once the disk turned out full, the cache keeps to memory.

A photo of the locked folder of Immich is kept in memory only: the core marks its image with
`Cache-Control: no-store` (D-262), and a copy of it found on the disk, kept before the photo was
locked, is removed.

On the disk each entry is a NumPy `.npz` file, read without pickle; a file that cannot be read is
counted anew and replaced. Files are written by a thread of their own, so that the models do not
wait for the disk (on Windows a new file may wait for the antivirus). Removing the folder is
always safe.
"""

import contextlib
import errno
import hashlib
import logging
import os
import queue
import shutil
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

# Bump when the format of the files changes: older files are then left alone in their folder.
FORMAT = "v1"
MB = 1024 * 1024
# Entries waiting to be written to the disk; more are not written (they stay in memory).
WRITES_WAITING = 64
# The disk gets at most this part of the space there is for it, and nothing when that is less
# than DISK_MIN_MB; the free space is looked at once in this many seconds at most.
FREE_SHARE = 3
DISK_MIN_MB = 256
CHECK_EVERY_S = 60.0
# The kind of the entries that tell the digest of an image by its fingerprint (`source_of`).
SOURCE = "source"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Tally:
    """Where the time of one job went, and how much came from the cache: one line in the log.

    Parts done in other threads at the same time (the geometry beside the GPU) are counted each
    in full: together they may take longer than the job."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        self.seconds: dict[str, float] = {}
        self.found: dict[
            str, list[int]
        ] = {}  # kind -> [from the cache, of them from the disk, asked]

    @contextlib.contextmanager
    def timed(self, part: str) -> Iterator[None]:
        started = time.perf_counter()
        try:
            yield
        finally:
            spent = time.perf_counter() - started
            with self._lock:
                self.seconds[part] = self.seconds.get(part, 0.0) + spent

    def count(self, kind: str, hit: bool, disk: bool = False) -> None:
        with self._lock:
            entry = self.found.setdefault(kind, [0, 0, 0])
            entry[0] += int(hit)
            entry[1] += int(hit and disk)
            entry[2] += 1

    def line(self) -> str:
        parts = [f"{part} {seconds:.2f} s" for part, seconds in self.seconds.items()]
        parts += [
            f"{kind} {hits}/{asked} cached ({disk} from the disk)"
            for kind, (hits, disk, asked) in self.found.items()
        ]
        return ", ".join(parts)


class Hits:
    """How often the cache had what was asked: since the start, and in the last hour (by the
    minute), for the summary on the Processing page (D-264)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self.asked = self.found = self.from_disk = 0
        # Minute -> [asked, found]; the oldest first.
        self._minutes: OrderedDict[int, list[int]] = OrderedDict()

    def count(self, hit: bool, disk: bool = False) -> None:
        minute = int(self._clock() // 60)
        with self._lock:
            self.asked += 1
            self.found += int(hit)
            self.from_disk += int(hit and disk)
            entry = self._minutes.setdefault(minute, [0, 0])
            entry[0] += 1
            entry[1] += int(hit)
            self._drop_old(minute)

    def _drop_old(self, minute: int) -> None:
        while self._minutes and next(iter(self._minutes)) <= minute - 60:
            self._minutes.popitem(last=False)

    def last_hour(self) -> tuple[int, int]:
        """Asked and found in the last 60 minutes."""
        with self._lock:
            self._drop_old(int(self._clock() // 60))
            return (
                sum(asked for asked, _ in self._minutes.values()),
                sum(found for _, found in self._minutes.values()),
            )


class FeatureCache:
    """Arrays by the image they were counted from: in memory and on the disk, each up to its
    limit in MB (0 turns it off). Safe to use from several threads."""

    def __init__(
        self,
        memory_mb: float,
        disk_mb: float,
        folder: Path | None,
        free_space: Callable[[Path], int] | None = None,
    ) -> None:
        self._memory_limit = int(memory_mb * MB)
        # As asked, and as the free space allows (DISK_MIN_MB and FREE_SHARE).
        self._asked = int(disk_mb * MB) if folder is not None else 0
        self._disk_limit = self._asked
        self._folder = folder / FORMAT if folder is not None and self._asked > 0 else None
        self._free_space = free_space or (lambda path: shutil.disk_usage(path).free)
        self._checked = 0.0
        self._disk_full = False
        self._lock = threading.Lock()
        self._memory: OrderedDict[str, tuple[dict[str, Any], int]] = OrderedDict()
        self._memory_size = 0
        # File name -> size; the least recently used first.
        self._files: OrderedDict[str, int] = OrderedDict()
        self._disk_size = 0
        # Images of the locked folder in the current job (their digests).
        self._private: frozenset[str] = frozenset()
        self.tally = Tally()
        self.hits = Hits()
        self._writes: queue.Queue[tuple[str, dict[str, Any]]] = queue.Queue(WRITES_WAITING)
        self._writer: threading.Thread | None = None
        if self._folder is not None:
            self._open_folder(self._folder)

    @property
    def disk(self) -> Path | None:
        return self._folder

    def summary(self) -> dict[str, Any]:
        """The state of the cache for the Processing page (D-264): sizes in MB, whether the disk
        got less than asked (little free space) or none (full), and the share found."""
        asked_hour, found_hour = self.hits.last_hour()
        with self._lock:
            return {
                "memory_mb": round(self._memory_size / MB),
                "memory_limit_mb": self._memory_limit // MB,
                "disk_mb": round(self._disk_size / MB) if self._folder is not None else 0,
                "disk_limit_mb": self._disk_limit // MB if self._folder is not None else 0,
                "disk_asked_mb": self._asked // MB,
                "disk_full": self._disk_full,
                "asked_hour": asked_hour,
                "found_hour": found_hour,
                "asked": self.hits.asked,
                "found": self.hits.found,
                "from_disk": self.hits.from_disk,
            }

    def _open_folder(self, folder: Path) -> None:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            found = []
            for entry in os.scandir(folder):
                if entry.name.endswith(".tmp"):  # left by a write that was cut short
                    with contextlib.suppress(OSError):
                        os.remove(entry.path)
                elif entry.name.endswith(".npz"):
                    stat = entry.stat()
                    found.append((stat.st_mtime, entry.name, stat.st_size))
        except OSError as exc:
            log.warning("the cache folder %s cannot be used (%s): memory only", folder, exc)
            self._folder = None
            return
        for _, name, size in sorted(found):
            self._files[name] = size
            self._disk_size += size
        self._fit_disk(quiet=True)
        log.info(
            "cache: %d MB in memory, %d MB on the disk in %s (%d MB asked, %d MB used)",
            self._memory_limit // MB,
            self._disk_limit // MB,
            folder,
            self._asked // MB,
            self._disk_size // MB,
        )
        if self._disk_limit < self._asked:
            log.info("cache: the disk gets at most a third of the free space there")

    def _fit_disk(self, quiet: bool = False) -> None:
        """The limit on the disk: as asked, but at most a third of the space there is for it
        (free, plus what the cache takes itself), and none below DISK_MIN_MB; what is over it
        goes. One look at the free space (well under a millisecond)."""
        assert self._folder is not None
        self._checked = time.monotonic()
        try:
            free = self._free_space(self._folder)
        except OSError:
            return
        with self._lock:
            room = (free + self._disk_size) // FREE_SHARE
            limit = 0 if self._disk_full else min(self._asked, room)
            if limit < DISK_MIN_MB * MB:
                limit = 0
            before, self._disk_limit = self._disk_limit, limit
            self._trim_disk()
        if quiet:
            return
        if limit == 0 < before:
            log.warning("cache: too little free space on the disk, memory only for now")
        elif before == 0 < limit:
            log.info("cache: free space again, %d MB on the disk", limit // MB)
        elif limit < before * 0.9:
            log.info("cache: less free space, %d MB on the disk", limit // MB)

    @contextlib.contextmanager
    def private(self, digests: Iterable[str]) -> Iterator[None]:
        """While in it, what is counted from these images is not written to the disk."""
        with self._lock:
            self._private = frozenset(digests)
        try:
            yield
        finally:
            with self._lock:
                self._private = frozenset()

    @staticmethod
    def _name(kind: str, source: str, variant: str) -> str:
        return f"{kind}-{digest(f'{source}|{variant}'.encode())[:40]}.npz"

    def has(self, kind: str, source: str, variant: str) -> bool:
        """Whether `get` would likely find it (a file may still turn out unreadable); not
        counted, and the order of use stays."""
        name = self._name(kind, source, variant)
        with self._lock:
            return name in self._memory or (self._folder is not None and name in self._files)

    def get(
        self, kind: str, source: str, variant: str, counted: bool = True
    ) -> dict[str, Any] | None:
        """The arrays counted from the image `source` (its digest) with `variant`, or None.
        `counted`: whether the look goes into the share found (not for `source_of`)."""
        name = self._name(kind, source, variant)
        with self._lock:
            private = source in self._private
            kept = self._memory.get(name)
            if kept is not None:
                self._memory.move_to_end(name)
                if counted:
                    self.tally.count(kind, True)
                    self.hits.count(True)
                return kept[0]
            on_disk = self._folder is not None and name in self._files
        if not on_disk:
            if counted:
                self.tally.count(kind, False)
                self.hits.count(False)
            return None
        arrays = self._read(name)
        with self._lock:
            if arrays is None or private:
                # Unreadable, or of a photo locked since it was written: off the disk.
                self._forget_file(name)
            elif name in self._files:
                self._files.move_to_end(name)
            if arrays is not None:
                self._remember(name, arrays)
        if counted:
            self.tally.count(kind, arrays is not None, disk=True)
            self.hits.count(arrays is not None, disk=True)
        return arrays

    def source_of(self, fingerprint: str) -> str | None:
        """The digest of the image the core named by `fingerprint` (D-266), when it was fetched
        before: what was counted from it can then be found without fetching it again."""
        kept = self.get(SOURCE, fingerprint, "", counted=False)
        return str(kept["digest"]) if kept is not None else None

    def learn(self, fingerprint: str, source: str) -> None:
        """Remembers the digest of the image the core named by `fingerprint`; kept and dropped
        like the arrays, within the same limits."""
        import numpy as np

        self.put(SOURCE, fingerprint, "", {"digest": np.asarray(source)})

    def put(self, kind: str, source: str, variant: str, arrays: dict[str, Any]) -> None:
        name = self._name(kind, source, variant)
        with self._lock:
            private = source in self._private
            self._remember(name, arrays)
        if private or self._folder is None:
            return
        if time.monotonic() - self._checked >= CHECK_EVERY_S:
            self._fit_disk()
        if self._disk_limit <= 0:
            return
        if self._writer is None:
            self._writer = threading.Thread(target=self._write_on, name="cache-writer", daemon=True)
            self._writer.start()
        with contextlib.suppress(queue.Full):  # the disk is behind: memory only for this one
            self._writes.put_nowait((name, arrays))

    def flush(self) -> None:
        """Waits until what is waiting is written to the disk."""
        if self._writer is not None:
            self._writes.join()

    def _write_on(self) -> None:
        while True:
            name, arrays = self._writes.get()
            try:
                self._write(name, arrays)
            except Exception:  # the thread must live on: the entry stays in memory only
                log.exception("cache: cannot write %s", name)
            finally:
                self._writes.task_done()

    def _remember(self, name: str, arrays: dict[str, Any]) -> None:
        size = sum(int(a.nbytes) for a in arrays.values())
        if size > self._memory_limit:
            return
        old = self._memory.pop(name, None)
        if old is not None:
            self._memory_size -= old[1]
        self._memory[name] = (arrays, size)
        self._memory_size += size
        while self._memory_size > self._memory_limit:
            _, (_, dropped) = self._memory.popitem(last=False)
            self._memory_size -= dropped

    def _read(self, name: str) -> dict[str, Any] | None:
        import numpy as np

        assert self._folder is not None
        path = self._folder / name
        try:
            with np.load(path, allow_pickle=False) as loaded:
                arrays = {key: loaded[key] for key in loaded.files}
            # Read: it counts as just used.
            os.utime(path)
            return arrays
        except Exception as exc:  # any damage of the file: counted anew
            log.info("cache: %s cannot be read (%s), counting it anew", name, type(exc).__name__)
            return None

    def _write(self, name: str, arrays: dict[str, Any]) -> None:
        import numpy as np

        assert self._folder is not None
        if self._disk_limit <= 0:  # turned off since it was asked for
            return
        path = self._folder / name
        temporary = path.with_name(f"{name}.{threading.get_ident()}.tmp")
        try:
            with temporary.open("wb") as file:
                # Label maps shrink a lot; points (random-looking floats) hardly at all.
                if name.startswith("labels-"):
                    np.savez_compressed(file, **arrays)
                else:
                    np.savez(file, **arrays)
            os.replace(temporary, path)
            size = path.stat().st_size
        except OSError as exc:
            with contextlib.suppress(OSError):
                temporary.unlink()
            if exc.errno == errno.ENOSPC:
                # Full: the cache gives its space back and keeps to memory until a restart.
                self._disk_full = True
                log.warning("cache: the disk is full, memory only until the worker restarts")
                self._fit_disk(quiet=True)
            else:
                log.warning("cache: cannot write to %s (%s)", self._folder, exc)
            return
        with self._lock:
            old = self._files.pop(name, None)
            self._disk_size += size - (old or 0)
            self._files[name] = size
            self._trim_disk()

    def _trim_disk(self) -> None:
        while self._disk_size > self._disk_limit and self._files:
            name = next(iter(self._files))
            self._forget_file(name)

    def _forget_file(self, name: str) -> None:
        size = self._files.pop(name, None)
        if size is None or self._folder is None:
            return
        self._disk_size -= size
        with contextlib.suppress(OSError):
            (self._folder / name).unlink()
