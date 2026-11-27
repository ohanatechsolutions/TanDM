# TanDM v0.1.0-alpha.2 — Windows x64 testing build

**Alpha only; not production-ready.** TanDM remains a browser-served team inbox. The `.exe` runs its embedded Python/FastAPI HTTP service **only on 127.0.0.1** and opens your normal browser. It is not a Windows installer, tray app, or public multi-device host. No Google/Meta/O.T.I.S. tokens are included.

## What changed in alpha.2

- Patched PyJWT from 2.13.0 to 2.15.1 to address published JWT security advisories.
- Updated FastAPI and pinned a patched Starlette dependency.
- Added a dependency vulnerability gate and explicit browser JavaScript syntax check to Windows CI.
- Worked around GitHub Actions artifact storage exhaustion by independently rebuilding and self-testing the release executable in the publisher job, with no Actions artifact upload.
- Fixed immutable release handling: later changes cannot overwrite an existing version tag; a new VERSION is required.
- Improved .gitignore coverage for local build, test and audit output.
- This release remains a **localhost test launcher only**, not an approved production messaging system.

## Test safely

1. Download `TanDM.exe` and `TanDM.exe.sha256` from the exact GitHub pre-release. Verify checksum in PowerShell: `Get-FileHash .\TanDM.exe -Algorithm SHA256` and compare with the manifest.
2. `TanDM.exe` is **unsigned**. Windows SmartScreen may warn on unfamiliar builds; do not ignore OS security warnings as proof of trust. Test on a nonproduction Windows 11 x64 machine under a nonadmin account and scan with your normal security software.
3. In PowerShell, run `./TanDM.exe --self-test` (no customer data or real sends), then `./TanDM.exe` to launch the loopback server and browser. Press Ctrl+C in the console to stop.
4. The initial page loads without configuration, but Google login correctly fails closed until OAuth settings are provided. In that same PowerShell session, set `TANDM_GOOGLE_CLIENT_ID`, `TANDM_GOOGLE_CLIENT_SECRET`, `TANDM_BOOTSTRAP_EMAIL`. Configure a real Google OAuth Web client to use exact redirect URI `http://127.0.0.1:8000/auth/callback`; never send the secret to someone or commit it. The first allowed Google account can become an admin. Configure on a disposable test installation first.
5. After valid Google login, test inbox empty states, team roles, assignments, notes, saved replies, organization visibility controls, and sign-out. Real Meta/SMTP/O.T.I.S. tests **require separate owner-approved test accounts, provider permissions, and explicit enablement**. All outbound sends and AI access default disabled.
6. Data is stored under `%LOCALAPPDATA%\Ohana Tech Solutions\TanDM\tandm.sqlite3` unless `TANDM_DATABASE` is set. Export/back up test data before upgrades, and do not remove a database directory while the process is running. The executable does not automatically uninstall or delete user data.

## Security and known limitations

- Binding only to loopback protects this prerelease from being directly accessed by other devices; it does **not** meet the original anywhere/phone-access requirement. That requires a separately approved HTTPS deployment, valid callback/webhook URLs and independent security review.
- No live Meta delivery verification, Google OAuth with real account, SMTP or O.T.I.S. endpoint has been completed by this build. These provider-dependent flows may require corrections before a business pilot.
- Browser accessibility, Windows clean-machine testing, database restore, independent security review, and product-owner acceptance are separate release gates. Build-time tests cannot replace those checks.
- Any local user's other processes may be able to reach the loopback port; protect the Windows login and disk. Do not bind this alpha executable to a public network.
- No native Windows installer, code signature, automatic updater, remote host, paid hosting, or external AI usage is provided. The app is licensed under the repository's MIT LICENSE.

## Verification required to publish this pre-release

The Windows runner executes a real Playwright Chromium UI smoke test against synthetic data, Python unit/integration tests, then verifies the built Windows PE x64 header and runs `TanDM.exe --self-test` against its *bundled* server/JS/CSS. The separate main-branch publisher rebuilds from the exact commit, repeats PE and bundled-server checks, and attaches that release executable and its SHA-256 directly to GitHub Releases (not Actions artifact storage). If any of these checks fail, the workflow must **not publish** a release.

**Release owner approval authorizes only this clearly labeled alpha for testing, not real client messaging or a production deployment.**

## O.T.I.S. identity alignment — OMNI-ARCH-02

Owner decision OMNI-ARCH-02 (2026-11-27 HST): O.T.I.S. (Ohana Technology Intelligence System), developed by Ohana Tech Solutions, is the sole AI assistant identity powering TanDM. TanDM remains a separate communications application. No separate assistant or model installation is required. Preserve read-only summaries, drafts, workflow suggestions, approved knowledge, assignments, saved replies, explicit human sending and audit. Existing adapter remains OpenAI-compatible and disabled by default. Actual OMNICORE/Jan connection, scoped context isolation and authorization tests remain pending. No direct cloud delegation: any future external AI must use the independently enforced OMNICORE Privacy Gateway after HYB-01–06 approval. Existing remote HTTPS configuration is not authorization to bypass that policy; keep remote AI disabled pending integration.
