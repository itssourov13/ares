"""JSON-file-backed memory store — dependency-free persistent memory."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from ares.memory.base import MemoryBackend, MemoryItem
from ares.utils.logger import get_logger


class JSONMemoryStore(MemoryBackend):
    """Thread-safe-ish JSON file store for memory items.

    Falls back gracefully when the primary SQLite-backed MemoryManager is
    unavailable, and provides a simple replaceable backend for tests.
    """

    def __init__(self, path: Path | None = None) -> None:
        self._log = get_logger("ares.memory.store")
        self._path = Path(path) if path else Path.home() / ".ares" / "memory" / "memory_store.json"
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._items: dict[str, MemoryItem] = {}
        self._loaded = False

    def _load(self) -> None:
        if self._loaded:
            return
        if self._path.exists():
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                for key, data in raw.items():
                    self._items[key] = MemoryItem(
                        content=data.get("content", ""),
                        kind=data.get("kind", "note"),
                        session_id=data.get("session_id", ""),
                        tags=list(data.get("tags", [])),
                        importance=float(data.get("importance", 0.5)),
                        created_at=data.get("created_at", ""),
                        metadata=dict(data.get("metadata", {})),
                    )
            except (json.JSONDecodeError, OSError) as exc:
                self._log.warning(f"Could not load memory store {self._path}: {exc}")
        self._loaded = True

    def _save(self) -> None:
        try:
            payload = {key: item.to_dict() for key, item in self._items.items()}
            self._path.write_text(
                json.dumps(payload, indent=2, default=str),
                encoding="utf-8",
            )
        except OSError as exc:
            self._log.warning(f"Could not persist memory store: {exc}")

    async def store(self, item: MemoryItem) -> str:
        self._load()
        item_id = str(uuid.uuid4())
        self._items[item_id] = item
        self._save()
        return item_id

    async def get(self, item_id: str) -> MemoryItem | None:
        self._load()
        return self._items.get(item_id)

    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        session_id: str | None = None,
        kind: str | None = None,
    ) -> list[MemoryItem]:
        self._load()
        terms = {t.lower() for t in query.lower().split() if t}
        scored: list[tuple[float, MemoryItem]] = []

        for item in self._items.values():
            if session_id and item.session_id != session_id:
                continue
            if kind and item.kind != kind:
                continue
            haystack = f"{item.content} {' '.join(item.tags)}".lower()
            score = sum(1 for term in terms if term in haystack)
            if score > 0:
                scored.append((score * item.importance, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:limit]]

    async def delete(self, item_id: str) -> bool:
        self._load()
        if item_id in self._items:
            del self._items[item_id]
            self._save()
            return True
        return False

    async def list_all(self, limit: int = 100) -> list[MemoryItem]:
        self._load()
        items = sorted(
            self._items.values(),
            key=lambda i: i.created_at,
            reverse=True,
        )
        return items[:limit]

    async def clear(self) -> int:
        self._load()
        count = len(self._items)
        self._items.clear()
        self._save()
        return count

    async def close(self) -> None:
        self._save()

    def to_dict(self) -> dict[str, Any]:
        return {"path": str(self._path), "items": len(self._items)}

