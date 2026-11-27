# TanDM — Build Blueprint (2026-11-18)

**Publisher:** Ohana Tech Solutions | **Repository:** `ohanatechsolutions/TanDM` | **First customer:** Island Craft Fairs | **Mode:** BUILD | **Product status:** internal development, not released.

## Product and cutline

TanDM unifies Messenger and Instagram direct conversations for support teams, makes ownership and replies accountable, and offers local AI assistance based on approved organization knowledge. The first configuration bootstraps Island Craft Fairs, and authorized administrators can add further isolated organizations. Meta business IDs are bound per organization through operator-controlled environment mappings with separate token key names; this is self-hosted configuration, **not** public SaaS onboarding or Meta business OAuth consent.

**Personas/jobs:** Admin: authorize Google identities, assign and review work, maintain policies, audit activity. Agent: claim an unassigned thread, read incoming messages, add internal notes, use saved replies and send a reviewed business response. Customer: receives messages from the connected business identity, never the employee's personal account.

**V1 required:** authenticated Google access; approved team roster; inbox for Messenger and Instagram; signed webhook ingest; search/filter and live updates; owner assignment; internal notes; saved replies; identity tags on outbound messages; explicit human sending; event audit and administrator metrics; optional assignment-email worker; opt-in local, read-only AI summaries/drafts/automation ideas; approved knowledge articles; mobile-responsive browser UX; secure default config and evidence-based tests. **Not V1:** payments, self-service multi-tenant signup, attachments sending, customer-side automation or auto-replies, native iOS/Android applications, cloud AI without approval, 7-day ads/messaging exceptions, AI tools that send or edit without a human, native Meta-app UI replacement. These exclusions do not discard an explicitly required core capability; broad team onboarding and alternative AI adapters remain planned expansion work.

**Success criteria to validate in ICF pilot (provisional targets, not achieved):** 3 concurrent staff; 95% of valid signed inbound events visible within 10 seconds under normal local connectivity; 0 cross-organization reads in negative tests; zero duplicate Meta sends for repeated identical idempotency keys; no unauthenticated access to inbox; P95 normal API reads < 500 ms at 100 conversations; keyboard usable at 375 px width; response ownership always internally identifiable. No baseline measurements yet.

## Requirements/acceptance and tests

| ID | Priority | Input → expected behavior / acceptance criterion | Evidence target |
|---|---|---|---|
| REQ-001 | P0 | Google OIDC with state/nonce/PKCE and verified email → only roster or verified bootstrap may log in; logout revokes session | TEST-001, TEST-010, browser UAT |
| REQ-002 | P0 | Signed Meta webhook from registered Page/IG → inbound conversation stored; invalid signature or unknown channel ignored/rejected; retry not duplicated | TEST-002, real Meta sandbox |
| REQ-003 | P0 | Authorized agent selects org, search/filter thread → sees its own org messages only, including recent updates | TEST-003, TEST-011, browser UAT |
| REQ-004 | P0 | Assign/reassign/unassign → agent may claim free thread; admin may change ownership; notification queued on actual change | TEST-004, TEST-009 |
| REQ-005 | P1 | Assigned agent/admin submits note → persists privately; unassigned employee denied | TEST-004, browser UAT |
| REQ-006 | P1 | Admin adds/deletes saved reply → agents can insert it into composer; never sends automatically | TEST-005, browser UAT |
| REQ-007 | P0 | Agent/admin explicitly confirms reply → one provider send with Meta business token; repeat key never redelivers; timeout is uncertain, not automatically retried | TEST-006, TEST-007, real Meta sandbox |
| REQ-008 | P1 | Admin edits roster, revokes employee → permissions rechecked server-side and last member cannot self-revoke; outbound messages show sender identity inside TanDM only | TEST-005, TEST-008 |
| REQ-009 | P1 | Configured TLS SMTP worker sends queued assignment notice once; disabled mode is inert; ambiguity stays uncertain | TEST-009, SMTP sandbox |
| REQ-010 | P1 | Admin-approved knowledge + permitted local O.T.I.S. compatible model → summaries/drafts/recommendations returned as unsent text, with prompt/tool boundaries | TEST-012, AI local integration, injection UAT |
| REQ-011 | P1 | Admin overview shows org-scoped counts and redacted audit events, including errors and send results | TEST-008, browser UAT |
| REQ-012 | P1 | HTTPS/session cookies/CSRF/TLS/config and storage protections → invalid origins, unsigned events, forged IDs, expired sessions denied | TEST-003, TEST-008, TEST-013, security review |
| REQ-013 | P1 | User sees connected, reconnecting, empty, error, send-disabled, success and permission denied; keyboard and mobile work | Browser/accessibility UAT |
| REQ-014 | P1 | Backup, schema upgrades, offline/reconnect and recovery documented and verified before release | Migration/restore test, release rehearsal |
| REQ-015 | P2 | Existing admin creates a second organization with isolated members and can bind per-org Meta ID to protected server token key → data never crosses org | TEST-017; live Meta auth still pending |
| REQ-016 | P1 | Admin selects all vs assigned-only scope for agents → other assigned threads are denied in both listing and detail | TEST-015 |

