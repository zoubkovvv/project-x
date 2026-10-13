from __future__ import annotations

from dataclasses import dataclass
from collections import OrderedDict
from uuid import UUID

from bench_shared.contracts import EventKind, JobEvent

_ORDER = {
    EventKind.QUEUED: 0,
    EventKind.PROCESSING: 1,
    EventKind.DONE: 2,
    EventKind.FAILED: 2,
}


@dataclass(frozen=True, slots=True)
class JobView:
    job_id: UUID
    status: EventKind
    attempt: int
    event: JobEvent


class JobProjector:
    def __init__(self, max_jobs: int = 5000, max_events: int = 50000) -> None:
        self.max_jobs = max_jobs
        self.max_events = max_events
        self._events: OrderedDict[UUID, None] = OrderedDict()
        self._jobs: dict[UUID, JobView] = {}

    def apply(self, event: JobEvent) -> bool:
        if event.event_id in self._events:
            return False
        self._events[event.event_id] = None
        if len(self._events) > self.max_events:
            self._events.popitem(last=False)
        current = self._jobs.get(event.job_id)
        if current and (event.attempt < current.attempt or (
            event.attempt == current.attempt and _ORDER[event.kind] <= _ORDER[current.status]
        )):
            return False
        self._jobs[event.job_id] = JobView(event.job_id, event.kind, event.attempt, event)
        if len(self._jobs) > self.max_jobs:
            del self._jobs[next(iter(self._jobs))]
        return True

    def get(self, job_id: UUID) -> JobView | None:
        return self._jobs.get(job_id)

    def values(self) -> list[JobView]:
        return list(self._jobs.values())
