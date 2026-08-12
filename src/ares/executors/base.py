"""Abstract execution layer for running commands.

Defines the shared :class:`CommandResult` data model and the
:class:`BaseExecutor` interface implemented by :class:`LocalExecutor`
and :class:`DockerExecutor`.

Security model:
- Commands are always executed as argument lists (no ``shell=True``),
  which prevents shell metacharacter injection.
- All paths/values are passed positionally, never concatenated into a
  shell string.
"""

from __future__ import annotations

import abc
import asyncio
import os
import shlex
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncIterator, Sequence

from ares.config.defaults import DEFAULT_RETRIES, DEFAULT_RETRY_DELAY, DEFAULT_TIMEOUT
from ares.utils.logger import get_logger


# =============================================================================
# Data Models
# =============================================================================


@dataclass
class CommandResult:
    """Result of a command execution."""

    success: bool
    stdout: str
    stderr: str
    return_code: int
    command: str
    duration: float = 0.0
    error: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def has_output(self) -> bool:
        """True if the command produced any stdout."""
        return bool(self.stdout.strip())

    @property
    def lines(self) -> list[str]:
        """Stdout split into non-empty lines."""
        return [ln for ln in self.stdout.splitlines() if ln.strip()]

    def first_line(self, default: str = "") -> str:
        """Return the first non-empty stdout line."""
        lines = self.lines
        return lines[0] if lines else default


# =============================================================================
# Abstract Executor
# =============================================================================


class BaseExecutor(abc.ABC):
    """Abstract command executor.

    Implementations provide the actual process spawn strategy:

    - :class:`ares.executors.local.LocalExecutor` — runs on the host.
    - :class:`ares.executors.docker.DockerExecutor` — runs inside a
      container image.

    Both share the same public API so callers are agnostic to the
    execution backend.
    """

    def __init__(self) -> None:
        self._log = get_logger(f"ares.executors.{self.__class__.__name__.lower()}")
        self._sessions: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    async def create_session(self, working_dir: Path | None = None) -> str:
        """Create a new execution session and return its id."""
        session_id = f"exec_{int(time.time())}_{os.urandom(4).hex()}"
        self._sessions[session_id] = {
            "working_directory": working_dir or Path.cwd(),
            "env": os.environ.copy(),
        }
        return session_id

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abc.abstractmethod
    async def execute(
        self,
        command: str | Sequence[str],
        *,
        session_id: str | None = None,
        timeout: int | None = None,
        working_dir: Path | None = None,
        env: dict[str, str] | None = None,
        retries: int = DEFAULT_RETRIES,
    ) -> CommandResult:
        """Execute a command and return the result.

        Args:
            command: Command as a string (shlex-split internally) or an
                argument list. Lists are preferred — they cannot be
                affected by shell injection.
            session_id: Optional session to attach to.
            timeout: Per-attempt timeout in seconds.
            working_dir: Working directory for the command.
            env: Extra environment variables (merged over session env).
            retries: Number of attempts before giving up.

        Returns:
            :class:`CommandResult` — never raises for command failures.
        """
        raise NotImplementedError

    @abc.abstractmethod
    async def stream(
        self,
        command: str | Sequence[str],
        *,
        session_id: str | None = None,
        timeout: int | None = None,
    ) -> AsyncIterator[str]:
        """Execute a command and yield stdout lines as they arrive."""
        raise NotImplementedError

    async def cancel_all(self) -> None:
        """Cancel all active processes started by this executor."""
        raise NotImplementedError

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    @staticmethod
    def to_arglist(command: str | Sequence[str]) -> list[str]:
        """Normalize a command into an argument list.

        Strings are split with :func:`shlex.split` (POSIX mode). Lists
        are returned as-is. This is the single point of command parsing
        so all executors behave identically and never touch a shell.
        """
        if isinstance(command, str):
            return shlex.split(command)
        return [str(c) for c in command]

    @staticmethod
    def redact(command: str | Sequence[str]) -> str:
        """Render a command string for logs, redacting obvious secrets."""
        parts = BaseExecutor.to_arglist(command)
        redacted: list[str] = []
        for i, part in enumerate(parts):
            lower = part.lower()
            if (
                any(flag in part for flag in ("--password", "--token", "--api-key", "--secret"))
                or lower.startswith(("password=", "token=", "secret=", "key="))
            ) and i + 1 < len(parts):
                redacted.append(f"{part}={'>redacted<'}" if "=" in part else part)
                redacted.append(">redacted<")
            else:
                redacted.append(part)
        return " ".join(redacted)

