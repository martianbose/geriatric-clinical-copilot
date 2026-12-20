from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.contracts.handoff import Department, DiagnosticSupportBrief

GENESIS_HASH = "0" * 64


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
    prev_hash: str
    entry_hash: str


def _compute_entry_hash(payload: dict[str, object]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class AuditLedger:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _last_hash(self) -> str:
        if not self.path.exists():
            return GENESIS_HASH
        lines = [ln for ln in self.path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if not lines:
            return GENESIS_HASH
        last = json.loads(lines[-1])
        return str(last.get("entry_hash", GENESIS_HASH))

    def record(
        self,
        brief: DiagnosticSupportBrief,
        *,
        actor_department: Department,
        actor_role: str,
        action: str,
        override_reason: str | None = None,
    ) -> AuditEntry:
        prev_hash = self._last_hash()
        body: dict[str, object] = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "correlation_id": brief.correlation_id,
            "actor_department": actor_department,
            "actor_role": actor_role,
            "action": action,
            "override_reason": override_reason,
            "blocked_auto_merge": brief.blocked_auto_merge,
            "policy_versions": dict(brief.policy_versions),
            "prev_hash": prev_hash,
        }
        entry_hash = _compute_entry_hash(body)
        entry = AuditEntry(
            timestamp_utc=str(body["timestamp_utc"]),
            correlation_id=brief.correlation_id,
            actor_department=actor_department,
            actor_role=actor_role,
            action=action,
            override_reason=override_reason,
            blocked_auto_merge=brief.blocked_auto_merge,
            policy_versions=dict(brief.policy_versions),
            prev_hash=prev_hash,
            entry_hash=entry_hash,
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(entry)) + "\n")
        return entry

    def read_by_correlation_id(self, correlation_id: str) -> list[dict[str, object]]:
        if not self.path.exists():
            return []
        rows: list[dict[str, object]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("correlation_id") == correlation_id:
                rows.append(item)
        return rows

    def verify_chain(self) -> tuple[bool, int, str | None]:
        if not self.path.exists():
            return True, 0, None
        lines = [ln for ln in self.path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        expected_prev = GENESIS_HASH
        for idx, line in enumerate(lines):
            row = json.loads(line)
            if row.get("prev_hash") != expected_prev:
                return False, idx, f"prev_hash mismatch at line {idx}"
            body = {k: v for k, v in row.items() if k != "entry_hash"}
            recomputed = _compute_entry_hash(body)
            if recomputed != row.get("entry_hash"):
                return False, idx, f"entry_hash mismatch at line {idx}"
            expected_prev = str(row["entry_hash"])
        return True, len(lines), None


class SQLiteAuditLedger:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_utc TEXT NOT NULL,
                    correlation_id TEXT NOT NULL,
                    actor_department TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    override_reason TEXT,
                    blocked_auto_merge INTEGER NOT NULL,
                    policy_versions_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_corr_id ON audit_entries(correlation_id)")

    def record(
        self,
        brief: DiagnosticSupportBrief,
        *,
        actor_department: Department,
        actor_role: str,
        action: str,
        override_reason: str | None = None,
    ) -> AuditEntry:
        with self._connect() as conn:
            last = conn.execute("SELECT entry_hash FROM audit_entries ORDER BY id DESC LIMIT 1").fetchone()
            prev_hash = str(last["entry_hash"]) if last else GENESIS_HASH
            ts = datetime.now(timezone.utc).isoformat()
            policy_versions = dict(brief.policy_versions)
            body: dict[str, object] = {
                "timestamp_utc": ts,
                "correlation_id": brief.correlation_id,
                "actor_department": actor_department,
                "actor_role": actor_role,
                "action": action,
                "override_reason": override_reason,
                "blocked_auto_merge": brief.blocked_auto_merge,
                "policy_versions": policy_versions,
                "prev_hash": prev_hash,
            }
            entry_hash = _compute_entry_hash(body)
            conn.execute(
                """
                INSERT INTO audit_entries (
                    timestamp_utc, correlation_id, actor_department, actor_role,
                    action, override_reason, blocked_auto_merge, policy_versions_json,
                    prev_hash, entry_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    brief.correlation_id,
                    actor_department,
                    actor_role,
                    action,
                    override_reason,
                    int(brief.blocked_auto_merge),
                    json.dumps(policy_versions, sort_keys=True),
                    prev_hash,
                    entry_hash,
                ),
            )
        return AuditEntry(
            timestamp_utc=ts,
            correlation_id=brief.correlation_id,
            actor_department=actor_department,
            actor_role=actor_role,
            action=action,
            override_reason=override_reason,
            blocked_auto_merge=brief.blocked_auto_merge,
            policy_versions=policy_versions,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
        )

    def read_by_correlation_id(self, correlation_id: str) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_entries WHERE correlation_id = ? ORDER BY id ASC",
                (correlation_id,),
            ).fetchall()
        out: list[dict[str, object]] = []
        for r in rows:
            out.append(
                {
                    "timestamp_utc": r["timestamp_utc"],
                    "correlation_id": r["correlation_id"],
                    "actor_department": r["actor_department"],
                    "actor_role": r["actor_role"],
                    "action": r["action"],
                    "override_reason": r["override_reason"],
                    "blocked_auto_merge": bool(r["blocked_auto_merge"]),
                    "policy_versions": json.loads(r["policy_versions_json"]),
                    "prev_hash": r["prev_hash"],
                    "entry_hash": r["entry_hash"],
                }
            )
        return out

    def verify_chain(self) -> tuple[bool, int, str | None]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM audit_entries ORDER BY id ASC").fetchall()
        expected_prev = GENESIS_HASH
        for idx, r in enumerate(rows):
            if r["prev_hash"] != expected_prev:
                return False, idx, f"prev_hash mismatch at row {idx}"
            body: dict[str, object] = {
                "timestamp_utc": r["timestamp_utc"],
                "correlation_id": r["correlation_id"],
                "actor_department": r["actor_department"],
                "actor_role": r["actor_role"],
                "action": r["action"],
                "override_reason": r["override_reason"],
                "blocked_auto_merge": bool(r["blocked_auto_merge"]),
                "policy_versions": json.loads(r["policy_versions_json"]),
                "prev_hash": r["prev_hash"],
            }
            if _compute_entry_hash(body) != r["entry_hash"]:
                return False, idx, f"entry_hash mismatch at row {idx}"
            expected_prev = str(r["entry_hash"])
        return True, len(rows), None
