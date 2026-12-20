from __future__ import annotations

import hmac
import os
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

from app.audit.ledger import AuditLedger
from app.contracts.handoff import Department, DiagnosticSupportBrief
from app.departments.base import DepartmentContext
from app.guardrails.reconciler import ReconciliationInput, Vitals
from app.guardrails.router import build_diagnostic_brief

Role = Literal["clinician", "pharmacist", "nurse", "admin"]
ALLOWED_ROLES: set[str] = {"clinician", "pharmacist", "nurse", "admin"}


class VitalsModel(BaseModel):
    spo2_pct: float
    systolic_bp: int
    heart_rate: int
    temp_c: float


class ContextModel(BaseModel):
    egfr_ml_min: float | None = None
    has_baseline_ecg: bool | None = None
    anticoagulated: bool = False
    contrast_planned: bool = False


class ReconcileRequest(BaseModel):
    correlation_id: str = Field(min_length=1)
    primary_department: Department = "geriatrics"
    patient_age: int = Field(ge=0, le=125)
    chief_complaint_note: str
    current_meds: list[str] = Field(default_factory=list)
    reported_meds: list[str] = Field(default_factory=list)
    allergies_documented: bool
    known_allergies: list[str] = Field(default_factory=list)
    vitals: VitalsModel | None = None
    context: ContextModel = Field(default_factory=ContextModel)
    action: str = "reconcile_requested"
    override_reason: str | None = None


def verify_auth(
    authorization: str | None = Header(default=None),
    x_actor_role: str | None = Header(default=None),
) -> str:
    expected_token = os.getenv("CLINICAL_API_TOKEN", "dev-local-token")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(token, expected_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid bearer token")
    if x_actor_role not in ALLOWED_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or missing X-Actor-Role")
    return x_actor_role


def create_app(ledger_path: Path | None = None) -> FastAPI:
    api = FastAPI(title="Geriatric & Multi-Department Clinical Copilot", version="0.3.0")
    resolved_ledger = ledger_path or Path(os.getenv("AUDIT_LEDGER_PATH", "audit_log.jsonl"))
    ledger = AuditLedger(resolved_ledger)

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": "0.3.0"}

    @api.post("/reconcile", response_model=DiagnosticSupportBrief)
    def reconcile(req: ReconcileRequest, actor_role: str = Depends(verify_auth)) -> DiagnosticSupportBrief:
        payload = ReconciliationInput(
            patient_age=req.patient_age,
            chief_complaint_note=req.chief_complaint_note,
            current_meds=req.current_meds,
            reported_meds=req.reported_meds,
            allergies_documented=req.allergies_documented,
            known_allergies=req.known_allergies,
            vitals=Vitals(**req.vitals.model_dump()) if req.vitals else None,
        )
        ctx = DepartmentContext(**req.context.model_dump())
        brief = build_diagnostic_brief(
            payload,
            correlation_id=req.correlation_id,
            primary_department=req.primary_department,
            context=ctx,
        )
        ledger.record(
            brief,
            actor_department=req.primary_department,
            actor_role=actor_role,
            action=req.action,
            override_reason=req.override_reason,
        )
        return brief

    return api


app = create_app()
