"""Assessment result models — structured outcomes of a run."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ares.models.finding import Finding
from ares.models.target import Target

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


@dataclass
class StageResult:
    """Outcome of a single pipeline stage."""

    name: str
    status: str = "pending"  # pending, running, success, skipped, failed
    started_at: str = ""
    finished_at: str = ""
    duration: float = 0.0
    tool: str = ""
    command: str = ""
    output: str = ""
    findings: list[Finding] = field(default_factory=list)
    error: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration": self.duration,
            "tool": self.tool,
            "command": self.command,
            "output": self.output,
            "findings": [f.to_dict() for f in self.findings],
            "error": self.error,
        }


@dataclass
class AssessmentResult:
    """Full result of an assessment run, ready for reporting."""

    target: Target
    session_id: str = ""
    started_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    finished_at: str = ""
    duration: float = 0.0
    stages: list[StageResult] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    summary: str = ""
    errors: list[str] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Aggregation
    # ------------------------------------------------------------------

    def add_finding(self, finding: Finding) -> None:
        self.findings.append(finding)

    def merge_findings(self, findings: list[Finding]) -> None:
        self.findings.extend(findings)

    def add_stage(self, stage: StageResult) -> None:
        self.stages.append(stage)

    def count_by_severity(self) -> dict[str, int]:
        counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
        for finding in self.findings:
            sev = finding.severity.lower()
            if sev in counts:
                counts[sev] += 1
        return counts

    def findings_by_severity(self) -> list[Finding]:
        return sorted(
            self.findings,
            key=lambda f: SEVERITY_ORDER.get(f.severity.lower(), 99),
        )

    def completed(self) -> None:
        self.finished_at = datetime.utcnow().isoformat()
        if self.started_at:
            try:
                start = datetime.fromisoformat(self.started_at)
                end = datetime.fromisoformat(self.finished_at)
                self.duration = (end - start).total_seconds()
            except ValueError:
                self.duration = 0.0

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "target": self.target.to_dict(),
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration": self.duration,
            "stages": [s.to_dict() for s in self.stages],
            "findings": [f.to_dict() for f in self.findings],
            "summary": self.summary,
            "errors": self.errors,
            "severity_counts": self.count_by_severity(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AssessmentResult":
        result = cls(
            target=Target(raw=data.get("target", {}).get("raw", "")),
            session_id=data.get("session_id", ""),
            started_at=data.get("started_at", ""),
            finished_at=data.get("finished_at", ""),
            duration=data.get("duration", 0.0),
            summary=data.get("summary", ""),
            errors=list(data.get("errors", [])),
        )
        for stage_data in data.get("stages", []):
            stage = StageResult(
                name=stage_data.get("name", ""),
                status=stage_data.get("status", "skipped"),
                started_at=stage_data.get("started_at", ""),
                finished_at=stage_data.get("finished_at", ""),
                duration=stage_data.get("duration", 0.0),
                tool=stage_data.get("tool", ""),
                command=stage_data.get("command", ""),
                output=stage_data.get("output", ""),
                error=stage_data.get("error", ""),
                findings=[
                    Finding(
                        title=f.get("title", ""),
                        severity=f.get("severity", "info"),
                        target=f.get("target", ""),
                        type=f.get("type", "vulnerability"),
                        tool=f.get("tool", ""),
                        evidence=f.get("evidence", ""),
                        description=f.get("description", ""),
                        risk=f.get("risk", ""),
                        impact=f.get("impact", ""),
                        recommendation=f.get("recommendation", ""),
                        references=list(f.get("references", [])),
                        cvss_score=f.get("cvss_score", 0.0),
                        cve_ids=list(f.get("cve_ids", [])),
                        cwe_ids=list(f.get("cwe_ids", [])),
                        tags=list(f.get("tags", [])),
                        timestamp=f.get("timestamp", ""),
                        confidence=f.get("confidence", "medium"),
                    )
                    for f in stage_data.get("findings", [])
                ],
            )
            result.add_stage(stage)
        for finding_data in data.get("findings", []):
            result.add_finding(
                Finding(
                    title=finding_data.get("title", ""),
                    severity=finding_data.get("severity", "info"),
                    target=finding_data.get("target", ""),
                    type=finding_data.get("type", "vulnerability"),
                    tool=finding_data.get("tool", ""),
                    evidence=finding_data.get("evidence", ""),
                    description=finding_data.get("description", ""),
                    risk=finding_data.get("risk", ""),
                    impact=finding_data.get("impact", ""),
                    recommendation=finding_data.get("recommendation", ""),
                    references=list(finding_data.get("references", [])),
                    cvss_score=finding_data.get("cvss_score", 0.0),
                    cve_ids=list(finding_data.get("cve_ids", [])),
                    cwe_ids=list(finding_data.get("cwe_ids", [])),
                    tags=list(finding_data.get("tags", [])),
                    timestamp=finding_data.get("timestamp", ""),
                    confidence=finding_data.get("confidence", "medium"),
                )
            )
        return result

