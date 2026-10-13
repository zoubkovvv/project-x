import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from functools import partial
import aio_pika
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from bench_shared.amqp import publish
from bench_shared.settings import Settings
from bench_shared.telemetry import configure_logging, reconnects
from bench_shared.topology import declare_topology
from bench_worker.service import WorkerService

log = logging.getLogger(__name__)

class Runtime:
    ready = False
    def __init__(self):
        self.stop = asyncio.Event()
        self.active = set()

    async def run(self):
        settings = Settings.from_environment()
        version_process = await asyncio.create_subprocess_exec("openssl", "version", stdout=asyncio.subprocess.PIPE)
        raw, _ = await version_process.communicate()
        version = raw.decode().strip()
        log.info("Starting worker: %s", version)
        first = True
        while not self.stop.is_set():
            connection = None
            try:
                connection = await aio_pika.connect_robust(settings.amqp_url, timeout=10)
                if not first: reconnects.inc()
                first = False
                channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
                await channel.set_qos(prefetch_count=1)
                await declare_topology(channel, settings)
                queue = await channel.get_queue("jobs.execute", ensure=False)
                service = WorkerService(settings, partial(publish, channel), openssl_version=version)
                async def consume(message):
                    task = asyncio.current_task()
                    self.active.add(task)
                    try:
                        await service.handle(message)
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        log.warning("Unacknowledged delivery: %s", type(exc).__name__)
                        if not channel.is_closed: await channel.close()
                    finally:
                        self.active.discard(task)
                tag = await queue.consume(consume)
                self.ready = True
                while not self.stop.is_set():
                    await asyncio.sleep(0.5)
                    if not connection.connected.is_set() or channel.is_closed: break
                self.ready = False
                if not channel.is_closed: await queue.cancel(tag)
                if self.active:
                    _, pending = await asyncio.wait(self.active, timeout=25 if self.stop.is_set() else 0)
                    for task in pending: task.cancel()
                    if pending: await asyncio.gather(*pending, return_exceptions=True)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("Worker recovery required: %s", type(exc).__name__)
            finally:
                self.ready = False
                if connection: await connection.close()
            if not self.stop.is_set(): await asyncio.sleep(2)

runtime = Runtime()

@asynccontextmanager
async def lifespan(app):
    configure_logging()
    task = asyncio.create_task(runtime.run())
    yield
    runtime.stop.set()
    try:
        await asyncio.wait_for(task, 30)
    except TimeoutError:
        task.cancel()
        with suppress(asyncio.CancelledError): await task

app = FastAPI(lifespan=lifespan)

@app.get("/health")
def health(): return {"status":"ok"}

@app.get("/ready")
def ready():
    if not runtime.ready: raise HTTPException(503, "Worker not consuming")
    return {"status":"ready"}

@app.get("/metrics")
def metrics(): return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

