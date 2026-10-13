import json
import aio_pika
from bench_shared.telemetry import publish_errors

async def publish(channel, exchange_name: str, routing_key: str, body: dict):
    try:
        exchange = await channel.get_exchange(exchange_name, ensure=False)
        confirmation = await exchange.publish(
            aio_pika.Message(json.dumps(body).encode(), content_type="application/json",
                             delivery_mode=aio_pika.DeliveryMode.PERSISTENT),
            routing_key=routing_key, mandatory=True, timeout=15,
        )
        if confirmation is False:
            raise ConnectionError("AMQP publisher confirmation rejected")
    except Exception:
        publish_errors.inc()
        raise

