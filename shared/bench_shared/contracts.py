from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

ALGORITHMS = frozenset(
    {
        "aes-128-cbc",
        "aes-256-cbc",
        "aes-128-gcm",
        "aes-256-gcm",
        "sha256",
        "sha512",
        "rsa2048",
        "rsa4096",
        "ecdsap256",
    }
)
SECONDS = frozenset({1, 3, 5, 10, 20})
MULTI = frozenset({1, 2, 4})
MESSAGE_VERSION = 1


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobType(StrEnum):
    OPENSSL_SPEED = "openssl_speed"
    FAIL = "fail"


class EventKind(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal[JobType.OPENSSL_SPEED, JobType.FAIL] = JobType.OPENSSL_SPEED
    algorithm: str = "aes-256-gcm"
    seconds: int = Field(default=5, strict=True)
    multi: int = Field(default=1, strict=True)

    @model_validator(mode="after")
    def validate_benchmark_parameters(self) -> "BenchmarkRequest":
        if self.algorithm not in ALGORITHMS:
            raise ValueError("algorithm is not in the allowed OpenSSL benchmark list")
        if self.seconds not in SECONDS:
            raise ValueError("seconds must be one of 1, 3, 5, 10, 20")
        if self.multi not in MULTI:
            raise ValueError("multi must be one of 1, 2, 4")
        return self


class JobCommand(BenchmarkRequest):
    version: Literal[1] = MESSAGE_VERSION
    job_id: UUID = Field(default_factory=uuid4)
    attempt: int = Field(default=1, ge=1)
    created_at: AwareDatetime = Field(default_factory=utc_now)


class JobEvent(BaseModel):
    version: Literal[1] = MESSAGE_VERSION
    event_id: UUID = Field(default_factory=uuid4)
    job_id: UUID
    kind: EventKind
    attempt: int = Field(ge=1)
    occurred_at: datetime = Field(default_factory=utc_now)
    type: JobType
    created_at: AwareDatetime = Field(default_factory=utc_now)
    algorithm: str | None = None
    seconds: int | None = None
    multi: int | None = None
    worker: str | None = None
    hostname: str | None = None
    pod_name: str | None = None
    node_name: str | None = None
    openssl_version: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_seconds: float | None = None
    exit_code: int | None = None
    stdout: str | None = None
    stderr: str | None = None
    parsed_result: dict[str, Any] | None = None
    error: str | None = None
