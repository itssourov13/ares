"""Memory storage abstractions — pluggable backends for the memory system."""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any


@dataclass
class MemoryItem:
    """A stored memory entry."""

    content: str
    kind: str = "note"  # note, finding, reasoning, pattern
    session_id: str = ""
    tags: list[str] = field(default_factory=list)
    importance: float = 0.5  # 0.0 - 1.0
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def age_hours(self) -> float:
        try:
            created = datetime.fromisoformat(self.created_at)
            return (datetime.utcnow() - created).total_seconds() / 3600.0
        except (ValueError, TypeError):
            return 0.0

    @property
    def decay_score(self) -> float:
        """Recency-decayed importance for consolidation/forgetting."""
        return self.importance * (0.9 ** max(0.0, self.age_hours / 24.0))

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "kind": self.kind,
            "session_id": self.session_id,
            "tags": self.tags,
            "importance": self.importance,
            "created_at": self.created_at,
            "metadata": self.metadata,
        }


class MemoryBackend(abc.ABC):
    """Abstract storage backend for persistent memory."""

    @abc.abstractmethod
    async def store(self, item: MemoryItem) -> str:
        """Persist an item, returning its id."""

    @abc.abstractmethod
    async def get(self, item_id: str) -> MemoryItem | None:
        """Retrieve an item by id."""

    @abc.abstractmethod
    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        session_id: str | None = None,
        kind: str | None = None,
    ) -> list[MemoryItem]:
        """Search memory items by relevance."""

    @abc.abstractmethod
    async def delete(self, item_id: str) -> bool:
        """Delete an item by id."""

    @abc.abstractmethod
    async def list_all(self, limit: int = 100) -> list[MemoryItem]:
        """List recent items."""

    @abc.abstractmethod
    async def clear(self) -> int:
        """Remove all items, returning the count removed."""

    @abc.abstractmethod
    async def close(self) -> None:
        """Release backend resources."""

