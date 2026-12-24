"""Background jobs with real progress and cancellation.

Generation jobs run on one worker thread (CPU inference is already multi-threaded
inside onnxruntime; running jobs in parallel would only slow each one down).
Training jobs use a separate worker so they never block inference.
"""

from __future__ import annotations

import threading
import time
import traceback
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from ..logging_setup import get_logger

log = get_logger("jobs")


@dataclass
class Job:
    id: str
    kind: str
    status: str = "queued"  # queued | running | done | failed | cancelled
    progress: float = 0.0
    message: str = "Queued"
    result: Any = None
    error: str | None = None
    error_info: dict | None = None
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    log_lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "progress": round(self.progress, 4),
            "message": self.message,
            "result": self.result,
            "error": self.error,
            "error_info": self.error_info,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "log_tail": self.log_lines[-50:],
        }


JobFn = Callable[[Job], Any]


class JobManager:
    def __init__(self):
        self.closed = False
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._pools = {
            "generate": ThreadPoolExecutor(max_workers=1, thread_name_prefix="gen"),
            "training": ThreadPoolExecutor(max_workers=1, thread_name_prefix="train"),
            "misc": ThreadPoolExecutor(max_workers=1, thread_name_prefix="misc"),
            "download": ThreadPoolExecutor(max_workers=2, thread_name_prefix="dl"),
        }

    def submit(
        self,
        kind: str,
        fn: JobFn,
        pool: str = "generate",
        job_id: str | None = None,
        on_finish: Callable[[Job], None] | None = None,
    ) -> Job:
        job = Job(id=job_id or uuid.uuid4().hex, kind=kind)
        with self._lock:
            self._jobs[job.id] = job
            self._prune()

        def run() -> None:
            if job.cancel_event.is_set():
                job.status, job.message, job.finished_at = "cancelled", "Cancelled before start", time.time()
                if on_finish:
                    on_finish(job)
                return
            job.status, job.started_at, job.message = "running", time.time(), "Running"
            try:
                job.result = fn(job)
                if job.cancel_event.is_set() and job.status == "running":
                    job.status, job.message = "cancelled", "Cancelled"
                else:
                    job.status, job.progress, job.message = "done", 1.0, "Done"
            except Exception as e:  # noqa: BLE001 - reported to the user
                from .. import errors
                from ..models.downloader import DownloadCancelled
                from .pipeline import Cancelled

                if isinstance(e, (Cancelled, DownloadCancelled)):
                    job.status, job.message = "cancelled", "Cancelled"
                else:
                    info = e if isinstance(e, errors.AppError) else errors.internal(e)
                    job.status, job.message = "failed", "Failed"
                    job.error, job.error_info = info.info.description, info.to_dict()
                    from .. import errorlog

                    errorlog.record(job.error_info, source="engine", context=f"background task: {job.kind}")
                    if isinstance(e, errors.AppError):
                        log.warning(
                            "Job %s (%s) failed: %s [%s]",
                            job.id,
                            job.kind,
                            info.info.code,
                            info.info.technical or info.info.description,
                        )
                    else:
                        log.error("Job %s (%s) crashed:\n%s", job.id, job.kind, traceback.format_exc())
            finally:
                job.finished_at = time.time()
                if on_finish:
                    try:
                        on_finish(job)
                    except Exception:  # noqa: BLE001
                        log.exception("on_finish failed")

        self._pools[pool].submit(run)
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def cancel(self, job_id: str) -> Job | None:
        job = self._jobs.get(job_id)
        if job and job.status in ("queued", "running"):
            job.cancel_event.set()
            job.message = "Cancelling…"
        return job

    def list(self, kind: str | None = None) -> list[Job]:
        return [j for j in self._jobs.values() if kind is None or j.kind == kind]

    def _prune(self, keep: int = 300) -> None:
        if len(self._jobs) <= keep:
            return
        done = sorted(
            (j for j in self._jobs.values() if j.status in ("done", "failed", "cancelled")), key=lambda j: j.created_at
        )
        for j in done[: len(self._jobs) - keep]:
            self._jobs.pop(j.id, None)

    def shutdown(self) -> None:
        self.closed = True
        for j in self._jobs.values():
            j.cancel_event.set()
        for p in self._pools.values():
            p.shutdown(wait=False, cancel_futures=True)


_jobs: JobManager | None = None


def get_jobs() -> JobManager:
    global _jobs
    if _jobs is None or _jobs.closed:
        _jobs = JobManager()
    return _jobs
