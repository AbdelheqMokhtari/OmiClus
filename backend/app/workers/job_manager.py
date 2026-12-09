"""Thread-pool background job manager for expensive scientific operations."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock
from typing import Any, Callable
import uuid


@dataclass
class JobRecord:
    job_id: str
    job_type: str
    status: str = "queued"
    message: str = "Queued"
    result_id: str | None = None
    data: dict[str, Any] | None = None
    error: str | None = None


class JobManager:
    """Bounded thread pool so heavy PyTorch/SVD/t-SNE work never blocks FastAPI."""

    def __init__(self, max_workers: int = 2):
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="lmgec-worker")
        self._jobs: dict[str, JobRecord] = {}
        self._lock = Lock()

    def submit(self, job_type: str, fn: Callable[..., dict[str, Any]], *args: Any, **kwargs: Any) -> JobRecord:
        job_id = uuid.uuid4().hex[:12]
        record = JobRecord(job_id=job_id, job_type=job_type, status="queued", message="Queued for execution")
        with self._lock:
            self._jobs[job_id] = record

        def _runner():
            with self._lock:
                record.status = "running"
                record.message = f"Running {job_type}..."
            try:
                outcome = fn(*args, **kwargs)
                with self._lock:
                    record.status = "completed"
                    record.message = "Completed"
                    record.result_id = outcome.get("result_id")
                    record.data = outcome.get("data")
            except Exception as exc:  # noqa: BLE001
                with self._lock:
                    record.status = "failed"
                    record.message = "Failed"
                    record.error = str(exc)

        self._executor.submit(_runner)
        return record

    def get(self, job_id: str) -> JobRecord | None:
        with self._lock:
            return self._jobs.get(job_id)


job_manager = JobManager(max_workers=2)
