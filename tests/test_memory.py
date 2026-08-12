"""Smoke tests for the JSON-file-backed memory store."""

import asyncio

from ares.memory.base import MemoryItem
from ares.memory.store import JSONMemoryStore


def _item(content="host 127.0.0.1 has port 8080 open", kind="note", session="s1"):
    return MemoryItem(
        content=content,
        kind=kind,
        session_id=session,
        tags=["port", "scan"],
        importance=0.8,
        created_at="2026-08-12T00:00:00Z",
        metadata={},
    )


def test_store_and_get_roundtrip(tmp_path):
    store = JSONMemoryStore(tmp_path / "memory.json")

    async def run():
        item_id = await store.store(_item())
        fetched = await store.get(item_id)
        assert fetched is not None
        assert fetched.content == "host 127.0.0.1 has port 8080 open"
        assert fetched.kind == "note"
        return fetched

    assert asyncio.run(run()) is not None


def test_search_by_keyword_and_kind(tmp_path):
    store = JSONMemoryStore(tmp_path / "memory.json")

    async def run():
        await store.store(_item())
        await store.store(_item(content="completely unrelated note", kind="note", session="s2"))
        hits = await store.search("8080", kind="note")
        assert len(hits) == 1
        assert "8080" in hits[0].content
        no_hits = await store.search("nonexistent-keyword")
        assert no_hits == []

    asyncio.run(run())


def test_persistence_across_instances(tmp_path):
    path = tmp_path / "memory.json"
    store = JSONMemoryStore(path)

    async def run():
        item_id = await store.store(_item())
        store2 = JSONMemoryStore(path)
        items = await store2.list_all()
        assert len(items) == 1
        assert items[0].content == "host 127.0.0.1 has port 8080 open"
        assert await store2.get(item_id) is not None

    asyncio.run(run())


def test_clear_removes_all(tmp_path):
    store = JSONMemoryStore(tmp_path / "memory.json")

    async def run():
        await store.store(_item())
        await store.store(_item(content="second note", kind="note", session="s3"))
        cleared = await store.clear()
        assert cleared == 2
        assert await store.list_all() == []

    asyncio.run(run())

