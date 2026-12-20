from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Protocol

from app.audit.ledger import AuditEntry, GENESIS_HASH
from app.contracts.handoff import Department, DiagnosticSupportBrief


class PostgresCursor(Protocol):
    def execute(self, query: str, params: tuple[Any, ...] = ()) -> Any: ...
    def fetchone(self) -> Any: ...
    def fetchall(self) -> list[Any]: ...


class PostgresConnection(Protocol):
    def cursor(self) -> PostgresCursor: ...
    def commit(self) -> None: ...


def _compute_entry_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class PostgresAuditLedger:
    """Hash-chained audit ledger backed by any PEP-249/psycopg-compatible connection."""

    def __init__(self, conn: PostgresConnection) -> None:
        self.conn = conn
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_entries (
                id SERIAL PRIMARY KEY,
                timestamp_utc TEXT NOT NULL,
                correlation_id TEXT NOT NULL,
                actor_department TEXT NOT NULL,
                actor_role TEXT NOT NULL,
                action TEXT NOT NULL,
                override_reason TEXT,
                blocked_auto_merge BOOLEAN NOT NULL,
                policy_versions_json TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL
            )
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_pg_audit_corr_id ON audit_entries(correlation_id)")
        self.conn.commit()

    def record(
        self,
        brief: DiagnosticSupportBrief,
        *,
        actor_department: Department,
        actor_role: str,
        action: str,
        override_reason: str | None = None,
    ) -> AuditEntry:
        cur = self.conn.cursor()
        cur.execute("SELECT entry_hash FROM audit_entries ORDER BY id DESC LIMIT 1")
        last = cur.fetchone()
        prev_hash = str(last[0]) if last else GENESIS_HASH

        ts = datetime.now(timezone.utc).isoformat()
        policy_versions = dict(brief.policy_versions)
        body: dict[str, Any] = {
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
        cur.execute(
            """
            INSERT INTO audit_entries (
                timestamp_utc, correlation_id, actor_department, actor_role,
                action, override_reason, blocked_auto_merge, policy_versions_json,
                prev_hash, entry_hash
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                ts,
                brief.correlation_id,
                actor_department,
                actor_role,
                action,
                override_reason,
                brief.blocked_auto_merge,
                json.dumps(policy_versions, sort_keys=True),
                prev_hash,
                entry_hash,
            ),
        )
        self.conn.commit()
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

    def read_by_correlation_id(self, correlation_id: str) -> list[dict[str, Any]]:
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT timestamp_utc, correlation_id, actor_department, actor_role,
                   action, override_reason, blocked_auto_merge, policy_versions_json,
                   prev_hash, entry_hash
            FROM audit_entries
            WHERE correlation_id = %s
            ORDER BY id ASC
            """,
            (correlation_id,),
        )
        rows = cur.fetchall()
        return [
            {
                "timestamp_utc": r[0],
                "correlation_id": r[1],
                "actor_department": r[2],
                "actor_role": r[3],
                "action": r[4],
                "override_reason": r[5],
                "blocked_auto_merge": bool(r[6]),
                "policy_versions": json.loads(r[7]),
                "prev_hash": r[8],
                "entry_hash": r[9],
            }
            for r in rows
        ]

    def verify_chain(self) -> tuple[bool, int, str | None]:
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT timestamp_utc, correlation_id, actor_department, actor_role,
                   action, override_reason, blocked_auto_merge, policy_versions_json,
                   prev_hash, entry_hash
            FROM audit_entries
            ORDER BY id ASC
            """
        )
        rows = cur.fetchall()
        expected_prev = GENESIS_HASH
        for idx, r in enumerate(rows):
            if r[8] != expected_prev:
                return False, idx, f"prev_hash mismatch at row {idx}"
            body: dict[str, Any] = {
                "timestamp_utc": r[0],
                "correlation_id": r[1],
                "actor_department": r[2],
                "actor_role": r[3],
                "action": r[4],
                "override_reason": r[5],
                "blocked_auto_merge": bool(r[6]),
                "policy_versions": json.loads(r[7]),
                "prev_hash": r[8],
            }
            if _compute_entry_hash(body) != r[9]:
                return False, idx, f"entry_hash mismatch at row {idx}"
            expected_prev = str(r[9])
        return True, len(rows), None
