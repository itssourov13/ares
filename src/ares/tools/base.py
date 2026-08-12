"""Base tool abstraction for security tools."""

from __future__ import annotations

import abc
import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncIterator, ClassVar

from ares.config.defaults import DEFAULT_RETRIES, DEFAULT_RETRY_DELAY, DEFAULT_TIMEOUT
from ares.utils.logger import get_logger


# =============================================================================
# Data Models
# =============================================================================


@dataclass(frozen=True)
class ToolInfo:
    """Metadata about an installed tool."""

    name: str
    version: str | None
    path: Path | None
    executable: str
    description: str
    category: str
    installed: bool


@dataclass
class ToolResult:
    """Result from a tool execution."""

    success: bool
    stdout: str
    stderr: str
    return_code: int
    command: str
    duration: float = 0.0
    parsed_data: dict[str, Any] | list[Any] | None = None
    error: str | None = None

    @property
    def has_output(self) -> bool:
        return bool(self.stdout.strip())

    @property
    def lines(self) -> list[str]:
        return self.stdout.strip().splitlines() if self.stdout else []

    def json(self, key: str | None = None) -> Any:
        """Parse stdout as JSON, optionally extracting a key."""
        try:
            data = json.loads(self.stdout)
            return data[key] if key else data
        except (json.JSONDecodeError, KeyError, TypeError):
            return None


@dataclass
class ToolCapability:
    """Describes what a tool can do."""

    name: str
    description: str
    required_flags: list[str] = field(default_factory=list)
    output_format: str = "text"  # text, json, xml, csv
    requires_target: bool = True
    requires_auth: bool = False
    is_aggressive: bool = False
    timeout_recommended: int = DEFAULT_TIMEOUT


# =============================================================================
# Abstract Base Tool
# =============================================================================


