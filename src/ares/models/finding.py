"""Finding data model."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Finding:
    """A security finding discovered during assessment."""
    title: str
    severity: str  # critical, high, medium, low, info
    target: str = ""
    type: str = "vulnerability"  # vulnerability, misconfiguration, information
    tool: str = ""
    evidence: str = ""
    description: str = ""
    risk: str = ""
    impact: str = ""
    recommendation: str = ""
    references: list[str] = field(default_factory=list)
    cvss_score: float = 0.0
    cve_ids: list[str] = field(default_factory=list)
    cwe_ids: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    metadata: dict[str, Any] = field(default_factory=dict)
    confidence: str = "medium"  # high, medium, low

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "severity": self.severity,
            "target": self.target,
            "type": self.type,
            "tool": self.tool,
            "evidence": self.evidence,
            "description": self.description,
            "risk": self.risk,
            "impact": self.impact,
            "recommendation": self.recommendation,
            "references": self.references,
            "cvss_score": self.cvss_score,
            "cve_ids": self.cve_ids,
            "cwe_ids": self.cwe_ids,
            "tags": self.tags,
            "timestamp": self.timestamp,
            "confidence": self.confidence,
        }
