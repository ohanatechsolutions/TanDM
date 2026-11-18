# TanDM — Release Gate

**Version:** unreleased development | **Status:** **NO-GO** | **Release owner:** Ohana Tech Solutions (specific approving person unrecorded)

- [ ] Confirm product cutline, verified Google login and approved team authorization.
- [ ] Verify Meta scopes/app review, conversation routing, webhook subscription and permissioned sandbox sends on both providers and each configured organization.
- [ ] Independently review new-organization signup policy, per-channel token custody, revoked scopes and tenant-isolation tests.
- [ ] Verify idempotency and uncertain-send reconciliation with actual Meta responses.
- [ ] Verify SMTP, local Jarvis and data-handling consent on authorized devices.
- [ ] Complete security/privacy review, no critical/high findings, malicious input tests, token rotation/revocation.
- [ ] Complete real browser/mobile, keyboard/screen-reader, load/latency/concurrent user tests and UAT.
- [ ] Approve retention/export/deletion policy, monitoring, incident on-call and cost ceiling.
- [ ] Take protected backup; dry-run migration/restore and rollback; verify TLS/cookies/reverse proxy and host firewall.
- [ ] Verify production build/config, health, service restart, secret-inventory, checksum and clean deployment.
- [ ] Record product/security/operations human GO signoffs and explicit authorization before public deploy or live outbound messages.

**N/A (reason):** Windows executable/installer, browser extension pack, mobile app store signing, payments; TanDM is an internal web app. Hosting is not free by assumption—owner must confirm permitted network and any provider costs. **No release artifact or public URL was produced.**

## Windows x64 testing alpha gate (distinct from production GO/NO-GO)

- [ ] Windows-hosted Actions suite and real Chromium browser smoke PASS (view run logs).
- [ ] PyInstaller finishes and produces a genuine PE32+ x64 `TanDM.exe` with embedded browser assets.
- [ ] `TanDM.exe --version` and `--self-test` both pass on Windows runner; SHA-256 attached.
- [ ] Exact pre-release tag and asset verified via GitHub Releases API.
- [ ] Independent Windows 11 clean-device run and owner acceptance (may follow pre-release publication; no production use before signoff).

**Pre-release authorization:** user requested the specific Windows `.exe` pre-release and publishing, without authorizing live customer sends, deletion, paid services or production deployment. Code-signing requires separate publisher credentials not provided. Existing `N/A` desktop packaging statement above applies only to the prior web-only scope and is superseded for this alpha launcher.