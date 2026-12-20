"""In-process queue for crawl tasks created through the REST API.

The queue records a task the moment ``POST /api/works`` accepts it, so the
returned ``task_id`` can be inspected and later consumed by a worker. It is a
lightweight stdlib implementation for the current single-process deployment:
pending tasks are not durable across restarts and are not shared between
multiple workers. A durable broker can replace this class behind the same
``enqueue`` / ``get`` / ``dequeue`` interface without changing the API layer.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from threading import Lock
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class CrawlTask:
    """A crawl request accepted by the API and waiting for a worker."""

    task_id: str
    work_id: int
    title: str
    source_url: str
    status: str = "queued"


class CrawlTaskQueue:
    """Thread-safe FIFO task queue with lookup by ``task_id``."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._pending: deque[str] = deque()
        self._tasks: dict[str, CrawlTask] = {}

    def enqueue(self, *, work_id: int, title: str, source_url: str) -> CrawlTask:
        task = CrawlTask(
            task_id=str(uuid4()),
            work_id=work_id,
            title=title,
            source_url=source_url,
        )
        with self._lock:
            self._tasks[task.task_id] = task
            self._pending.append(task.task_id)
        return task

    def get(self, task_id: str) -> CrawlTask | None:
        with self._lock:
            return self._tasks.get(task_id)

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)

    def dequeue(self) -> CrawlTask | None:
        """Take the oldest pending task and mark it as running."""

        with self._lock:
            if not self._pending:
                return None
            task_id = self._pending.popleft()
            task = replace(self._tasks[task_id], status="running")
            self._tasks[task_id] = task
            return task
