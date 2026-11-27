# Changelog

## Unreleased — 2026-11-27 HST

- OMNI-ARCH-02 / REQ-010: O.T.I.S. is the sole AI identity powering TanDM; updated panel label, scoped read-only system prompt and contract test. Separate assistant setup N/A; real inference integration remains unverified. No deployment or live connections enabled.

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

### v0.1.0-alpha.2 — Windows testing candidate (verification pending)
- Upgraded vulnerable PyJWT 2.13.0 to 2.15.1 and FastAPI/Starlette to patched versions; required regression and vulnerability checks are part of the build gate.
- Added a pinned pip-audit check and JavaScript syntax check in Windows CI.
- Made prerelease publishing version-aware and immutable; existing tags are never overwritten.
- Changed the release job to rebuild and verify directly, avoiding the exhausted Actions artifact storage quota without deleting user artifacts.
- Expanded packaging, cache, local logs and IDE exclusions.
- Preserved disabled-by-default customer sending and AI integrations.
- No full production readiness or external provider approval is implied.

### Windows pre-release candidate (initial alpha.1)
- Added x64 PyInstaller single-file test launcher with a loopback-only HTTP server, persistent per-user SQLite directory, and on-demand browser launch.
- Added isolated packaged HTTP/asset/authorization smoke, PE/COFF architecture and SHA-256 validator, and CI Windows/Playwright prerelease gate.
- No customer send, production deployment or external AI access was enabled by this packaging work.