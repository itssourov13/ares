"""Lightweight keyword vector index — dependency-free semantic-ish search."""

from __future__ import annotations

import math
import re
import string
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ares.memory.base import MemoryItem
from ares.utils.logger import get_logger

_TOKEN_RE = re.compile(rf"[{re.escape(string.ascii_letters + string.digits)}]+")


@dataclass
class VectorEntry:
    """A memory item with its token index."""

    item: MemoryItem
    tokens: Counter[str] = field(default_factory=Counter)
    norm: float = 0.0


class VectorIndex:
    """TF-IDF style in-memory index over memory items.

    Used by the memory manager for keyword relevance ranking when an
    external vector database (e.g. Chroma, FAISS) is not available.
    """

    def __init__(self) -> None:
        self._log = get_logger("ares.memory.vector")
        self._entries: dict[str, VectorEntry] = {}
        self._doc_freq: Counter[str] = Counter()

    # ------------------------------------------------------------------
    # Index management
    # ------------------------------------------------------------------

    def add(self, item_id: str, item: MemoryItem) -> None:
        tokens = self._tokenize(f"{item.content} {' '.join(item.tags)}")
        entry = VectorEntry(item=item, tokens=tokens)
        entry.norm = math.sqrt(sum(v * v for v in tokens.values())) or 1.0

        if item_id in self._entries:
            for token in self._entries[item_id].tokens:
                self._doc_freq[token] -= 1

        self._entries[item_id] = entry
        for token in tokens:
            self._doc_freq[token] += 1

    def remove(self, item_id: str) -> None:
        if item_id not in self._entries:
            return
        for token in self._entries[item_id].tokens:
            self._doc_freq[token] -= 1
            if self._doc_freq[token] <= 0:
                del self._doc_freq[token]
        del self._entries[item_id]

    def clear(self) -> None:
        self._entries.clear()
        self._doc_freq.clear()

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        limit: int = 10,
        session_id: str | None = None,
        kind: str | None = None,
    ) -> list[MemoryItem]:
        query_tokens = self._tokenize(query)
        if not query_tokens or not self._entries:
            return []

        n_docs = len(self._entries)
        idf: dict[str, float] = {}
        for token, count in query_tokens.items():
            df = self._doc_freq.get(token, 0)
            idf[token] = math.log((n_docs + 1.0) / (df + 1.0)) + 1.0

        scored: list[tuple[float, MemoryItem]] = []
        for item_id, entry in self._entries.items():
            if session_id and entry.item.session_id != session_id:
                continue
            if kind and entry.item.kind != kind:
                continue
            score = 0.0
            for token, qcount in query_tokens.items():
                tf = entry.tokens.get(token, 0) / entry.norm
                score += tf * idf.get(token, 1.0) * qcount
            if score > 0:
                scored.append((score * entry.item.importance, entry.item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:limit]]

    def __len__(self) -> int:
        return len(self._entries)

    def stats(self) -> dict[str, Any]:
        return {"entries": len(self._entries), "vocabulary": len(self._doc_freq)}

    @staticmethod
    def _tokenize(text: str) -> Counter[str]:
        return Counter(
            token.lower()
            for token in _TOKEN_RE.findall(text or "")
            if len(token) > 1
        )