class BaseTool(abc.ABC):
    """Abstract base class for all security tools.

    Every integrated tool must subclass this and implement the abstract
    methods. Tools handle their own argument construction, execution,
    and output parsing.
    """

    # Metadata — override in subclasses
    name: ClassVar[str] = ""
    description: ClassVar[str] = ""
    category: ClassVar[str] = "uncategorized"
    requires_target: ClassVar[bool] = True
    is_aggressive: ClassVar[bool] = False
    default_args: ClassVar[list[str]] = []
    output_format: ClassVar[str] = "text"

    def __init__(self, tool_path: Path | None = None) -> None:
        self._logger = get_logger(f"ares.tools.{self.name or self.__class__.__name__}")
        self._tool_path = tool_path or self._find_tool()
        self._installed = self._tool_path is not None
        self._version: str | None = None

        if self._installed and self._tool_path:
            self._version = self._detect_version()

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abc.abstractmethod
    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        """Build the command-line arguments for this tool.

        Args:
            target: The scan target (URL, IP, domain, etc.)
            **kwargs: Tool-specific parameters

        Returns:
            List of command-line arguments (excluding the executable)
        """
        ...

    @abc.abstractmethod
    def parse_output(self, result: ToolResult) -> Any:
        """Parse raw tool output into structured data.

        Args:
            result: The ToolResult from execution

        Returns:
            Parsed/structured representation of the output
        """
        ...

    # ------------------------------------------------------------------
    # Capabilities
    # ------------------------------------------------------------------

    def get_capabilities(self) -> list[ToolCapability]:
        """Return list of capabilities this tool provides."""
        return [
            ToolCapability(
                name=self.name,
                description=self.description,
                requires_target=self.requires_target,
                is_aggressive=self.is_aggressive,
                output_format=self.output_format,
            )
        ]

    # ------------------------------------------------------------------
    # Detection
    # ------------------------------------------------------------------

    def _find_tool(self) -> Path | None:
        """Locate the tool executable on the system PATH."""
        executable = shutil.which(self.name)
        if executable:
            return Path(executable)
        return None

    def _detect_version(self) -> str | None:
        """Detect the installed version of the tool."""
        if not self._tool_path:
            return None
        try:
            result = subprocess.run(
                [str(self._tool_path), "--version"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            version_str = result.stdout.strip() or result.stderr.strip()
            return version_str.split("\n")[0] if version_str else None
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    async def execute(
        self,
        target: str,
        *,
        timeout: int | None = None,
        retries: int = DEFAULT_RETRIES,
        env: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> ToolResult:
        """Execute the tool against a target.

        Args:
            target: Scan target
            timeout: Command timeout in seconds
            retries: Number of retry attempts on failure
            env: Additional environment variables
            **kwargs: Passed to build_command()

        Returns:
            ToolResult with execution output
        """
        if not self._installed:
            return ToolResult(
                success=False,
                stdout="",
                stderr=f"Tool '{self.name}' is not installed",
                return_code=-1,
                command="",
                error=f"{self.name} not found on PATH",
            )

        import asyncio

        cmd = self.build_command(target, **kwargs)
        cmd_str = " ".join(str(c) for c in cmd)
        timeout = timeout or DEFAULT_TIMEOUT

        for attempt in range(1, retries + 1):
            self._logger.debug(
                f"Executing ({attempt}/{retries}): {cmd_str[:200]}..."
            )
            try:
                import time

                start = time.monotonic()
                proc = await asyncio.create_subprocess_exec(
                    str(self._tool_path),
                    *cmd[1:] if cmd[0] == self._tool_path or cmd[0] == self.name else cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=env,
                )

                try:
                    stdout, stderr = await asyncio.wait_for(
                        proc.communicate(), timeout=timeout
                    )
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()
                    duration = time.monotonic() - start
                    return ToolResult(
                        success=False,
                        stdout="",
                        stderr=f"Command timed out after {timeout}s",
                        return_code=-1,
                        command=cmd_str,
                        duration=duration,
                        error="timeout",
                    )

                duration = time.monotonic() - start
                result = ToolResult(
                    success=proc.returncode == 0,
                    stdout=stdout.decode("utf-8", errors="replace"),
                    stderr=stderr.decode("utf-8", errors="replace"),
                    return_code=proc.returncode or 0,
                    command=cmd_str,
                    duration=duration,
                )

                # Parse output
                try:
                    result.parsed_data = self.parse_output(result)
                except Exception as exc:
                    self._logger.warning(f"Parse error for {self.name}: {exc}")

                if result.success or attempt == retries:
                    return result

                self._logger.warning(
                    f"Attempt {attempt} failed (rc={result.return_code}), "
                    f"retrying..."
                )

            except Exception as exc:
                if attempt == retries:
                    return ToolResult(
                        success=False,
                        stdout="",
                        stderr=str(exc),
                        return_code=-1,
                        command=cmd_str,
                        error=str(exc),
                    )
                self._logger.warning(f"Execution error (attempt {attempt}): {exc}")

            if attempt < retries:
                await asyncio.sleep(DEFAULT_RETRY_DELAY * attempt)

        return ToolResult(
            success=False,
            stdout="",
            stderr="All retry attempts exhausted",
            return_code=-1,
            command=cmd_str,
            error="max retries exceeded",
        )

    async def stream(
        self,
        target: str,
        *,
        timeout: int | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Execute tool and stream output line by line.

        Args:
            target: Scan target
            timeout: Command timeout
            **kwargs: Passed to build_command()

        Yields:
            Lines of output as they arrive
        """
        if not self._installed:
            yield f"[ERROR] Tool '{self.name}' is not installed"
            return

        import asyncio

        cmd = self.build_command(target, **kwargs)
        timeout = timeout or DEFAULT_TIMEOUT

        try:
            proc = await asyncio.create_subprocess_exec(
                str(self._tool_path),
                *cmd[1:] if cmd[0] == self._tool_path or cmd[0] == self.name else cmd,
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

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def installed(self) -> bool:
        """Check if the tool is installed and available."""
        return self._installed

    @property
    def version(self) -> str | None:
        """Get the installed tool version."""
        return self._version

    @property
    def tool_path(self) -> Path | None:
        """Get the filesystem path to the tool."""
        return self._tool_path

    @property
    def info(self) -> ToolInfo:
        """Get full tool metadata."""
        return ToolInfo(
            name=self.name,
            version=self._version,
            path=self._tool_path,
            executable=self.name,
            description=self.description,
            category=self.category,
            installed=self._installed,
        )

    def __repr__(self) -> str:
        status = "✓" if self._installed else "✗"
        ver = f" v{self._version}" if self._version else ""
        return f"<{self.__class__.__name__}[{status}] {self.name}{ver}>"
