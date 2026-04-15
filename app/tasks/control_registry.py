"""
Per-job control flags for cooperative cancellation and pause.

The background task checks these flags between chunks. Since ASR calls are
blocking (run_in_executor), interruption only happens at chunk boundaries —
mid-chunk calls always complete before the flag is checked.

Usage in the task:
    ctrl = ControlRegistry.get(job_id)
    ctrl.check()   # raises JobCancelled / JobPaused at the right moment
"""

import threading
from dataclasses import dataclass, field


class JobCancelled(Exception):
    pass


class JobPaused(Exception):
    pass


@dataclass
class JobControl:
    _cancel: threading.Event = field(default_factory=threading.Event)
    _pause: threading.Event = field(default_factory=threading.Event)

    def cancel(self) -> None:
        self._cancel.set()
        self._pause.clear()  # unblock any waiting pause

    def pause(self) -> None:
        self._pause.set()

    def unpause(self) -> None:
        self._pause.clear()

    def check(self) -> None:
        """Call between chunks. Raises if cancelled or paused."""
        if self._cancel.is_set():
            raise JobCancelled()
        if self._pause.is_set():
            raise JobPaused()

    def is_cancelled(self) -> bool:
        return self._cancel.is_set()

    def is_paused(self) -> bool:
        return self._pause.is_set()

    def reset(self) -> None:
        self._cancel.clear()
        self._pause.clear()


class ControlRegistry:
    """Process-wide registry — lives as long as the uvicorn worker."""

    _lock = threading.Lock()
    _jobs: dict[str, JobControl] = {}

    @classmethod
    def get(cls, job_id: str) -> JobControl:
        with cls._lock:
            if job_id not in cls._jobs:
                cls._jobs[job_id] = JobControl()
            return cls._jobs[job_id]

    @classmethod
    def remove(cls, job_id: str) -> None:
        with cls._lock:
            cls._jobs.pop(job_id, None)
