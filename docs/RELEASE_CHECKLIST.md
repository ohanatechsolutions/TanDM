# TanDM — Release Gate

**Version:** alpha.1 published; alpha.2 under verification, production unreleased | **Status:** **NO-GO** | **Release owner:** Ohana Tech Solutions (specific approving person unrecorded)

- [ ] Confirm product cutline, verified Google login and approved team authorization.
- [ ] Verify Meta scopes/app review, conversation routing, webhook subscription and permissioned sandbox sends on both providers and each configured organization.
- [ ] Independently review new-organization signup policy, per-channel token custody, revoked scopes and tenant-isolation tests.
- [ ] Verify idempotency and uncertain-send reconciliation with actual Meta responses.
- [ ] Verify SMTP, local O.T.I.S. and data-handling consent on authorized devices.
- [ ] Complete security/privacy review, no critical/high findings, malicious input tests, token rotation/revocation.
- [ ] Complete real browser/mobile, keyboard/screen-reader, load/latency/concurrent user tests and UAT.
- [ ] Approve retention/export/deletion policy, monitoring, incident on-call and cost ceiling.
- [ ] Take protected backup; dry-run migration/restore and rollback; verify TLS/cookies/reverse proxy and host firewall.
- [ ] Verify production build/config, health, service restart, secret-inventory, checksum and clean deployment.
- [ ] Record product/security/operations human GO signoffs and explicit authorization before public deploy or live outbound messages.

**N/A (reason):** native Windows installer/MSI (the requested alpha is a standalone local executable), browser extension pack, native mobile app store signing, and payments. A Windows alpha.1 GitHub pre-release exists, but it is not a production or multi-device web release. Hosting is not free by assumption—owner must confirm permitted network and any provider costs.

## Windows x64 testing alpha gate (distinct from production GO/NO-GO)

- [ ] Windows-hosted Actions suite and real Chromium browser smoke PASS (view run logs).
- [ ] PyInstaller finishes and produces a genuine PE32+ x64 `TanDM.exe` with embedded browser assets.
- [ ] `TanDM.exe --version` and `--self-test` both pass on Windows runner; SHA-256 attached.
- [ ] Exact pre-release tag and asset verified via GitHub Releases API.
- [ ] Independent Windows 11 clean-device run and owner acceptance (may follow pre-release publication; no production use before signoff).

**Pre-release authorization:** user requested the specific Windows `.exe` pre-release and publishing, without authorizing live customer sends, deletion, paid services or production deployment. Code-signing requires separate publisher credentials not provided. Windows executable packaging is applicable for the alpha; native installer packaging remains N/A for this standalone launcher.

## O.T.I.S. identity alignment — OMNI-ARCH-02

Owner decision OMNI-ARCH-02 (2026-11-27 HST): O.T.I.S. (Ohana Technology Intelligence System), developed by Ohana Tech Solutions, is the sole AI assistant identity powering TanDM. TanDM remains a separate communications application. No separate assistant or model installation is required. Preserve read-only summaries, drafts, workflow suggestions, approved knowledge, assignments, saved replies, explicit human sending and audit. Existing adapter remains OpenAI-compatible and disabled by default. Actual OMNICORE/Jan connection, scoped context isolation and authorization tests remain pending. No direct cloud delegation: any future external AI must use the independently enforced OMNICORE Privacy Gateway after HYB-01–06 approval. Existing remote HTTPS configuration is not authorization to bypass that policy; keep remote AI disabled pending integration. Release remains NO-GO until actual scoped O.T.I.S. inference, injection, isolation and authorization tests pass.
