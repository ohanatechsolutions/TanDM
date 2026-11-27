# TanDM — Project Status

**Last updated:** 2026-11-18 (HST). **Repository:** `ohanatechsolutions/TanDM`. **Observed main at remediation start:** `0518c8e1a7d81e07096df92104bee3314a503f9c`. **Development artifact:** PR #1 merged at `07743327e8c1e95f5727e065527291c6d1fc443d`; alpha.2 security/CI changes are in `fix/alpha2-security-release-gates-20261118` pending verification. **Production release:** NO-GO.

| ID / phase | Status | Current truth / next gate |
|---|---|---|
| REQ-001 Authentication | IN PROGRESS | Google OIDC implementation + synthetic sessions; live Google login / UI UAT NOT RUN |
| REQ-002 Inbound Meta | IN PROGRESS | Signed webhook and dedupe tested; live Meta webhook NOT RUN |
| REQ-003 Inbox/search/live updates | IN PROGRESS | REST and EventSource implemented; browser gate blocked by runtime administrator restriction; concurrency gate outstanding |
| REQ-004 Assignments | IN PROGRESS | Server role checks, email outbox implemented; real email requires approved SMTP |
| REQ-005 Notes | IN PROGRESS | API tested; browser UAT blocked by runtime browser restriction |
| REQ-006 Saved replies | IN PROGRESS | API + UI create/use/delete; browser UAT blocked by runtime browser restriction |
| REQ-007 Outbound messages | BLOCKED | Code + adapter tests exist; real Meta app access/scopes/window required for verification |
| REQ-008 Team/color identification | IN PROGRESS | Team roster/revoke and messages show employee; real login/UAT outstanding |
| REQ-009 Email notifications | BLOCKED | Queue/worker contract tested; SMTP server and explicit enablement absent |
| REQ-010 O.T.I.S. AI | BLOCKED | Local read-only API adapter tested synthetically; actual O.T.I.S. model/endpoint not verified |
| REQ-011 Admin audit | IN PROGRESS | API tested; browser review outstanding |
| REQ-012 Security controls | IN PROGRESS | Key negatives covered; independent attack/penetration review NOT RUN |
| REQ-013 UX/accessibility | IN PROGRESS | Responsive static UI implemented; Chromium navigation blocked by administrator restriction; keyboard/screen-reader UAT pending |
| REQ-014 Backup/migrations/rollback | IN PROGRESS | Additive migrations and safe SQLite online backup/verify CLI with tests; isolated manual restore, encrypted backup storage and production rollback rehearsal outstanding |
| REQ-016 Org visibility policies | IN PROGRESS | Admin API/UI and access boundary tested; browser UX UAT outstanding |
| REQ-015 Generic org onboarding | IN PROGRESS | Admin can create additional orgs; protected config maps new Meta channels/tokens; vendor authorization and general SaaS onboarding unverified |
| Phase 00–02 discovery/design | IN PROGRESS | Initial blueprint drafted; owner validation/signoff pending |
| Phase 03 foundations | IN PROGRESS | Local install and CI independent clean-clone check pending |
| Phase 04 implementation | IN PROGRESS | Core local slices coded, not end-to-end live verified |
| Phase 05 QA/security/UAT | IN PROGRESS | Tests run locally; production services and accessibility outstanding |
| Phase 06 release | BLOCKED | No approved deploy/domain/secrets/rollback rehearsal |
| Phase 07 operations | IN PROGRESS | Backup CLI and preliminary operations runbook written; monitoring, retention policy approval, alert exercise and incident tabletop pending |
| Phase 08 web + AI + sync | IN PROGRESS | Web and AI tracks apply; platform security gates incomplete |
| Phase 09 governance | IN PROGRESS | Decision, evidence and status records maintained here |

**Provisional decisions:** Python/FastAPI and SQLite for small self-hosted teams on one local node; client JavaScript + SSE; admin/agent RBAC. Personal Google accounts allowed only on roster. Meta outbound and AI egress default OFF. For product direction, first deployment ICF; later team-wide multi-org configurability is in latest product description. Resolve future commercial/multi-tenant rollout with product owner; do not automatically expose multiple clients on this one installation.

