"""Validated OpenSSL subprocess execution, including process-group cleanup."""
import asyncio
import os
import signal
import time
from dataclasses import dataclass
from datetime import datetime

from bench_shared.contracts import JobCommand, JobType, utc_now
from bench_worker.parser import parse_openssl_output

@dataclass(frozen=True)
class RunResult:
    started_at: datetime
    finished_at: datetime
    duration_seconds: float
    exit_code: int
    stdout: str
    stderr: str
    parsed_result: dict | None
    error: str | None

def build_openssl_args(command: JobCommand) -> list[str]:
    command = JobCommand.model_validate(command.model_dump())
    if command.type == JobType.FAIL:
        raise ValueError("Intentional failure job cannot run OpenSSL")
    args = ["openssl", "speed", "-seconds", str(command.seconds), "-multi", str(command.multi)]
    if command.algorithm.endswith("-gcm"):
        args += ["-evp"]
    return args + [command.algorithm]

async def _kill_group(process: asyncio.subprocess.Process) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    await process.wait()

async def run_openssl(command: JobCommand, *, timeout: float | None = None) -> RunResult:
    args = build_openssl_args(command)
    started_at = utc_now()
    start = time.monotonic()
    process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        start_new_session=True, env={**os.environ, "LC_ALL": "C"},
    )
    communicate = asyncio.create_task(process.communicate())
    error = None
    try:
        # Symmetric benchmarks run six block sizes; allow scheduling/key generation overhead.
        await asyncio.wait_for(asyncio.shield(communicate),
                               timeout=timeout if timeout is not None else command.seconds * 12 + 30)
    except TimeoutError:
        error = "Benchmark timed out"
        await _kill_group(process)
    except asyncio.CancelledError:
        await _kill_group(process)
        await communicate
        raise
    stdout_bytes, stderr_bytes = await communicate
    stdout = stdout_bytes.decode("utf-8", errors="replace")
    stderr = stderr_bytes.decode("utf-8", errors="replace")
    exit_code = process.returncode
    if exit_code is None:
        raise RuntimeError("OpenSSL did not exit")
    if exit_code != 0 and error is None:
        error = f"OpenSSL exited with code {exit_code}"
    return RunResult(started_at, utc_now(), time.monotonic() - start,
                     exit_code, stdout, stderr,
                     parse_openssl_output(command.algorithm, stdout), error)

