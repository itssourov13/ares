"""Docker executor — containerized tool execution.

NOTE: This environment has no Docker daemon, so the executor is provided
for API compatibility but refuses to run unless Docker is actually
available. Enable by ensuring the ``docker`` CLI is on PATH and the daemon
is reachable.
"""

from __future__ import annotations

import asyncio
import shutil
import time
from pathlib import Path
from typing import Any, AsyncIterator, Sequence

from ares.executors.base import BaseExecutor, CommandResult
from ares.utils.logger import get_logger

DEFAULT_IMAGE = "kalilinux/kali-rolling:latest"


def docker_available() -> bool:
    """Check whether the Docker CLI and daemon are usable."""
    if shutil.which("docker") is None:
        return False
    try:
        probe = asyncio.run(
            asyncio.create_subprocess_exec(
                "docker", "info",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
        )
        asyncio.run(probe.wait())
        return probe.returncode == 0
    except Exception:
        return False


class DockerExecutor(BaseExecutor):
    """Executes commands inside a Docker container.

    Commands are wrapped as ``docker run --rm <image> <command...>``.
    Raises ``RuntimeError`` on construction when Docker is unavailable, so
    callers can fall back to the local executor gracefully.
    """

    def __init__(self, image: str = DEFAULT_IMAGE) -> None:
        super().__init__()
        self._log = get_logger("ares.executors.docker")
        self.image = image
        if not docker_available():
            raise RuntimeError(
                "Docker is not available on this host. Use LocalExecutor or "
                "install/enable Docker to use containerized execution."
            )

    def _wrap(self, command: Sequence[str], env: dict[str, str] | None) -> list[str]:
        args = ["docker", "run", "--rm", "-i", "-e", "LANG=C.UTF-8"]
        for key, value in (env or {}).items():
            args.extend(["-e", f"{key}={value}"])
        args.append(self.image)
        args.extend(self.to_arglist(command))
        return args

    async def execute(
        self,
        command: str | Sequence[str],
        *,
        session_id: str | None = None,
        timeout: int | None = None,
        working_dir: Path | None = None,
        env: dict[str, str] | None = None,
        retries: int = 1,
    ) -> CommandResult:
        """Execute a command inside a container and return the result."""
        args = self._wrap(command, env)
        command_str = " ".join(args)
        timeout = timeout or 300
        start = time.monotonic()
        last_error = ""

        for attempt in range(1, retries + 1):
            try:
                proc = await asyncio.create_subprocess_exec(
                    *args,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    stdout, stderr = await asyncio.wait_for(
                        proc.communicate(), timeout=timeout
                    )
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()
                    return CommandResult(
                        success=False,
                        command=command_str,
                        stdout="",
                        stderr=f"Command timed out after {timeout}s",
                        return_code=-1,
                        duration=time.monotonic() - start,
                        error="timeout",
                    )
                return CommandResult(
                    success=proc.returncode == 0,
                    command=command_str,
                    stdout=stdout.decode("utf-8", errors="replace"),
                    stderr=stderr.decode("utf-8", errors="replace"),
                    return_code=proc.returncode or 0,
                    duration=time.monotonic() - start,
                )
            except Exception as exc:
                last_error = str(exc)
                if attempt < retries:
                    await asyncio.sleep(1.0 * attempt)

        return CommandResult(
            success=False,
            command=command_str,
            stdout="",
            stderr=last_error,
            return_code=-1,
            duration=time.monotonic() - start,
            error=last_error,
        )

    async def stream(
        self,
        command: str | Sequence[str],
        *,
        session_id: str | None = None,
        timeout: int | None = None,
    ) -> AsyncIterator[str]:
        """Execute a command inside a container and yield stdout lines."""
        args = self._wrap(command, None)
        timeout = timeout or 300
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            assert proc.stdout is not None
            try:
                while True:
                    line = await asyncio.wait_for(
                        proc.stdout.readline(), timeout=timeout
                    )
                    if not line:
                        break
                    yield line.decode("utf-8", errors="replace").rstrip()
            except asyncio.TimeoutError:
                proc.kill()
                yield "[TIMEOUT] Command exceeded time limit"
            finally:
                await proc.wait()
        except Exception as exc:
            yield f"[ERROR] {exc}"

    def describe(self) -> str:
        return f"DockerExecutor(image={self.image})"