**Critical blockers / owner actions:** real Meta App setup and permissions; Google OAuth client and callback origin; host/TLS/reachability; local O.T.I.S. endpoint/model contract; protected Meta/SMTP secrets; authorized external message test; final privacy/retention decisions and security/release approvals. No paid hosting, public deployment or customer data operations authorized.

**Applicability N/A:** desktop installer (web only); extension manifests/stores (not extension); mobile app store packaging (responsive web only); payments/billing (not in product).

**Next independent action:** run browser smoke in an unrestricted local browser, complete isolated backup restore drill and verify live provider tests with authorized test accounts. Do not deploy before release gate.

**2026-11-18 local evidence:** 30 automated tests passed; live loopback Uvicorn HTTP smoke succeeded; Chromium smoke attempted but blocked by runtime `ERR_BLOCKED_BY_ADMINISTRATOR`; static JS/Python checks passed; shared global `pip check` found unrelated moviepy/Pillow conflict. See `TEST_EVIDENCE.md`.

## Windows alpha request (2026-11-18)

- **REQ-017 executable launcher** — IN PROGRESS. Local Python entrypoint tests and isolated real HTTP self-test pass; GitHub Windows runner PE smoke, installer compatibility, clean Windows verification and code signing NOT YET RUN. Target `v0.1.0-alpha.1`; GitHub release only if CI build and smoke pass.
- Windows prerelease packaging is now **applicable** (previous desktop-installer N/A is superseded). Native Windows installer remains **N/A for this prerelease** because the owner requests a downloadable `.exe` executable, not specifically MSI installation.
- No CI failures existed at audit time; CI/workflow configuration did not exist, so the new Windows workflow creates the first required CI gate.
- The Windows executable is a localhost-only server wrapper; it does not fulfill the remote/phone hosted requirement. Production SaaS release remains NO-GO pending live providers, HTTPS, tenant review, security, browser accessibility and UAT.

**Prior Windows CI defect remediation (2026-11-18):** Initial PR run `44388350586` exposed unclosed SQLite connections in backup and browser test; async pytest dependencies were incomplete. Connection cleanup and `pytest-asyncio` pin added; Windows CI script now explicitly propagates each command's exit code. **NOT VERIFIED** on Windows until a new run passes.

**2026-11-18 current alpha status (independently inspected):** PR #1 is merged. GitHub pre-release `v0.1.0-alpha.1` and genuine `TanDM.exe` plus SHA-256 manifest exist at merged commit `07743327e8c1e95f5727e065527291c6d1fc443d`. The latest inspected Windows job succeeded, while its publication job failed solely because the workflow attempted to recreate the immutable alpha.1 release. A versioned alpha.2 fix branch patches `PyJWT` and `FastAPI`/`Starlette`, adds CI dependency scanning, and corrects immutable release handling; its CI result and alpha.2 artifact are **NOT YET VERIFIED**. Owner Windows testing and real-provider authorizations remain outstanding.

## O.T.I.S. identity alignment — OMNI-ARCH-02

Owner decision OMNI-ARCH-02 (2026-11-27 HST): O.T.I.S. (Ohana Technology Intelligence System), developed by Ohana Tech Solutions, is the sole AI assistant identity powering TanDM. TanDM remains a separate communications application. No separate assistant or model installation is required. Preserve read-only summaries, drafts, workflow suggestions, approved knowledge, assignments, saved replies, explicit human sending and audit. Existing adapter remains OpenAI-compatible and disabled by default. Actual OMNICORE/Jan connection, scoped context isolation and authorization tests remain pending. No direct cloud delegation: any future external AI must use the independently enforced OMNICORE Privacy Gateway after HYB-01–06 approval. Existing remote HTTPS configuration is not authorization to bypass that policy; keep remote AI disabled pending integration. REQ-010 remains BLOCKED for actual integration; no release or completion percentage advanced.