**Organization provisioning:** An authenticated administrator can create another organization with a unique slug and automatically receives only that organization's admin membership. Additional channels are matched by `TANDM_META_CHANNEL_BINDINGS` to an existing org slug and a dedicated `TANDM_CHANNEL_TOKEN_*` process secret. Duplicate ownership of a Meta business ID is rejected before organization creation. The application has no self-service social account OAuth linking, public organization signup, or SaaS billing.

**Behavioral details:** Conversation identity = `(channel_id, customer_id)`; external message uniqueness = `(conversation_id, external_id)`. Server owns roles and provider credentials. Assignee may send and note; admin may send and edit any. Agents can read all threads in their authorized org by default; administrators may switch to own-assigned/unassigned visibility using the org policy and server-side enforcement. Sending is disabled unless operator explicitly sets `TANDM_ENABLE_SENDING=true` and relevant token; last inbound message must be within 24 hours. Human-initiated send action also asks confirmation in UI. Webhook echoes are ignored; successfully sent replies persisted locally. No automatic outbound retry on ambiguous provider response; operator checks Meta and reconciles manually. Duplicate key (UUID v4) returns prior status.

## Screens and states

1. **Login**: Sign in with Google → redirect authorization → session; no roster, expired token or wrong identity → safe error. No fake guest login.
2. **Inbox**: Choose org → All / Unassigned / Assigned / Mine; text search; refresh; live reconnect indicator; zero results; browser offline indicator.
3. **Thread**: Signed inbound messages (customer), outbound message (agent name/color), internal notes, ownership selector; empty, permission denied, failed assignment, and saved state.
4. **Composer**: Explicit confirmation before send; disabled without eligible channel or permission; duplicate-submit prevention; delivery ambiguity requires manual check; saved reply or AI draft insertion never sends automatically.
5. **Admin**: Add/revoke members, create/delete reply templates, edit approved knowledge, review statistics and audit. Mutations have CSRF; deletes use confirmation.
6. **O.T.I.S. panel**: summary / draft / workflow suggestions → read-only text → copy into composer; AI disabled/error/rate limit surfaces action to user.

**UX defaults:** dark charcoal/slate, 44 px target touch areas where feasible; state conveyed by words in addition to color, text safe-rendered with `textContent`; single-column mobile stack; focus rings; timezone formatted by browser local settings. Need measured WCAG 2.2 AA evaluation before release.

## Architecture / data contracts

