from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.contracts.handoff import Department, DiagnosticSupportBrief


@dataclass(frozen=True)
class AuditEntry:
    timestamp_utc: str
    correlation_id: str
    actor_department: Department
    actor_role: str
    action: str
    override_reason: str | None
    blocked_auto_merge: bool
    policy_versions: dict[str, str]


class AuditLedger:
    def __init__(self, path: Path) -> None:
        self.path = path

    def record(
        self,
        brief: DiagnosticSupportBrief,
        *,
        actor_department: Department,
        actor_role: str,
        action: str,
        override_reason: str | None = None,
    ) -> AuditEntry:
        entry = AuditEntry(
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            correlation_id=brief.correlation_id,
            actor_department=actor_department,
            actor_role=actor_role,
            action=action,
            override_reason=override_reason,
            blocked_auto_merge=brief.blocked_auto_merge,
            policy_versions=dict(brief.policy_versions),
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(entry)) + "\n")
        return entry
