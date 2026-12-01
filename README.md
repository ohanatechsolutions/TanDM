<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="art/header-dark.png">
    <img src="art/header-light.png" width="100%" alt="TanDM — A Social Inbox For Teams banner">
  </picture>
</p>

# TanDM — A Social Inbox For Teams

<p align="center"><strong>One inbox. One team. Every conversation accounted for.</strong></p>

<p align="center">
  A developing web-based team inbox for Facebook Messenger and Instagram DMs, with assignments, internal collaboration, saved replies, administrator oversight, and optional locally hosted AI assistance.<br>
  Developed by Ohana Tech Solutions
</p>

<p align="center">
  <img alt="Status: In Development" src="https://img.shields.io/badge/STATUS-IN%20DEVELOPMENT-00BFFF?style=for-the-badge">
  <img alt="Python 3.13" src="https://img.shields.io/badge/PYTHON-3.13-00BFFF?style=for-the-badge&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FASTAPI-APPLICATION-00BFFF?style=for-the-badge&logo=fastapi&logoColor=white">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/LICENSE-MIT-00BFFF?style=for-the-badge"></a>
</p>

> [!IMPORTANT]
> **Not production-ready.** TanDM has no verified production deployment. Live Meta messaging, Google sign-in, O.T.I.S., SMTP, browser acceptance and security/recovery checks require additional verification. Customer sending and AI are disabled by default. Follow the [live project status](docs/PROJECT_STATUS.md) and [release gates](docs/RELEASE_CHECKLIST.md).

---

<h2><img src="art/readme-icons/why.svg" width="24" height="24" alt=""> Why This Exists</h2>

Managing customer conversations in separate Facebook and Instagram interfaces makes it harder for a team to coordinate replies, identify conversation owners, and review what happened. TanDM aims to bring those conversations into a shared workplace while retaining clear employee attribution and administrator oversight. 

<table>
  <tr>
    <td align="center" width="33%">
      <img src="art/readme-icons/problem.svg" width="20" height="20" alt=""><br>
      <strong>The Problem</strong><br><br>
      Conversations are split across platforms. Multiple employees need to know who is handling a thread, what has already been discussed, and whether a reply still needs attention.
    </td>
    <td align="center" width="33%">
      <img src="art/readme-icons/purpose.svg" width="20" height="20" alt=""><br>
      <strong>The Purpose</strong><br><br>
      Provide a single, accountable workspace where authorized staff can review social messages, coordinate assignments, consult approved organization knowledge, and keep operational context together.
    </td>
    <td align="center" width="33%">
      <img src="art/readme-icons/solution.svg" width="20" height="20" alt=""><br>
      <strong>The Solution</strong><br><br>
      The developing FastAPI app stores verified inbound events, supports role-scoped threads, internal notes and saved replies, and requires human confirmation before any enabled outbound message. Live provider testing remains pending.
    </td>
  </tr>
</table>

---

<h2><img src="art/readme-icons/workflow.svg" width="24" height="24" alt=""> How It Works</h2>

1. **Authenticate:** Staff sign in through configured Google OpenID Connect; membership and organization permissions are checked on the server. Without valid OAuth configuration, sign-in fails closed.
2. **Receive:** A registered Facebook Page or Instagram business channel delivers signed Meta webhooks. The backend verifies signatures, checks account bindings and deduplicates messages in SQLite.
3. **Collaborate:** Authorized staff search/filter conversations, assign ownership, record private notes, and insert saved replies. Authenticated server-sent events refresh the browser inbox.
4. **Reply deliberately:** A staff member explicitly confirms an eligible customer reply. Sending must first be enabled by an operator with valid Meta permissions and tokens. Uncertain delivery is reconciled rather than automatically resent.
5. **Assist and review:** When expressly configured, a local OpenAI-compatible model can summarize or draft text; it cannot send customer messages. Administrators review scoped activity and team access. Assignment email notifications require a separately enabled SMTP worker.

**Privacy boundary:** Customers see replies from the connected business identity; employee names and color labels are internal to TanDM. Organization/channel bindings are provisioned by an operator, not by public self-service Meta onboarding. See the [build blueprint](docs/BUILD_BLUEPRINT.md).

---

<h2><img src="art/readme-icons/stack.svg" width="24" height="24" alt=""> Tech Stack</h2>

