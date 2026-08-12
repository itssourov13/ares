"""Shared helpers — URL handling, formatting, and small utilities."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Iterable, TypeVar
from urllib.parse import urlparse

T = TypeVar("T")

_SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_URL_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")


def ensure_url(value: str, default_scheme: str = "http") -> str:
    """Prefix a scheme if the value is a bare host/IP."""
    value = (value or "").strip()
    if not value:
        return value
    if not _URL_SCHEME_RE.match(value):
        return f"{default_scheme}://{value}"
    return value


def normalize_url(value: str) -> str:
    """Normalize a URL for comparisons and fingerprinting."""
    value = ensure_url(value)
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    port = parsed.port
    default_port = 443 if parsed.scheme == "https" else 80
    netloc = f"{host}:{port}" if port and port != default_port else host
    path = parsed.path or "/"
    return f"{parsed.scheme}://{netloc}{path}"


def extract_host(value: str) -> str:
    """Return the hostname/IP from a URL or bare host string."""
    value = ensure_url(value)
    return (urlparse(value).hostname or value).lower()


def extract_host_port(value: str) -> str:
    """Return 'host[:port]' from a URL or bare host string.

    Port is only included when it is explicitly present in the input,
    so bare hosts/IPs pass through unchanged (e.g. for naabu -host).
    """
    value = ensure_url(value)
    parsed = urlparse(value)
    host = (parsed.hostname or value).lower()
    if parsed.port:
        return f"{host}:{parsed.port}"
    return host


def safe_filename(value: str, fallback: str = "untitled") -> str:
    """Convert an arbitrary string into a filesystem-safe name."""
    cleaned = _SAFE_FILENAME_RE.sub("_", value.strip()).strip("._")
    return cleaned[:120] or fallback


def ensure_dir(path: Path | str) -> Path:
    """Create a directory if needed and return it as a Path."""
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def now_iso() -> str:
    """Current UTC time as ISO-8601 string."""
    import datetime

    return datetime.datetime.utcnow().isoformat()


def format_duration(seconds: float) -> str:
    """Format seconds as a compact human duration."""
    if seconds < 1:
        return f"{seconds * 1000:.0f}ms"
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, sec = divmod(int(seconds), 60)
    if minutes < 60:
        return f"{minutes}m {sec}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m"


def chunked(items: Iterable[T], size: int) -> Iterable[list[T]]:
    """Yield successive chunks of *size* from an iterable."""
    chunk: list[T] = []
    for item in items:
        chunk.append(item)
        if len(chunk) >= size:
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def unique_preserve_order(items: Iterable[T]) -> list[T]:
    """Deduplicate while preserving first-seen order."""
    seen: set[Any] = set()
    result: list[T] = []
    for item in items:
        key = item if isinstance(item, (str, int, float, bool, type(None))) else repr(item)
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def parse_key_values(raw: str) -> dict[str, str]:
    """Parse 'key=value key2=value2' style parameter strings."""
    result: dict[str, str] = {}
    for token in raw.split():
        if "=" in token:
            key, _, value = token.partition("=")
            result[key.strip()] = value.strip()
    return result


def severity_rank(severity: str) -> int:
    """Return a sortable rank for a severity label."""
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    return order.get((severity or "").lower(), 99)


def is_timeout_error(error: str) -> bool:
    """Detect timeout markers in error strings."""
    error = (error or "").lower()
    return any(marker in error for marker in ("timeout", "timed out", "deadline"))


def retry_backoff(attempt: int, base: float = 1.0, factor: float = 2.0) -> float:
    """Exponential backoff with jitter for retry loops."""
    import random

    return base * (factor ** max(0, attempt - 1)) + random.uniform(0, 0.5)


def monotonic_ms() -> int:
    """Current monotonic clock in milliseconds."""
    return int(time.monotonic() * 1000)


