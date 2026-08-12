"""Target data model — normalized assessment target with scope helpers."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)(?:[a-zA-Z0-9-]{1,63}\.)+[a-zA-Z]{2,63}$"
)


@dataclass
class Target:
    """A normalized assessment target.

    Accepts URLs (http://host:port/path), bare hosts, or IPs and normalizes
    them into structured fields used across the pipeline.
    """

    raw: str
    scheme: str = "http"
    host: str = ""
    port: int | None = None
    path: str = "/"
    scope: list[str] = field(default_factory=list)
    metadata: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._normalize()

    # ------------------------------------------------------------------
    # Normalization
    # ------------------------------------------------------------------

    def _normalize(self) -> None:
        raw = (self.raw or "").strip()
        if not raw:
            return

        # Strip trailing slash noise but keep root path semantics
        if not raw.startswith(("http://", "https://")):
            raw = f"{self.scheme}://{raw}"

        parsed = urlparse(raw)
        self.scheme = (parsed.scheme or "http").lower()
        self.host = (parsed.hostname or "").lower()
        if parsed.port:
            self.port = parsed.port
        elif not self.port:
            self.port = 443 if self.scheme == "https" else 80
        self.path = parsed.path or "/"
        if parsed.query:
            self.path = f"{self.path}?{parsed.query}"

    # ------------------------------------------------------------------
    # Derived properties
    # ------------------------------------------------------------------

    @property
    def base_url(self) -> str:
        """Origin URL, e.g. http://example.com:8080."""
        host = self.host
        if self.port and self.port not in (80, 443):
            host = f"{host}:{self.port}"
        return f"{self.scheme}://{host}"

    @property
    def full_url(self) -> str:
        """Origin URL plus path."""
        return f"{self.base_url}{self.path}"

    @property
    def is_ip(self) -> bool:
        try:
            ipaddress.ip_address(self.host)
            return True
        except ValueError:
            return False

    @property
    def is_localhost(self) -> bool:
        if self.host in ("localhost", "127.0.0.1", "::1"):
            return True
        try:
            return ipaddress.ip_address(self.host).is_loopback
        except ValueError:
            return False

    @property
    def is_private(self) -> bool:
        if self.is_localhost:
            return True
        try:
            return ipaddress.ip_address(self.host).is_private
        except ValueError:
            return False

    @property
    def domain(self) -> str:
        """Registrable-looking hostname, or the host itself for IPs."""
        if self.is_ip:
            return self.host
        parts = self.host.split(".")
        return ".".join(parts[-2:]) if len(parts) >= 2 else self.host

    @property
    def display(self) -> str:
        """Short human-readable form used in logs and reports."""
        return self.base_url

    # ------------------------------------------------------------------
    # Scope helpers
    # ------------------------------------------------------------------

    def in_scope(self, host: str) -> bool:
        """Check whether a host belongs to the configured scope.

        Scope entries may be exact hosts, domain suffixes (example.com also
        matches sub.example.com), or CIDR ranges.
        """
        if not self.scope:
            return True  # unrestricted
        target_host = (host or "").lower().strip()
        if not target_host:
            return False

        for entry in self.scope:
            entry = entry.strip().lower()
            if not entry:
                continue
            if entry == target_host:
                return True
            if "/" in entry:
                try:
                    if ipaddress.ip_address(target_host) in ipaddress.ip_network(entry, strict=False):
                        return True
                except ValueError:
                    pass
            elif target_host.endswith(f".{entry}") or target_host == entry:
                return True
        return False

    def to_dict(self) -> dict[str, object]:
        return {
            "raw": self.raw,
            "scheme": self.scheme,
            "host": self.host,
            "port": self.port,
            "path": self.path,
            "base_url": self.base_url,
            "is_ip": self.is_ip,
            "is_localhost": self.is_localhost,
            "is_private": self.is_private,
            "scope": self.scope,
        }

    def __str__(self) -> str:
        return self.display


def parse_target(value: str, scheme: str = "http") -> Target:
    """Parse a raw target string into a Target, defaulting the scheme."""
    return Target(raw=value, scheme=scheme)


def is_valid_host(host: str) -> bool:
    """Validate a hostname or IP literal."""
    host = (host or "").strip().lower()
    if not host:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    return bool(_DOMAIN_RE.match(host))

