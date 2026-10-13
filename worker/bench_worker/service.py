import asyncio
import os
import socket
from dataclasses import asdict
from bench_shared.contracts import JobCommand, JobEvent, EventKind, utc_now
from bench_shared.settings import Settings
from bench_shared.telemetry import processed, worker_failures, duration
from bench_worker.runner import run_openssl

class WorkerService:
    def __init__(self, settings: Settings, publish, *, openssl_version: str):
        self.settings = settings
        self.publish = publish
        self.openssl_version = openssl_version

    async def event(self, command, kind, **result):
        if kind == EventKind.PROCESSING:
            result.setdefault("started_at", utc_now())
        snapshot = command.model_dump(exclude={"version"})
        return await self.publish("jobs.events.exchange", "jobs.events", JobEvent(
            **snapshot, kind=kind, worker=socket.gethostname(),
            hostname=socket.gethostname(), pod_name=os.getenv("POD_NAME"),
            node_name=os.getenv("NODE_NAME"), openssl_version=self.openssl_version,
            **result,
        ).model_dump(mode="json"))

    async def handle(self, message):
        try:
            command = JobCommand.model_validate_json(message.body)
        except ValueError:
            # Poison input must not loop; preserve the broker delivery in DLQ.
            await message.reject(requeue=False)
            return
        await self.event(command, EventKind.PROCESSING)
        result = {}
        error = None
        if command.type == "fail":
            error = "Intentional failure for retry/DLQ testing"
        else:
            try:
                outcome = await run_openssl(command)
                result = asdict(outcome)
                error = outcome.error
                duration.labels(command.algorithm).observe(outcome.duration_seconds)
            except OSError as exc:
                error = f"Cannot execute OpenSSL: {type(exc).__name__}"
        if error is None:
            await self.event(command, EventKind.DONE, **result)
            processed.labels(command.algorithm).inc()
        else:
            worker_failures.labels(command.algorithm).inc()
            result["error"] = error
            if command.attempt <= self.settings.max_retries:
                replacement = command.model_copy(update={"attempt": command.attempt + 1})
                await self.event(replacement, EventKind.QUEUED, error=error)
                await self.publish("jobs", "jobs.execute", replacement.model_dump(mode="json"))
            else:
                await self.event(command, EventKind.FAILED, **result)
                await self.publish("jobs.dlx", "jobs.dead", {
                    **command.model_dump(mode="json"), "error": error,
                })
        await message.ack()