| Component | Technology | Purpose |
| :--- | :--- | :--- |
| Application server | <img src="https://skillicons.dev/icons?i=python,fastapi" height="24" alt="Python and FastAPI"> **Python 3.13 · FastAPI** | HTTP routes, authenticated sessions, webhooks, authorization and SSE |
| Browser frontend | <img src="https://skillicons.dev/icons?i=html,css,js" height="24" alt="HTML, CSS and JavaScript"> **HTML · CSS · JavaScript** | Responsive web workspace; no Node frontend build required |
| Persistence | <img src="https://skillicons.dev/icons?i=sqlite" height="24" alt="SQLite"> **SQLite** | Local single-server conversation, membership and audit data |
| API and validation | **Pydantic · HTTPX · PyJWT** | Request validation, bounded HTTP integrations and identity-token verification |
| Social channels | **Meta Graph APIs / Webhooks** | Facebook Messenger and Instagram integration (live permissions and delivery unverified) |
| Identity | **Google OpenID Connect** | Roster-gated sign-in (live OAuth verification outstanding) |
| AI (optional) | **Local OpenAI-compatible model endpoint** | Read-only summaries and reply drafts; no specific O.T.I.S. model verified |
| Notifications (optional) | **SMTP over TLS · Python worker** | Explicitly enabled assignment email outbox |
| Testing | **pytest · pytest-asyncio** | Automated backend/contract testing; independent live and browser gates remain open |

---

<h2><img src="art/readme-icons/installation.svg" width="24" height="24" alt=""> Installation & Usage</h2>

### Local development

Requires **Python 3.13**, a permitted loopback port and protected operating-system environment variables for credentials. From the repository root:

```bash
python -m venv .venv
```

Activate the environment on **Windows PowerShell**:

```powershell
.\.venv\Scripts\Activate.ps1
```

Or on **macOS/Linux**:

```bash
source .venv/bin/activate
```

Install, test and run:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m uvicorn tandm.app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. The initial page can load without integrations. Until `TANDM_GOOGLE_CLIENT_ID`, `TANDM_GOOGLE_CLIENT_SECRET` and `TANDM_BOOTSTRAP_EMAIL` are securely configured, sign-in intentionally returns **HTTP 503**. Register the exact Google OAuth redirect URI `<TANDM_ORIGIN>/auth/callback`.

Use the variable names in [`.env.example`](.env.example); store real secrets in the **protected process environment**. The project does not automatically load a `.env` file. For network access beyond loopback, use an explicitly approved HTTPS deployment and secure cookies, reverse proxy and firewall configuration.

### Provider configuration

1. **Meta:** Configure a reviewed Meta app, appropriate permissions, page/Instagram business IDs, app secret and verification token, and webhook `<TANDM_ORIGIN>/webhooks/meta`. Facebook Page and Instagram Login tokens are separate. Provider business verification, messaging windows and routing rules still apply.
2. **Customer replies:** Only after authorized sandbox testing, configure protected channel tokens and opt in with `TANDM_ENABLE_SENDING=true`. Sending is always a human-confirmed action; do not blindly retry uncertain sends.
3. **Local O.T.I.S. / AI:** Configure `TANDM_AI_URL`, `TANDM_AI_MODEL` and (if needed) `TANDM_AI_KEY`; then opt in with `TANDM_ENABLE_AI=true`. The endpoint must implement `/v1/chat/completions`. Non-loopback remote HTTPS AI also requires `TANDM_AI_REMOTE_APPROVED=true` and an approved data-handling decision. AI remains read-only.
4. **Other organizations:** An administrator can create an organization in **Team access**. Operators may bind its existing Meta accounts through `TANDM_META_CHANNEL_BINDINGS`, a JSON array of `org_slug`, `provider`, `business_id` and `token_env`. Each `token_env` names a separate protected `TANDM_CHANNEL_TOKEN_*` environment variable. Restart after changing bindings. This does **not** provide public signup or automatic Meta authorization.
5. **Assignment notifications:** Configure the `TANDM_SMTP_*` environment settings, enable `TANDM_SMTP_ENABLED=true`, and explicitly run a worker under a supervisor:

```bash
python -m tandm.worker --daemon
```

For a scheduled one-shot execution, use `python -m tandm.worker`. No emails are sent by this worker unless the integration is configured and the worker runs.

### Tests and recovery

```bash
python -m pytest -q
# Optional dependency security audit (pip-audit==2.10.1):
python -m pip install pip-audit==2.10.1
python -m pip_audit -r requirements.txt
python -m compileall -q tandm
node --check tandm/static/app.js
# Optional, requires Playwright and Chromium:
python tests/browser_smoke.py
```

The database defaults to `instance/tandm.sqlite3` and is excluded from version control. **Do not use real customer messages in tests.** To create and verify a non-overwriting SQLite online backup, prepare a protected destination directory first:

