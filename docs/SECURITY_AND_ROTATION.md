# Security, RBAC & Token Rotation

## Role Scopes
| Role | `reconcile` | `read_brief` | `override` | `verify_audit` |
|---|---|---|---|---|
| `nurse` | Yes | Yes | No | No |
| `clinician` | Yes | Yes | Yes | No |
| `pharmacist` | Yes | Yes | Yes | No |
| `admin` | Yes | Yes | Yes | Yes |

## Fail-Closed Token Policy
- `CLINICAL_API_TOKEN` is required at runtime; missing configuration returns `503 Service Unavailable`.
- `ALLOW_INSECURE_DEV_TOKEN=1` is strictly for local developer sandboxes and must never be set in staging or production.

## Zero-Downtime Token Rotation
1. Generate a high-entropy token (`openssl rand -hex 32`) and stage it in your secret manager.
2. Deploy with dual-accept support (or drain in-flight requests on the API container) and update `CLINICAL_API_TOKEN`.
3. Verify `/health`, `/reconcile`, `/briefs/{correlation_id}`, and `/audit/verify` with the new token.
4. Revoke the prior token and confirm old requests return `403 Forbidden`.
