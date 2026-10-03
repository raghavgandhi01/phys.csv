import asyncio
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional

from backend.api.sse_emitter import SSEEmitter


@dataclass
class JobRecord:
    job_id: str
    scenario: str
    known: str
    predict: str
    samples: int
    noise_level: float
    emitter: SSEEmitter
    status: str = "queued"
    result: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)


class JobQueue:
    def __init__(self) -> None:
        self.active: Optional[JobRecord] = None
        self.waitlist: deque[JobRecord] = deque()
        self._lock: asyncio.Lock = asyncio.Lock()
        self._all_jobs: dict[str, JobRecord] = {}
        self._runner: Optional[Callable[[JobRecord], None]] = None

    def set_runner(self, runner: Callable[[JobRecord], None]) -> None:
        self._runner = runner

    async def submit(self, record: JobRecord) -> tuple[JobRecord, int]:
        async with self._lock:
            self._all_jobs[record.job_id] = record
            if self.active is None:
                self.active = record
                record.status = "running"
                return record, 0
            else:
                record.status = "queued"
                self.waitlist.append(record)
                return record, len(self.waitlist)

    async def complete(self, job_id: str) -> None:
        next_job: Optional[JobRecord] = None
        async with self._lock:
            if self.active and self.active.job_id == job_id:
                self.active = None
                if self.waitlist:
                    next_job = self.waitlist.popleft()
                    self.active = next_job
                    next_job.status = "running"
                    next_job.emitter.emit({
                        "event": "status",
                        "status": "running",
                        "message": "Your job is now running"
                    })
        if next_job and self._runner:
            self._runner(next_job)

    async def get(self, job_id: str) -> Optional[JobRecord]:
        return self._all_jobs.get(job_id)

    @property
    def queue_length(self) -> int:
        return len(self.waitlist)


job_queue = JobQueue()
