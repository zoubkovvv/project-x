import asyncio
from collections import Counter
from contextlib import asynccontextmanager, suppress
from typing import Literal
from uuid import UUID
import random

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from bench_shared.contracts import BenchmarkRequest, ALGORITHMS, SECONDS, MULTI
from bench_shared.settings import Settings
from bench_shared.telemetry import configure_logging
from bench_backend.amqp import BackendBroker

def create_app(injected_broker=None):
    broker = injected_broker

    @asynccontextmanager
    async def lifespan(app):
        nonlocal broker
        configure_logging()
        broker = injected_broker or BackendBroker(Settings.from_environment())
        task = asyncio.create_task(broker.run()) if injected_broker is None else None
        yield
        if task:
            broker.stop.set()
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(title="RabbitMQ OpenSSL Bench", lifespan=lifespan)
    def require_ready():
        if broker is None or not broker.ready:
            raise HTTPException(503, "RabbitMQ connection or history replay is not ready")
    def view(item):
        return {**item.event.model_dump(mode="json"), "status": item.status}

    @app.get("/health")
    def health(): return {"status":"ok"}

    @app.get("/ready")
    def ready():
        require_ready()
        return {"status":"ready"}

    @app.get("/metrics")
    def metrics(): return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.post("/api/jobs", status_code=202)
    async def create_job(request: BenchmarkRequest):
        require_ready()
        try:
            command = await broker.create_job(request)
        except Exception:
            raise HTTPException(503, "Publish outcome uncertain; inspect jobs before retrying")
        return {"job_id":str(command.job_id), "status":"queued"}

    class Batch(BaseModel):
        mode: Literal["benchmark_set", "random_100"]

    @app.post("/api/jobs/batch", status_code=202)
    async def batch(request: Batch):
        require_ready()
        if request.mode == "benchmark_set":
            requests = [BenchmarkRequest(algorithm=a) for a in sorted(ALGORITHMS) if a != "ecdsap256"]
        else:
            requests = [BenchmarkRequest(algorithm=random.choice(sorted(ALGORITHMS)),
                        seconds=random.choice(sorted(SECONDS)), multi=random.choice(sorted(MULTI))) for _ in range(100)]
        jobs = []
        for request in requests:
            jobs.append(await create_job(request))
        return {"jobs":jobs}

    @app.get("/api/jobs")
    def jobs():
        return [] if broker is None else [view(v) for v in sorted(
            broker.projector.values(), key=lambda v: v.event.created_at, reverse=True)]

    @app.get("/api/jobs/{job_id}")
    def job(job_id: UUID):
        item = broker.projector.get(job_id) if broker else None
        if item is None: raise HTTPException(404, "Unknown job")
        return view(item)

    @app.get("/api/stats")
    def stats():
        items = [] if broker is None else broker.projector.values()
        counts = {state:0 for state in ("queued", "processing", "done", "failed")}
        counts.update(Counter(v.status for v in items))
        return {**counts, "workers":dict(Counter(
            v.event.worker for v in items if v.status == "done" and v.event.worker))}
    return app

app = create_app()
