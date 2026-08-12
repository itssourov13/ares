"""Command executors: local and (optionally) containerized."""

from ares.executors.base import BaseExecutor, CommandResult
from ares.executors.docker import DockerExecutor, docker_available
from ares.executors.local import LocalExecutor

__all__ = [
    "BaseExecutor",
    "CommandResult",
    "DockerExecutor",
    "LocalExecutor",
    "docker_available",
]

