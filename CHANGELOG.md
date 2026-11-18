# Changelog

## Unreleased — 2026-11-18

- Built initial FastAPI/SQLite TanDM web workspace with verified-webhook ingestion, approved Google roster, assignments, internal notes, saved replies and role-controlled admin area.
- Added explicit Meta sending with per-request idempotency and uncertain-delivery safety, business-identity-only reply recording.
- Added opt-in TLS SMTP assignment outbox worker and opt-in local Jarvis-compatible read-only AI adapter with administrator-curated policy knowledge.
- Added multi-organization admin creation and protected per-channel Meta token environment bindings with tenant-isolation tests.
- Added administrator-configurable organization employee visibility (all threads vs own/unassigned), enforced on server.
- Added explicit approval guard before routing AI to remote HTTPS endpoints.
- Added live SSE refresh, responsive employee color tags, secure defaults, local test fixtures, build and release records.
- **Not released**: live Google, Meta, SMTP and Jarvis integration testing and operator signoff remain outstanding.

### 2026-11-18 — Operations slice
- Added SQLite online backup/verification CLI that never overwrites an existing destination, with integrity and non-TanDM rejection checks. Added isolated operator runbook and automated CLI tests.