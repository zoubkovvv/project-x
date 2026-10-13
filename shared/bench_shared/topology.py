"""Shared durable topology, declared identically by all application processes."""
from aio_pika import ExchangeType
from aio_pika.abc import AbstractChannel
from bench_shared.settings import Settings

async def declare_topology(channel: AbstractChannel, settings: Settings) -> None:
    jobs = await channel.declare_exchange("jobs", ExchangeType.DIRECT, durable=True)
    dead = await channel.declare_exchange("jobs.dlx", ExchangeType.DIRECT, durable=True)
    events = await channel.declare_exchange("jobs.events.exchange", ExchangeType.DIRECT, durable=True)
    queue = await channel.declare_queue("jobs.execute", durable=True, auto_delete=False, arguments={
        "x-queue-type": "quorum",
        "x-dead-letter-exchange": "jobs.dlx",
        "x-dead-letter-routing-key": "jobs.dead",
    })
    await queue.bind(jobs, routing_key="jobs.execute")
    dlq = await channel.declare_queue("jobs.dead", durable=True, auto_delete=False,
                                      arguments={"x-queue-type": "quorum"})
    await dlq.bind(dead, routing_key="jobs.dead")
    stream = await channel.declare_queue("jobs.events", durable=True, auto_delete=False, arguments={
        "x-queue-type": "stream",
        "x-max-age": settings.event_retention,
        "x-max-length-bytes": settings.event_max_bytes,
    })
    await stream.bind(events, routing_key="jobs.events")

