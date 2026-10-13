from __future__ import annotations

from dataclasses import dataclass, field
from os import getenv
from urllib.parse import quote


def build_amqp_url(
    host: str,
    port: int,
    user: str,
    password: str,
    vhost: str,
) -> str:
    return f"amqp://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}/{quote(vhost, safe='')}"


@dataclass(frozen=True, slots=True)
class Settings:
    amqp_url: str = field(repr=False)
    max_retries: int = 3
    event_retention: str = "7D"
    event_max_bytes: int = 1_073_741_824

    @classmethod
    def from_environment(cls) -> "Settings":
        direct_url = getenv("AMQP_URL")
        if not direct_url and (not getenv("RABBITMQ_USER") or not getenv("RABBITMQ_PASSWORD")):
            raise ValueError("Set AMQP_URL or RABBITMQ_USER and RABBITMQ_PASSWORD")
        return cls(
            amqp_url=direct_url or build_amqp_url(
                host=getenv("RABBITMQ_HOST", "rabbitmq"),
                port=int(getenv("RABBITMQ_PORT", "5672")),
                user=getenv("RABBITMQ_USER", ""),
                password=getenv("RABBITMQ_PASSWORD", ""),
                vhost=getenv("RABBITMQ_VHOST", "/"),
            ),
            max_retries=int(getenv("MAX_RETRIES", "3")),
            event_retention=getenv("EVENT_RETENTION", "7D"),
            event_max_bytes=int(getenv("EVENT_MAX_BYTES", "1073741824")),
        )
