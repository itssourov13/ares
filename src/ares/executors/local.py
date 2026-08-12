"""
Local Executor — Open Interpreter-style command execution sandbox.

Architecture Source: Open Interpreter (ThreadManager → Session → AgentControl)
Pattern: Secure command execution with streaming, timeouts, and retries
"""

from __future__ import annotations

import asyncio
import os
import shlex
import signal
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncIterator

from ares.config.defaults import DEFAULT_RETRIES, DEFAULT_RETRY_DELAY, DEFAULT_TIMEOUT
from ares.executors.base import CommandResult
from ares.utils.logger import get_logger


@dataclass
class ExecutionContext:
    """Open Interpreter-style session context."""
    session_id: str
    working_directory: Path
    env: dict[str, str] = field(default_factory=dict)
    timeout: int = DEFAULT_TIMEOUT
    log_commands: bool = True
    command_history: list[str] = field(default_factory=list)


class LocalExecutor:
    """
    Open Interpreter-inspired local command executor.

    Implements the ThreadManager → Session → AgentControl pattern:
    - ThreadManager: Top-level entry point (this class)
    - Session: Per-execution context
    - AgentControl: Graceful cancellation and resource cleanup
    """

    def __init__(self):
        self._log = get_logger("ares.executors.local")
        self._sessions: dict[str, ExecutionContext] = {}
        self._active_processes: dict[str, asyncio.subprocess.Process] = {}

    async def create_session(self, working_dir: Path | None = None) -> str:
        """Create a new execution session (Open Interpreter ThreadManager)."""
        session_id = f"exec_{int(time.time())}_{os.urandom(4).hex()}"
        self._sessions[session_id] = ExecutionContext(
            session_id=session_id,
            working_directory=working_dir or Path.cwd(),
            env=os.environ.copy(),
        )
        return session_id

    async def execute(
        self,
        command: str | list[str],
        *,
        session_id: str | None = None,
        timeout: int | None = None,
        working_dir: Path | None = None,
        env: dict[str, str] | None = None,
        retries: int = DEFAULT_RETRIES,
    ) -> CommandResult:
        """Execute a command and return the result."""
        session = None
        if session_id and session_id in self._sessions:
            session = self._sessions[session_id]

        cmd_str = command if isinstance(command, str) else " ".join(shlex.quote(c) for c in command)
        cmd_list = shlex.split(cmd_str) if isinstance(command, str) else command
        timeout = timeout or (session.timeout if session else DEFAULT_TIMEOUT)
        cwd = working_dir or (session.working_directory if session else Path.cwd())

        if session and session.log_commands:
            session.command_history.append(cmd_str)
            self._log.debug(f"Exec: {cmd_str[:200]}")

        for attempt in range(1, retries + 1):
            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd_list,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=str(cwd),
                    env=env or (session.env if session else None),
                )

                exec_id = f"{session_id or 'global'}_{int(time.time())}"
                self._active_processes[exec_id] = proc

                start = time.monotonic()
                try:
                    stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()
                    duration = time.monotonic() - start
                    return CommandResult(
                        success=False, stdout="", stderr=f"Timed out after {timeout}s",
                        return_code=-1, command=cmd_str, duration=duration, error="timeout",
                    )
                finally:
                    self._active_processes.pop(exec_id, None)

                duration = time.monotonic() - start
                result = CommandResult(
                    success=proc.returncode == 0,
                    stdout=stdout.decode("utf-8", errors="replace"),
                    stderr=stderr.decode("utf-8", errors="replace"),
                    return_code=proc.returncode or 0,
                    command=cmd_str,
                    duration=duration,
                )

                if result.success or attempt == retries:
                    return result

                await asyncio.sleep(DEFAULT_RETRY_DELAY * attempt)

            except Exception as exc:
                if attempt == retries:
                    return CommandResult(
                        success=False, stdout="", stderr=str(exc),
                        return_code=-1, command=cmd_str, error=str(exc),
                    )
                await asyncio.sleep(DEFAULT_RETRY_DELAY * attempt)

        return CommandResult(success=False, stdout="", stderr="Retries exhausted", return_code=-1, command=cmd_str)

    async def stream(
        self,
        command: str | list[str],
        *,
        session_id: str | None = None,
        timeout: int | None = None,
    ) -> AsyncIterator[str]:
        """Stream command output line by line."""
        cmd_str = command if isinstance(command, str) else " ".join(shlex.quote(c) for c in command)
        cmd_list = shlex.split(cmd_str) if isinstance(command, str) else command
        timeout = timeout or DEFAULT_TIMEOUT
        session = self._sessions.get(session_id) if session_id else None

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd_list,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=str(session.working_directory) if session else None,
            )
            assert proc.stdout
            try:
                while True:
                    line = await asyncio.wait_for(proc.stdout.readline(), timeout=timeout)
                    if not line:
                        break
                    yield line.decode("utf-8", errors="replace").rstrip()
            except asyncio.TimeoutError:
                proc.kill()
                yield "[TIMEOUT]"
            finally:
                await proc.wait()
        except Exception as exc:
            yield f"[ERROR] {exc}"

    async def cancel_all(self) -> None:
        """Cancel all active processes (AgentControl pattern)."""
        for exec_id, proc in list(self._active_processes.items()):
            try:
                proc.kill()
                self._log.debug(f"Cancelled process {exec_id}")
            except Exception:
                pass
        self._active_processes.clear()

    async def get_session_history(self, session_id: str) -> list[str]:
        """Get command history for a session."""
        session = self._sessions.get(session_id)
        return session.command_history if session else []