- Python 3.13 + FastAPI / Pydantic + HTTPX + PyJWT, SQLite WAL-compatible local single-server DB. Minimal no-required-cloud-cost stack; no unattended production scalability claim. Static HTML/CSS/JS with native EventSource, no node build service.
- `tandm/app.py`: settings, schema, OAuth, RBAC, signed webhook, REST endpoints and SSE; `tandm/integrations.py`: Meta, local AI and SMTP external-boundary adapters; `tandm/worker.py`: opt-in single-recipient notification outbox worker; `tandm/static`: responsive workspace; `tests`: synthetic end-to-end HTTP and adapter contract tests.
- Storage: `organizations`, `org_policies`, `users`, `memberships`, `channels`, `conversations`, `messages`, `notes`, `saved_replies`, `sessions`, `oauth_states`, `audit_events`, `outbound_requests`, `notification_outbox`, `knowledge_entries`. Initial forward-additive `user_version=2` migration of original draft `messages` fields. Deploy migrations only after protected backup.
- **Critical flows:** Meta → HTTPS webhook signature + known account validation → transaction insert/dedupe → SSE refresh; agent → authenticated/CSRF/organization/assignment/reply-window check → atomic outbound key reservation → one Meta POST → immutable status/audit → thread update; admin assignment → transaction → email outbox → optional TLS SMTP worker; Google OIDC → ID token signing/audience/issuer/nonce/email verification → allowlisted membership → HTTP-only session.
- Meta send uses `graph.facebook.com/v27.0/{page-id}/messages` for Messenger and `graph.instagram.com/v27.0/{ig-id}/messages` for Instagram Login. Instagram accounts using a Facebook Page login need a different adapter/configuration; not silently interchanged. Requires Meta app review, business authorization, routing/thread control where relevant, and appropriate messaging windows.
- AI: *local-only by default*. `TANDM_AI_URL` must be loopback HTTP or HTTPS; non-loopback AI egress additionally requires explicit `TANDM_AI_REMOTE_APPROVED=true` and operator data-handling approval. Calls OpenAI-compatible `/v1/chat/completions` with only last 30 conversation messages and approved local knowledge; no tool invocation. O.T.I.S. endpoint and model support must be proven on the actual NUC before UAT. Cloud AI opt-in would require explicit data approval and a separate provider adapter.
- Trust boundaries: Internet webhook is untrusted unless HMAC verified; user/browser input is untrusted until session/CSRF/org checks; Meta and O.T.I.S. responses are untrusted and bounded; no provider tokens in browser; SQLite path is on protected host, not exposed via public download. HTTPS is required outside local loopback.
- Public routes: `GET /`, `/static/*`, `/auth/google`, `/auth/callback`, `/health`, `GET/POST /webhooks/meta` (POST signed). Authenticated: `/api/me`, `/api/conversations`, `/api/conversations/{id}`, `/api/team`, `/api/saved-replies`, `/api/knowledge`, `/api/admin/overview`, `/api/stream`. Mutations `POST /assign`, `/notes`, `/send`, `/ai`, plus admin roster/reply/knowledge create/delete. Errors use JSON `detail` and appropriate status.

## Risk, threat and cost register

| ID | Risk, impact | Control/current state |
|---|---|---|
| TH-001 | Unauthorized cross-org/thread access | Server-side membership check; negative tests; further independent audit pre-release |
| TH-002 | Forged/replayed Meta event | Signature HMAC and external-ID dedupe; unknown business id never ingested |
| TH-003 | Double customer response due to retry/race | Unique request key inserted under transaction; uncertain status never automatic resend; manual reconciliation needed |
| TH-004 | Provider secrets/client data leak | Env/OS-secret-store settings, no token in client; TLS; no production data in fixtures |
| TH-005 | AI prompt injection / private-data exfiltration | Read-only model, no tools, local endpoint only by default; AI disabled unless opted in; still requires adversarial testing |
| TH-006 | Stale token/Meta API rule mismatch | Disabled-by-default sending; provider sandbox and review required; thread routing/24h restrictions |
| TH-007 | Lost SQLite DB/host outage | Backup/restore rehearsal required before exposure; single node is a reliability risk |
| TH-008 | Unbounded cost | No billing integration; opt-in SMTP/AI/Meta credentials; no new cloud host or spend authorized |
| TH-009 | SMTP may accept then disconnect | Worker marks uncertain; no ambiguous automatic retry; human reconciliation |

**Data classification:** Customer message content, identifiers and notes = confidential; Google user emails = personal/internal; Meta and Google tokens = secret; redacted event audit = internal. Retention/export/delete and privacy policy approval remain open. Suggested provisional message retention 12 months, audit 12 months, expired session purge daily; not yet implemented/approved. Backup storage must be encrypted and outside app credential reach.

## Milestones and gates

- **M0 foundation:** inspect actual repo, define config, source, tests, reproducible local HTTP; gate tests and doc traceability.
- **M1 shared inbound:** signed Meta webhook → persisted inbox → searching, membership and notes; gate synthetic positive/negative tests, realistic Meta sandbox.
- **M2 collaboration:** roles, assignment, saved replies, tags, org provisioning and visibility policies, admin audits, notification outbox; gate tests and browser walkthrough.
- **M3 customer sending:** business Meta Send API, human confirmation, window/role limits and idempotency; gate provider sandbox send/failed/retry and permission approval.
- **M4 local intelligence:** approved knowledge, O.T.I.S. read-only summarization/drafting, permission/rate limits; gate actual local O.T.I.S. test and prompt-injection safety cases.
- **M5 release readiness:** Meta/Google/SMTP production credentials & scopes, independent security/UX/accessibility review, load and restore tests, HTTPS remote hosting, incident + backup plan and owner GO decision. **No deploy without approval.**

