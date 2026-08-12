"""
Memory Manager — CrewAI Cognitive Memory + Hermes SQLite session store.

Architecture Source: 
- CrewAI: Cognitive memory (encode/consolidate/recall/forget with importance scoring)
- Hermes Agent: SQLite session store with FTS5 full-text search
- Pattern: Multi-tier memory with hierarchical organization
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from ares.config.defaults import MEMORY_DIR
from ares.utils.logger import get_logger


@dataclass
class MemoryEntry:
    """A single memory entry with metadata."""
    id: str = ""
    key: str = ""
    data: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)
    importance: float = 0.5
    timestamp: float = 0.0
    access_count: int = 0
    last_accessed: float = 0.0
    embedding: list[float] | None = None

    @property
    def age_hours(self) -> float:
        return (time.time() - self.timestamp) / 3600

    @property
    def decay_score(self) -> float:
        """Calculate decay based on age and access frequency."""
        age_factor = 1.0 / (1.0 + self.age_hours / 24.0)
        access_factor = min(1.0, self.access_count / 10.0)
        return self.importance * (0.7 * age_factor + 0.3 * access_factor)


class MemoryManager:
    """
    Cognitive Memory Manager — CrewAI-inspired memory system.

    Five cognitive operations:
    1. ENCODE — Analyze content, assign importance, detect contradictions
    2. CONSOLIDATE — Organize into hierarchy, resolve conflicts
    3. RECALL — Adaptive retrieval with confidence evaluation
    4. EXTRACT — Compress raw trajectories into reusable patterns
    5. FORGET — Purposeful removal to prevent context bloat

    Plus Hermes-style:
    - SQLite persistence with FTS5 full-text search
    - Session lineage tracking
    """

    def __init__(self, storage_path: Path | None = None):
        self._log = get_logger("ares.memory.manager")
        self._storage_path = (storage_path or MEMORY_DIR) / "state.db"
        self._storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._vector_store: Any = None  # ChromaDB client
        self._short_term: dict[str, MemoryEntry] = {}
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize the memory system — SQLite DB + vector store."""
        if self._initialized:
            return

        self._conn = sqlite3.connect(str(self._storage_path))
        self._conn.row_factory = sqlite3.Row

        # Initialize schema
        self._init_schema()

        # Initialize vector store (ChromaDB)
        try:
            import chromadb
            self._vector_store = chromadb.PersistentClient(
                path=str(self._storage_path.parent / "chroma")
            )
            # Create or get collection
            self._vector_collection = self._vector_store.get_or_create_collection(
                name="ares_memory",
                metadata={"hnsw:space": "cosine"},
            )
            self._log.debug("Vector store initialized (ChromaDB)")
        except ImportError:
            self._log.debug("ChromaDB not available, using SQLite-only memory")

        self._initialized = True
        self._log.info(f"Memory system initialized at {self._storage_path}")

    def _init_schema(self) -> None:
        """Initialize SQLite schema (Hermes-style FTS5 + session store)."""
        assert self._conn
        cursor = self._conn.cursor()

        # Main memory table
        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                key TEXT UNIQUE NOT NULL,
                data TEXT NOT NULL,
                metadata TEXT DEFAULT '{}',
                importance REAL DEFAULT 0.5,
                timestamp REAL NOT NULL,
                access_count INTEGER DEFAULT 0,
                last_accessed REAL DEFAULT 0,
                memory_type TEXT DEFAULT 'general'
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                target TEXT,
                start_time REAL,
                end_time REAL,
                summary TEXT,
                findings_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'active'
            );

            CREATE TABLE IF NOT EXISTS reasoning_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT,
                step INTEGER,
                action TEXT,
                reasoning TEXT,
                result TEXT,
                timestamp REAL
            );

            -- FTS5 full-text search (Hermes-style)
            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                key, data, metadata,
                content='memories',
                content_rowid='rowid'
            );

            CREATE INDEX IF NOT EXISTS idx_memories_key ON memories(key);
            CREATE INDEX IF NOT EXISTS idx_memories_timestamp ON memories(timestamp);
            CREATE INDEX IF NOT EXISTS idx_memories_type ON memories(memory_type);
            CREATE INDEX IF NOT EXISTS idx_sessions_target ON sessions(target);
        """)
        self._conn.commit()

    # ==================================================================
    # COGNITIVE OPERATION 1: ENCODE
    # ==================================================================

    async def store(
        self,
        key: str,
        data: Any,
        metadata: dict[str, Any] | None = None,
        memory_type: str = "general",
        importance: float | None = None,
    ) -> str:
        """Encode a memory with importance scoring and contradiction detection."""
        assert self._conn

        # Auto-calculate importance if not provided
        if importance is None:
            importance = await self._calculate_importance(data, metadata or {})

        # Check for contradictions with existing memories
        contradictions = await self._detect_contradictions(key, data)
        if contradictions:
            self._log.debug(f"Contradictions detected for '{key}': {len(contradictions)}")

        entry_id = str(uuid4())
        timestamp = time.time()

        data_json = json.dumps(data) if not isinstance(data, str) else data
        meta_json = json.dumps(metadata or {})

        try:
            self._conn.execute(
                """INSERT OR REPLACE INTO memories 
                   (id, key, data, metadata, importance, timestamp, memory_type)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (entry_id, key, data_json, meta_json, importance, timestamp, memory_type),
            )
            self._conn.commit()

            # Update FTS index
            self._conn.execute(
                "INSERT INTO memories_fts(rowid, key, data, metadata) VALUES (?, ?, ?, ?)",
                (self._conn.execute("SELECT rowid FROM memories WHERE id=?", (entry_id,)).fetchone()[0],
                 key, data_json[:1000], meta_json),
            )
            self._conn.commit()
        except sqlite3.IntegrityError:
            # Key exists — update
            self._conn.execute(
                """UPDATE memories SET data=?, metadata=?, importance=?, timestamp=?, access_count=0
                   WHERE key=?""",
                (data_json, meta_json, importance, timestamp, key),
            )
            self._conn.commit()

        # Store in short-term (CrewAI short-term buffer)
        self._short_term[key] = MemoryEntry(
            id=entry_id,
            key=key,
            data=data,
            metadata=metadata or {},
            importance=importance,
            timestamp=timestamp,
        )

        # Store in vector DB if available
        await self._store_vector(key, data, metadata or {})

        self._log.debug(f"Stored memory: '{key}' (importance={importance:.2f})")
        return entry_id

    async def _calculate_importance(
        self, data: Any, metadata: dict[str, Any]
    ) -> float:
        """Calculate importance score for new memory (0.0 to 1.0)."""
        score = 0.5  # Base importance

        # Elevate findings and vulnerabilities
        if isinstance(data, dict):
            if data.get("type") in ("vulnerability", "finding"):
                score += 0.2
            severity = data.get("severity", "")
            if severity == "critical":
                score += 0.3
            elif severity == "high":
                score += 0.2
            elif severity == "medium":
                score += 0.1
            if data.get("success"):
                score += 0.1

        # Elevate session data
        mem_type = metadata.get("type", "")
        if mem_type in ("session", "scan_result"):
            score += 0.1
        if mem_type == "exploit":
            score += 0.2

        return min(1.0, max(0.0, score))

    async def _detect_contradictions(
        self, key: str, data: Any
    ) -> list[dict[str, Any]]:
        """Check if new data contradicts existing memories (CrewAI Cognitive Memory)."""
        contradictions = []
        # Search for similar keys
        similar = await self.search(key, top_k=5)
        for entry in similar:
            if isinstance(entry.get("data"), dict) and isinstance(data, dict):
                # Check for contradictory fields
                for field in ("open", "vulnerable", "accessible"):
                    if field in entry["data"] and field in data:
                        if entry["data"][field] != data[field]:
                            contradictions.append({
                                "field": field,
                                "existing": entry["data"][field],
                                "new": data[field],
                                "existing_key": entry.get("key", ""),
                            })
        return contradictions

    async def _store_vector(
        self, key: str, data: Any, metadata: dict[str, Any]
    ) -> None:
        """Store in vector DB for semantic search."""
        if not hasattr(self, "_vector_collection"):
            return
        try:
            text = f"{key}: {json.dumps(data)[:1000]}"
            self._vector_collection.add(
                ids=[key],
                documents=[text],
                metadatas=[{"key": key, **metadata}],
            )
        except Exception as exc:
            self._log.debug(f"Vector store error: {exc}")

    # ==================================================================
    # COGNITIVE OPERATION 2: CONSOLIDATE
    # ==================================================================

    async def consolidate(self) -> int:
        """Consolidate memories — resolve contradictions, prune duplicates."""
        assert self._conn
        cursor = self._conn.cursor()

        # Find duplicate keys (same key stored multiple times)
        cursor.execute("""
            SELECT key, COUNT(*) as cnt, MAX(timestamp) as latest
            FROM memories
            GROUP BY key
            HAVING cnt > 1
        """)
        duplicates = cursor.fetchall()

        consolidated = 0
        for row in duplicates:
            # Keep only the latest
            cursor.execute(
                "DELETE FROM memories WHERE key = ? AND timestamp < ?",
                (row["key"], row["latest"]),
            )
            consolidated += row["cnt"] - 1

        if consolidated:
            self._conn.commit()
            self._log.info(f"Consolidated {consolidated} duplicate memories")

        # Age-based decay: reduce importance of old, unaccessed items
        cursor.execute("""
            UPDATE memories 
            SET importance = importance * 0.95
            WHERE timestamp < ? AND access_count < 3
        """, (time.time() - 86400 * 7,))  # 7 days
        self._conn.commit()

        return consolidated

    # ==================================================================
    # COGNITIVE OPERATION 3: RECALL
    # ==================================================================

    async def search(
        self,
        query: str,
        top_k: int = 10,
        memory_type: str | None = None,
        min_importance: float = 0.0,
    ) -> list[dict[str, Any]]:
        """Search memory with adaptive recall and confidence evaluation."""
        assert self._conn
        results = []

        # 1. Vector semantic search (high confidence)
        vector_results = await self._vector_search(query, top_k)
        results.extend(vector_results)

        # 2. FTS5 full-text search (Hermes-style)
        fts_results = await self._fts_search(query, top_k)
        results.extend(fts_results)

        # 3. Exact key match
        cursor = self._conn.cursor()
        cursor.execute(
            "SELECT * FROM memories WHERE key LIKE ?",
            (f"%{query}%",),
        )
        for row in cursor.fetchall():
            results.append({
                "id": row["id"],
                "key": row["key"],
                "data": json.loads(row["data"]) if isinstance(row["data"], str) else row["data"],
                "metadata": json.loads(row["metadata"]),
                "importance": row["importance"],
                "timestamp": row["timestamp"],
                "access_count": row["access_count"],
                "score": 0.6,  # Medium confidence for exact match
            })

        # Deduplicate by key
        seen = set()
        unique = []
        for r in results:
            if r["key"] not in seen:
                seen.add(r["key"])
                unique.append(r)

        # Sort by importance * score
        unique.sort(key=lambda x: x.get("importance", 0) * x.get("score", 0), reverse=True)

        # Update access counts
        for r in unique[:top_k]:
            cursor.execute(
                "UPDATE memories SET access_count = access_count + 1, last_accessed = ? WHERE key = ?",
                (time.time(), r["key"]),
            )
        self._conn.commit()

        return unique[:top_k]

    async def _vector_search(
        self, query: str, top_k: int
    ) -> list[dict[str, Any]]:
        """Semantic search via vector DB (high confidence)."""
        if not hasattr(self, "_vector_collection"):
            return []
        try:
            results = self._vector_collection.query(
                query_texts=[query],
                n_results=top_k,
            )
            entries = []
            for i, doc_id in enumerate(results.get("ids", [[]])[0]):
                entries.append({
                    "id": doc_id,
                    "key": doc_id,
                    "data": {"text": results["documents"][0][i]} if results.get("documents") else {},
                    "metadata": results["metadatas"][0][i] if results.get("metadatas") else {},
                    "importance": 0.7,
                    "score": 1.0 - (results["distances"][0][i] if results.get("distances") else 0),
                    "timestamp": time.time(),
                    "access_count": 0,
                })
            return entries
        except Exception:
            return []

    async def _fts_search(
        self, query: str, top_k: int
    ) -> list[dict[str, Any]]:
        """Full-text search via SQLite FTS5 (Hermes pattern)."""
        assert self._conn
        try:
            cursor = self._conn.cursor()
            cursor.execute("""
                SELECT m.*, rank
                FROM memories_fts f
                JOIN memories m ON m.rowid = f.rowid
                WHERE memories_fts MATCH ?
                ORDER BY rank
                LIMIT ?
            """, (query, top_k))
            results = []
            for row in cursor.fetchall():
                results.append({
                    "id": row["id"],
                    "key": row["key"],
                    "data": json.loads(row["data"]) if isinstance(row["data"], str) else row["data"],
                    "metadata": json.loads(row["metadata"]),
                    "importance": row["importance"],
                    "timestamp": row["timestamp"],
                    "access_count": row["access_count"],
                    "score": 0.8,  # FTS5 is high confidence
                })
            return results
        except sqlite3.OperationalError:
            # FTS5 may not have index for this query
            return []

    # ==================================================================
    # COGNITIVE OPERATION 4: EXTRACT
    # ==================================================================

    async def extract_patterns(self, session_id: str) -> dict[str, Any]:
        """Extract reusable patterns from a session (experience extraction)."""
        assert self._conn
        cursor = self._conn.cursor()

        cursor.execute(
            "SELECT * FROM reasoning_logs WHERE session_id = ? ORDER BY step",
            (session_id,),
        )
        logs = cursor.fetchall()

        if not logs:
            return {"patterns": [], "success_rate": 0.0}

        # Identify successful patterns
        successful = [l for l in logs if "success" in str(l["result"]).lower()]
        failed = [l for l in logs if "fail" in str(l["result"]).lower()]

        return {
            "patterns": [
                {"action": l["action"], "reasoning": l["reasoning"]}
                for l in successful
            ],
            "success_rate": len(successful) / max(len(logs), 1),
            "total_actions": len(logs),
            "failed_actions": len(failed),
        }

    async def log_reasoning(
        self, session_id: str, step: int, action: str, reasoning: str, result: str
    ) -> None:
        """Log a reasoning step (Hermes-style observability)."""
        assert self._conn
        self._conn.execute(
            """INSERT INTO reasoning_logs (session_id, step, action, reasoning, result, timestamp)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (session_id, step, action, reasoning, result, time.time()),
        )
        self._conn.commit()

    # ==================================================================
    # COGNITIVE OPERATION 5: FORGET
    # ==================================================================

    async def forget(self, threshold: float = 0.1, max_entries: int = 10000) -> int:
        """
        Purposeful forgetting — remove low-importance, old memories.

        CrewAI Cognitive Memory principle: forgetting keeps memory useful.
        """
        assert self._conn
        cursor = self._conn.cursor()

        # Remove entries below importance threshold that are old
        cursor.execute("""
            DELETE FROM memories 
            WHERE importance < ? 
            AND timestamp < ?
            AND access_count < 2
        """, (threshold, time.time() - 86400 * 30))  # 30 days

        removed = cursor.rowcount

        # Enforce max entries
        cursor.execute("SELECT COUNT(*) FROM memories")
        count = cursor.fetchone()[0]

        if count > max_entries:
            cursor.execute("""
                DELETE FROM memories WHERE id IN (
                    SELECT id FROM memories 
                    ORDER BY importance * (1.0 / (1.0 + (CAST(? AS REAL) - timestamp) / 86400.0)) ASC
                    LIMIT ?
                )
            """, (time.time(), count - max_entries))
            removed += cursor.rowcount

        self._conn.commit()

        if removed:
            self._log.debug(f"Forgot {removed} low-value memories")
        return removed

    # ==================================================================
    # Session Management (Hermes-style)
    # ==================================================================

    async def create_session(
        self, target: str, session_id: str | None = None
    ) -> str:
        """Create a new session (Hermes session lineage)."""
        assert self._conn
        sid = session_id or f"ses_{int(time.time())}"
        self._conn.execute(
            "INSERT INTO sessions (id, target, start_time, status) VALUES (?, ?, ?, 'active')",
            (sid, target, time.time()),
        )
        self._conn.commit()
        return sid

    async def close_session(self, session_id: str, summary: str = "", findings: int = 0) -> None:
        """Close a session with summary."""
        assert self._conn
        self._conn.execute(
            "UPDATE sessions SET end_time=?, summary=?, findings_count=?, status='completed' WHERE id=?",
            (time.time(), summary, findings, session_id),
        )
        self._conn.commit()

    async def get_sessions(
        self, target: str | None = None, limit: int = 10
    ) -> list[dict[str, Any]]:
        """Get past sessions (Hermes session history)."""
        assert self._conn
        cursor = self._conn.cursor()

        if target:
            cursor.execute(
                "SELECT * FROM sessions WHERE target = ? ORDER BY start_time DESC LIMIT ?",
                (target, limit),
            )
        else:
            cursor.execute(
                "SELECT * FROM sessions ORDER BY start_time DESC LIMIT ?",
                (limit,),
            )

        return [dict(row) for row in cursor.fetchall()]

    # ==================================================================
    # Utility
    # ==================================================================

    async def get_stats(self) -> dict[str, Any]:
        """Get memory system statistics."""
        assert self._conn
        cursor = self._conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM memories")
        total_memories = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM sessions")
        total_sessions = cursor.fetchone()[0]

        cursor.execute("SELECT AVG(importance) FROM memories")
        avg_importance = cursor.fetchone()[0] or 0.0

        cursor.execute("SELECT COUNT(*) FROM reasoning_logs")
        total_logs = cursor.fetchone()[0]

        return {
            "total_memories": total_memories,
            "total_sessions": total_sessions,
            "average_importance": round(avg_importance, 3),
            "total_reasoning_logs": total_logs,
            "short_term_entries": len(self._short_term),
            "vector_store_available": hasattr(self, "_vector_collection"),
        }

    async def close(self) -> None:
        """Close all connections."""
        if self._conn:
            self._conn.close()
        self._initialized = False
