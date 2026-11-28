"""The shared BENCH/.paper_lock (one live Paper / mineflayer run on this machine at a time).

Same protocol as recorder/test/run_live.sh: `mkdir` the lock folder (atomic), write `owner` ("<tag> <UTC time>
pid=<pid>"), and always remove both when done. While another run holds it, wait and retry every `poll_s` seconds
(another builder's real API test may hold it for about 70 min).

A lock left behind by a process of the SAME owner tag that no longer exists (for example a kit that was SIGKILLed
during a validation) is taken over; a lock of any other owner is never touched.

  with PaperLock(BENCH / ".paper_lock", "campaign-mock-validate", log=print):
      ...start Paper...
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


class PaperLock:
    def __init__(self, lock_dir: Path, owner: str, poll_s: float = 60, log=print):
        if not owner or any(c.isspace() for c in owner):
            raise ValueError("owner tag must be one word")
        self.dir = Path(lock_dir)
        self.owner = owner
        self.poll_s = poll_s
        self.log = log or (lambda *_: None)
        self.held = False

    def holder(self) -> str:
        try:
            return (self.dir / "owner").read_text().strip()
        except OSError:
            return "?"

    def _stale_same_owner(self) -> bool:
        h = self.holder()
        m = re.match(r"^(\S+) \S+ pid=(\d+)", h)
        return bool(m) and m.group(1) == self.owner and not _alive(int(m.group(2)))

    def acquire(self, timeout_s: float | None = None, should_stop=None) -> bool:
        """Wait for the lock. False if timeout_s passed or should_stop() became true first."""
        t_end = None if timeout_s is None else time.time() + timeout_s
        tries = 0
        while True:
            try:
                self.dir.mkdir()
                break
            except FileExistsError:
                if self._stale_same_owner():
                    self.log(f"[lock] {self.dir} was left by a dead process of this owner ({self.holder()}); taking it over")
                    break
                if tries % 10 == 0:
                    self.log(f"[lock] {self.dir} is held by: {self.holder()}; retrying every {self.poll_s:g} s")
                tries += 1
                if t_end is not None and time.time() >= t_end:
                    return False
                waited = 0.0
                while waited < self.poll_s:
                    if should_stop is not None and should_stop():
                        return False
                    time.sleep(min(1.0, self.poll_s - waited))
                    waited += 1.0
        (self.dir / "owner").write_text(f"{self.owner} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
                                        f"pid={os.getpid()}\n")
        self.held = True
        return True

    def release(self) -> None:
        if not self.held:
            return
        h = self.holder()
        if h.startswith(self.owner + " ") and f"pid={os.getpid()}" in h:
            try:
                (self.dir / "owner").unlink()
            except OSError:
                pass
            try:
                self.dir.rmdir()
            except OSError:
                pass
        self.held = False

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()
        return False
