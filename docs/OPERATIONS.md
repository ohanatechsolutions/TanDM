# TanDM — self-hosted operations and recovery (draft, 2026-11-18)

**Status: NOT RELEASE-READY.** First deployment remains an owner-approved, HTTPS-protected host with narrowly scoped Google and Meta access. No external automation, cleanup or cloud backup is enabled by this file.

## Roles and access

- The service operator owns TLS, OS patching, port/firewall boundaries, secret rotation and restart supervision.
- A TanDM organization administrator manages internal membership and explicit channel bindings, but cannot elevate OS service privileges through the browser.
- Production SQLite files, SMTP credentials, Meta tokens and Google OAuth secrets belong to an OS account with the minimum permissions required. Do not commit them, email them, or place them in web-visible folders.
- A source checkout and a backup are **not** a working disaster recovery procedure until an isolated restore rehearsal succeeds.

## Online backup (non-destructive)

Run on the application host, as the TanDM service owner, with a separate protected backup directory already created. Use an unused unique destination path. The command reads the active SQLite database using the SQLite online backup API and verifies the copy. It will **refuse to overwrite** an existing path. It requires the backup directory filesystem to support hard links (use a suitable local filesystem, then replicate the verified output separately under an approved policy). Backups contain confidential customer data; encrypt and limit access to any replicated copies.

```bash
python -m tandm.backup --source instance/tandm.sqlite3 --destination /private/backups/tandm-YYYYMMDD-HHMMSS.sqlite3
python -m tandm.backup --verify /private/backups/tandm-YYYYMMDD-HHMMSS.sqlite3
```

The literal `YYYYMMDD-HHMMSS` above is an example naming convention, not an automatic filename generator; substitute your unique date and time. A failed operation is nonzero and does not replace the source DB or a prior successful backup. For operational assurance, ensure destination access is limited to the service operator and restore operator. Backups published from this CLI have owner-only mode where supported (POSIX); review Windows ACLs separately.

**Proposed cadence, awaiting owner acceptance:** daily encrypted local backup and a separate offline/encrypted copy, with 7 daily and 4 weekly restore points. No scheduled job or retention deletion is created automatically, and no cloud storage is authorized. Monitor backup exit code, integrity check and available disk; alert operators on failure.

## Isolated restore drill (do not run against live DB)

1. Stop/disable integrations in a **separate test environment**, not production. Provision an isolated private test directory.
2. Copy a verified backup into the isolated directory, e.g. `cp /private/backups/tandm-...sqlite3 /private/restore-test/tandm.sqlite3` (use an OS-supported copying command on Windows).
3. Run `python -m tandm.backup --verify /private/restore-test/tandm.sqlite3` and `sqlite3 /private/restore-test/tandm.sqlite3 'PRAGMA integrity_check;'` if `sqlite3` CLI exists.
4. Point a **separate test process** to that copied DB via `TANDM_DATABASE` with `TANDM_ENABLE_SENDING=false`, `TANDM_SMTP_ENABLED=false`, and `TANDM_ENABLE_AI=false`. Restrict its port to loopback. Check orgs, scoped conversations and metadata with non-production test accounts only.
5. Record timestamp, source commit/version, backup checksum, verification result, operator, non-production process, errors and time-to-restore. Destroy the copied restore test only under the authorized test-data policy.

Production restore requires explicit owner authorization: stop application and worker, retain the original DB for investigation, record deployment commit, restore only a reviewed backup, and verify schema compatibility and the absence of newly queued outbound effects before enabling integrations. Do not silently roll a database backward; that can create message-sync ambiguity and duplicated external actions.

## Health and incident response

- `/health` exposes service liveness but does not prove Meta, SMTP or O.T.I.S. health. Monitor webhook delivery failures, age of unprocessed assignment emails, SQLite disk usage and application errors without logging customer-message content or raw tokens.
- If a token is exposed: disable sending/AI/email as appropriate, revoke the provider token, rotate credentials, evaluate data access and reinstate only after security review.
- If Meta delivery becomes uncertain: stop retrying the same message manually, reconcile outbound state with Meta, then decide on any resend. The database log is not proof of delivery.
- If the backup check fails or disk is full: stop automated backup attempts, protect the last known good backup, inspect disk and error cause, then rerun and verify. Never delete backups automatically to make room without a documented retention approval.

## Approvals required before initial live use

Confirmed Meta app scopes and callback/webhook subscriptions; verified Google OAuth client and employee roster; trusted HTTPS origin and reverse proxy; protected secrets; approved AI data handling; approved external message/email test scope; completed browser accessibility and security QA; tested data restore and rollback; production operator and incident contact; owner release signoff. Until then the release gate is **NO-GO**.

## O.T.I.S. identity alignment — OMNI-ARCH-02

Owner decision OMNI-ARCH-02 (2026-11-27 HST): O.T.I.S. (Ohana Technology Intelligence System), developed by Ohana Tech Solutions, is the sole AI assistant identity powering TanDM. TanDM remains a separate communications application. No separate assistant or model installation is required. Preserve read-only summaries, drafts, workflow suggestions, approved knowledge, assignments, saved replies, explicit human sending and audit. Existing adapter remains OpenAI-compatible and disabled by default. Actual OMNICORE/Jan connection, scoped context isolation and authorization tests remain pending. No direct cloud delegation: any future external AI must use the independently enforced OMNICORE Privacy Gateway after HYB-01–06 approval. Existing remote HTTPS configuration is not authorization to bypass that policy; keep remote AI disabled pending integration.
