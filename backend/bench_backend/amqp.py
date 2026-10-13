import asyncio
import json
import logging
from uuid import uuid4
import aio_pika
from bench_shared.amqp import publish
from bench_shared.contracts import JobCommand, JobEvent
from bench_shared.settings import Settings
from bench_shared.topology import declare_topology
from bench_shared.telemetry import created, completed, failed
from bench_backend.projector import JobProjector

log = logging.getLogger(__name__)

class BackendBroker:
    def __init__(self, settings):
        self.settings = settings
        self.projector = JobProjector()
        self.ready = False
        self.connection = None
        self.channel = None
        self.stop = asyncio.Event()

    async def create_job(self, request):
        command = JobCommand(**request.model_dump())
        await publish(self.channel, "jobs", "jobs.execute", command.model_dump(mode="json"))
        created.inc()
        event = JobEvent(**command.model_dump(), kind="queued")
        await publish(self.channel, "jobs.events.exchange", "jobs.events", event.model_dump(mode="json"))
        return command

    async def run(self):
        while not self.stop.is_set():
            caught_up = asyncio.Event()
            marker = str(uuid4())
            try:
                self.connection = await aio_pika.connect_robust(self.settings.amqp_url, timeout=10)
                self.channel = await self.connection.channel(publisher_confirms=True, on_return_raises=True)
                await self.channel.set_qos(prefetch_count=100)
                await declare_topology(self.channel, self.settings)
                queue = await self.channel.get_queue("jobs.events", ensure=False)
                async def consume(message):
                    try:
                        data = json.loads(message.body)
                        if data.get("replay_marker") == marker:
                            caught_up.set()
                        elif "replay_marker" not in data:
                            event = JobEvent.model_validate(data)
                            changed = self.projector.apply(event)
                            if changed and caught_up.is_set():
                                if event.kind == "done": completed.inc()
                                if event.kind == "failed": failed.inc()
                    except (ValueError, TypeError):
                        log.warning("Ignored malformed journal entry")
                    await message.ack()
                await queue.consume(consume, arguments={"x-stream-offset":"first"})
                await publish(self.channel, "jobs.events.exchange", "jobs.events", {"replay_marker":marker})
                await asyncio.wait_for(caught_up.wait(), 120)
                self.ready = True
                while not self.stop.is_set():
                    await asyncio.sleep(0.5)
                    if not self.connection.connected.is_set() or self.channel.is_closed:
                        break
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("Broker recovery required: %s", type(exc).__name__)
            finally:
                self.ready = False
                if self.connection:
                    await self.connection.close()
            if not self.stop.is_set():
                await asyncio.sleep(2)

