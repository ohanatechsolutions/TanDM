<picture>
  <source media="(prefers-color-scheme: dark)" srcset="art/header-dark.png">
  <img alt="TanDM — A Social Inbox For Teams" src="art/header-light.png">
</picture>

# TanDM — A Social Inbox For Teams

An in-development team inbox for Facebook Messenger and Instagram DMs with Google sign-in, internal assignment/notes, saved replies, admin activity, explicit human replies and optional **local** Jarvis AI. Built by Ohana Tech Solutions; Island Craft Fairs is the first configured organization.

> **No production release yet.** The GitHub source is not a hosted service. Customer message sending and external AI/SMTP are **disabled by default**, and live Meta/Google verification is still required. See [build status](docs/PROJECT_STATUS.md) and [release gate](docs/RELEASE_CHECKLIST.md).

## Quickstart (local development)

Requires Python **3.13**, a permitted local port, and OS process environment variables for secrets. From the repository root:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m uvicorn tandm.app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Without configured `TANDM_GOOGLE_CLIENT_ID`, `TANDM_GOOGLE_CLIENT_SECRET` and roster bootstrap, sign-in will correctly return HTTP 503; there is no insecure anonymous bypass. Provide settings in your **protected process environment** using variable names shown in [`.env.example`](.env.example). `.env` is ignored and not automatically loaded. Set `TANDM_BOOTSTRAP_EMAIL` to the first verified Google account that should become admin. For Google OAuth, register the exact redirect URI `<TANDM_ORIGIN>/auth/callback`. Access the external application only over HTTPS (TLS terminated at a trusted reverse proxy), with restricted ports, firewall rules and HTTPS cookies.

### External integrations / explicit activation

1. Configure a Meta app, approved messenger permissions, Page/Instagram business IDs, webhook URL `<TANDM_ORIGIN>/webhooks/meta`, secret and verification token. Configure Facebook Page and Instagram Login tokens separately. Only approved/registered businesses are processed. A channel requires a customer-initiated message. Meta App Review and messaging window/thread-control rules apply.
2. For human-initiated customer replies only, add appropriate channel tokens in OS secrets and set `TANDM_ENABLE_SENDING=true` after confirming permissions. TanDM never silently sends on AI action, note or saved reply selection. If delivery is uncertain, reconcile in Meta before resending.
3. For local Jarvis inference, run an explicitly approved OpenAI-compatible `/v1/chat/completions` model endpoint, set `TANDM_AI_URL`, `TANDM_AI_MODEL`, optionally a protected `TANDM_AI_KEY`, then `TANDM_ENABLE_AI=true`. Remote HTTPS AI (even a private-site Jarvis host) requires an additional deliberate `TANDM_AI_REMOTE_APPROVED=true` and owner-reviewed data routing. AI is **read-only** and cannot send customer messages.
**Additional organizations:** Administrators can use **Create organization** under Team access. Each organization's members, policies, conversations, notes, knowledge, templates and audit are independently scoped. To attach another Meta business account, set `TANDM_META_CHANNEL_BINDINGS` to a JSON array containing `org_slug`, `provider` (`facebook` or `instagram`), `business_id`, and the **name of a separate token environment variable** (`token_env`, e.g. `TANDM_CHANNEL_TOKEN_TEAM2`). The token value is read from that protected process environment on service startup, never committed or stored in SQLite. Restart the server after updating protected configuration. Create the organization first if it does not already exist, then reconnect/restart for registration. The application does **not** silently accept user-entered tokens or confer Meta app permissions; Meta authorization/review is still required for each account.

4. Assignment notifications use an opt-in authenticated TLS SMTP service. Configure `TANDM_SMTP_*`, set `TANDM_SMTP_ENABLED=true` and launch `python -m tandm.worker --daemon` under a process supervisor, or schedule `python -m tandm.worker` as one-shot. Email sends are not automatic unless this worker is explicitly running and configured.

### Development tests and recovery

```bash
python -m pytest -q
python -m compileall -q tandm
node --check tandm/static/app.js
# Optional browser smoke test (requires Playwright + Chromium):
python tests/browser_smoke.py
```

An explicit, non-overwriting SQLite online backup tool is available via `python -m tandm.backup --source instance/tandm.sqlite3 --destination PATH_TO_NEW_BACKUP.sqlite3`; verify the result with `python -m tandm.backup --verify PATH_TO_NEW_BACKUP.sqlite3`. Create the protected destination folder first. See [Operations and recovery](docs/OPERATIONS.md) for safe restore drills and operational approval gates.

Use no production customer data in tests. SQLite database defaults to `instance/tandm.sqlite3`, excluded from Git. Back up SQLite consistently before upgrades (`sqlite3.Connection.backup()` or SQLite online backup) and test restoring into an isolated instance; avoid copying WAL DB files while active. For rollback, stop app/worker and restore an approved database backup *and* matching source version. Real recovery drills are still required before launch.

## Architecture and privacy

The API and webpage are served from one FastAPI app. Storage uses SQLite for the first small team; browser live updates use authenticated server-sent events. Vendor adapters live in [`tandm/integrations.py`](tandm/integrations.py), with secure default-off egress. External customer data and identity tokens are confidential; protect process secrets, database, backups, transport and employee access. Meta messages are sent on the connected business identity; employee labels are only in TanDM's internal UI.

For requirements, boundaries, risks, tests and milestones, read [`docs/BUILD_BLUEPRINT.md`](docs/BUILD_BLUEPRINT.md). MIT license retained from the existing repo. **Public repository source visibility is not permission to publish customer records or credentials.**

## Windows x64 executable (pre-release testing only)

A separate loopback-only Windows launcher is built via `.github/workflows/windows-prerelease.yml` and runs the existing web app in the default browser. No installer or remote multi-device hosting is implied. For the source launcher run `python start_tandm.py --self-test`; for a real Windows packaged alpha check GitHub Releases and follow [`docs/WINDOWS_PRERELEASE.md`](docs/WINDOWS_PRERELEASE.md). Production release remains **NO-GO** until the external provider, security, accessibility and deployment tests pass.