**Owner approvals:** production domain/TLS/network exposure, exact Meta business accounts and permissions, Google OAuth client and callback domain, use of SMTP credentials/sender, outbound enablement, employee privacy/retention policy, authorized production AI data handling, budget ceiling and final release GO. N/A: Windows installer, browser extension submission, app-store distribution, payment processing—TanDM is a web application without those platforms/features.

## Test ID map (actual local test functions)

| Test ID | Requirement | Automated test or verification step |
|---|---|---|
| TEST-001 | REQ-001 | `tests/test_auth_migration.py::test_verified_google_oidc_bootstrap_and_replayed_state` |
| TEST-002 | REQ-002 | `tests/test_app.py::test_webhook_verify_signature_dedupe_and_both_channels` |
| TEST-003 | REQ-003,012 | `tests/test_app.py::test_google_not_configured_and_auth_required` |
| TEST-004 | REQ-004,005 | `tests/test_app.py::test_assign_notes_and_role_enforcement` |
| TEST-005 | REQ-006,008 | `tests/test_app.py::test_admin_controls_team_replies_and_cross_org_denial` |
| TEST-006 | REQ-007 | `tests/test_workflows.py::test_customer_send_success_and_exactly_once` |
| TEST-007 | REQ-007 | `tests/test_workflows.py::test_provider_rejection_and_ambiguous_delivery_are_not_retried` |
| TEST-008 | REQ-008,011,012 | `tests/test_workflows.py::test_admin_dashboard_revocation_and_org_separation` |
| TEST-009 | REQ-009 | `tests/test_workflows.py::test_opt_in_email_worker_never_auto_sends_after_unknown_failure` |
| TEST-010 | REQ-001 | `tests/test_auth_migration.py::test_unapproved_google_account_cannot_bootstrap` |
| TEST-011 | REQ-003 | `tests/test_workflows.py::test_search_earlier_conversation_history_not_only_last_preview` |
| TEST-012 | REQ-010 | `tests/test_workflows.py::test_approved_knowledge_ai_and_read_only_response` |
| TEST-013 | REQ-012 | `tests/test_app.py::test_logout_origin_and_session_expiry` |
| TEST-014 | REQ-014 | `tests/test_auth_migration.py::test_forward_migration_and_isolated_backup_restore` |
| TEST-015 | REQ-016 | `tests/test_workflows.py::test_admin_visibility_policy_blocks_agents_from_some_threads` |
| TEST-016 | REQ-010 | `tests/test_workflows.py::test_ai_remote_data_egress_requires_explicit_opt_in` |
| TEST-017 | REQ-015 | `tests/test_workflows.py::test_create_organization_requires_admin_and_preserves_isolation`; `test_configured_channel_bindings_and_token_isolation`; `test_conflicting_meta_business_id_blocks_org_creation` |
| TEST-018 | REQ-013 | `tests/browser_smoke.py` — attempted but browser navigation BLOCKED by host administrator policy |

All remaining tests in `tests/` also run under `pytest -q`. Actual live Meta/Google/SMTP/O.T.I.S. tests and production deployment gates remain separate, unrun requirements.

## O.T.I.S. identity alignment — OMNI-ARCH-02

Owner decision OMNI-ARCH-02 (2026-11-27 HST): O.T.I.S. (Ohana Technology Intelligence System), developed by Ohana Tech Solutions, is the sole AI assistant identity powering TanDM. TanDM remains a separate communications application. No separate assistant or model installation is required. Preserve read-only summaries, drafts, workflow suggestions, approved knowledge, assignments, saved replies, explicit human sending and audit. Existing adapter remains OpenAI-compatible and disabled by default. Actual OMNICORE/Jan connection, scoped context isolation and authorization tests remain pending. No direct cloud delegation: any future external AI must use the independently enforced OMNICORE Privacy Gateway after HYB-01–06 approval. Existing remote HTTPS configuration is not authorization to bypass that policy; keep remote AI disabled pending integration.