```bash
python -m tandm.backup --source instance/tandm.sqlite3 --destination PATH_TO_NEW_BACKUP.sqlite3
python -m tandm.backup --verify PATH_TO_NEW_BACKUP.sqlite3
```

Never copy a live WAL database's files as a substitute for an SQLite online backup. Before upgrading, protect the database; for rollback, stop the application and worker and restore an approved backup with its matching source version. A real isolated restore drill remains a release requirement. See [operations and recovery](docs/OPERATIONS.md).

### Windows x64 alpha launcher

The separate [Windows prerelease guide](docs/WINDOWS_PRERELEASE.md) explains the **loopback-only**, browser-opening `TanDM.exe` alpha workflow and checksum verification when a verified GitHub prerelease artifact is available. It is **not** an installer, signed production build or remotely hosted service. An alpha.1 artifact exists but predates the alpha.2 security updates; do not mistake it for the patched alpha.2 candidate. An alpha.2 release must be tied to a passing Windows workflow and its exact source commit. The source launcher supports:

```bash
python start_tandm.py --self-test
```

Review the [Windows testing gate](docs/RELEASE_CHECKLIST.md) before treating any alpha artifact as verified.

---

<h2><img src="art/readme-icons/visuals.svg" width="24" height="24" alt=""> Visuals</h2>

The repository's existing **light- and dark-theme TanDM header artwork** is displayed above. A verified application screenshot gallery is not yet included; real, sanitized inbox/thread/admin screenshots should be captured after browser acceptance testing. No mockups are presented as implemented screens.

---

<h2><img src="art/readme-icons/roadmap.svg" width="24" height="24" alt=""> Roadmap</h2>

The following items are **open verification or release gates**, not promises of unimplemented features. The repository contains local implementations and synthetic test coverage for several of these workflows, but the end-to-end production gate remains open.

- [ ] **Google identity:** Verify real OAuth sign-in, staff roster and logout in an authorized environment.
- [ ] **Meta inbox:** Verify Facebook and Instagram signed webhook delivery with approved live test accounts.
- [ ] **Human replies:** Complete Meta permission review and safe, idempotent outbound delivery tests.
- [ ] **Team workflows:** Complete real browser testing for assignments, notes, saved replies, filters, access policy and audit.
- [ ] **Optional integrations:** Verify assignment SMTP worker and actual local O.T.I.S. endpoint using nonproduction data.
- [ ] **Security and accessibility:** Complete independent review, cross-role negative tests, keyboard/screen-reader and responsive UAT.
- [ ] **Reliability:** Verify concurrency targets, protected backup restoration, recovery procedures and rollback rehearsal.
- [ ] **Windows alpha:** Confirm the GitHub Windows build, actual PE artifact and independent clean-machine checks.
- [ ] **Production authorization:** Resolve secure hosting, provider approvals, retention/privacy policy and explicit human GO/NO-GO signoff.

See [detailed implementation status](docs/PROJECT_STATUS.md), [build blueprint](docs/BUILD_BLUEPRINT.md) and [release checklist](docs/RELEASE_CHECKLIST.md). No roadmap entry is marked complete without the corresponding verification evidence.

---

<h2><img src="art/readme-icons/acknowledgements.svg" width="24" height="24" alt=""> Acknowledgements</h2>

TanDM uses open-source components identified in its [pinned dependency files](requirements.txt) and [development dependency list](requirements-dev.txt), alongside the Google and Meta integration platforms. Third-party software retains its applicable original licensing and trademark rights. The TanDM source is provided under the repository's [MIT License](LICENSE).

---

<p align="center">
  <sub>Developed by <b>Ohana Tech Solutions</b>.</sub>
</p>

## O.T.I.S. identity alignment — OMNI-ARCH-02

Owner decision OMNI-ARCH-02 (2026-11-27 HST): O.T.I.S. (Ohana Technology Intelligence System), developed by Ohana Tech Solutions, is the sole AI assistant identity powering TanDM. TanDM remains a separate communications application. No separate assistant or model installation is required. Preserve read-only summaries, drafts, workflow suggestions, approved knowledge, assignments, saved replies, explicit human sending and audit. Existing adapter remains OpenAI-compatible and disabled by default. Actual OMNICORE/Jan connection, scoped context isolation and authorization tests remain pending. No direct cloud delegation: any future external AI must use the independently enforced OMNICORE Privacy Gateway after HYB-01–06 approval. Existing remote HTTPS configuration is not authorization to bypass that policy; keep remote AI disabled pending integration.
