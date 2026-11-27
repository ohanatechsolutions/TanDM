# TanDM — Evidence Log

Recorded by the coding assistant, 2026-11-18 HST. No live customer messages, emails, posts, data exports, public deployments or paid services were executed.

| ID | Requirement | Command / method | Observed result | Environment | Status |
|---|---|---|---|---|---|
| E-001 | REQ-001–006/012 | `PYTHONPATH=. pytest -q` against pre-extension implementation | 7 tests passed | Python 3.13.5, local temporary SQLite, FastAPI 0.128.2 | PASS: local HTTP/integration fixtures |
| E-002 | REQ-002–012 | `pytest -q` after send, admin, AI and worker changes | 30 tests passed | Python 3.13.5, synthetic fixtures + MockTransport | PASS: isolated tests; external platforms not contacted |
| E-003 | Client JavaScript | `node --check tandm/static/app.js` | exit 0 | Node v22.16.0 | PASS: syntax only |
| E-004 | Python modules | `python -m compileall -q tandm` | exit 0 | Python 3.13.5 | PASS: syntax only |
| E-005 | REQ-001 | Live Google login with approved OAuth client, MFA, session lifecycle | NOT RUN — missing external configuration | — | BLOCKED |
| E-006 | REQ-002/007 | Live Meta app review permissions and sandbox inbound/outbound send | NOT RUN — no authorized Meta test app tokens | — | BLOCKED |
| E-007 | REQ-009 | Live SMTP assignment notice | NOT RUN — no SMTP authorization | — | BLOCKED |
| E-008 | REQ-010 | O.T.I.S. NUC inference and prompt-injection exercise | NOT RUN — no local O.T.I.S. endpoint | — | BLOCKED |
| E-009 | REQ-013 | `python tests/browser_smoke.py` (isolated local uvicorn + Chromium) | BLOCKED by browser policy: `net::ERR_BLOCKED_BY_ADMINISTRATOR` while opening `http://127.0.0.1:<ephemeral-port>/`; test not executed | Chromium / Playwright 1.57.0 | BLOCKED |
| E-010 | REQ-014 | `pytest -q tests/test_auth_migration.py` additive v1 schema migration and SQLite online-backup integrity | PASS: tests included in the full 30-case suite; staging restore and power-failure rehearsal remain NOT RUN | Python 3.13 / temp SQLite | PARTIAL PASS |
| E-011 | Release | HTTPS deployment, independent clean install, rollback, threat review, owner signoff | NOT RUN — release not authorized | — | BLOCKED |
| E-012 | REQ-001/012 | OIDC bootstrap/replay denial using locally generated signed RS256 identity tokens; no Google network | PASS: test cases included in 30-case suite | FastAPI TestClient, cryptography | PASS: simulated OIDC |
| E-013 | REQ-003/008/012 | `pytest -q`, `node --check tandm/static/app.js`, `python -m compileall -q tandm` | PASS: 30 automated tests, JS syntax and Python bytecode compilation | Python 3.13.5, Node 22.16.0 | PASS: local |
| E-015 | REQ-016 | `pytest -q` org policy cases for assigned-only visibility | PASS: hidden assigned threads denied by both list and detail; admin able to switch policy | Python 3.13.5 / TestClient | PASS: local |
| E-016 | REQ-010 | `pytest -q` remote AI egress guard | PASS: HTTPS AI rejected unless `AI_REMOTE_APPROVED=true` supplied explicitly | Python 3.13.5 / TestClient | PASS: local |
| E-017 | REQ-015 | `pytest -q` organization creation, channel registration/tenant separation/conflicting ID negative tests | PASS: separate org database ownership and role checks, no live Meta call | Python 3.13.5 / FastAPI TestClient | PASS: local |
| E-014 | Environment | `python -m pip check` | FAIL: unrelated global `moviepy 2.2.1` vs `pillow 12.3.0` conflict; TanDM dependency isolation not independently proved | Shared tooling environment | FAIL: environment hygiene |
| E-018 | REQ-014/Operations | `python -m pytest -q` + subprocess `python -m tandm.backup --source ... --destination ...` then `--verify` | 30 passed; new backup tests verify source copy, 0600 POSIX mode, integrity, refusal to overwrite, invalid input and CLI exit codes | Python 3.13.5, temporary SQLite | PASS — isolated automated, no production restore |

| E-019 | Local server smoke | Started `python -m uvicorn tandm.app:app` with temporary SQLite and disabled integrations, probed HTTP endpoints via `urllib.request` | PASS: `/health` 200, `/` 200 + CSP, `/api/me` 401, `/auth/google` 503 with no credentials; process terminated cleanly | Python 3.13.5 / loopback, real Uvicorn process | PASS: local process, not external browser |

Tests using synthetic data and mock service transports are *not* proof of production integration or full user-journey acceptance. Evidence paths: `tests/test_app.py`, `tests/test_workflows.py`, `tests/browser_smoke.py`, `tests/test_backup.py`. All source-file-only claims are limited to what was actually inspected and executed.



| E-020 | REQ-017 Windows launcher source | `PYTHONPATH=. python -m pytest -q`; `python start_tandm.py --self-test`; `python -m compileall -q tandm start_tandm.py scripts/verify_pe.py`; `node --check tandm/static/app.js` | 35 automated tests PASS; local real loopback HTTP/JS/CSS/security-header/session test PASS; Python/JS syntax PASS | Linux container / Python 3.13.5; pre-Windows compilation | PASS (local only) |
| E-021 | REQ-017 Windows artifact | GitHub hosted `windows-2025` job: PyInstaller executable, PE64 header, `.exe --self-test`, browser smoke, SHA-256, release | NOT RUN before workflow PR execution; check GitHub Actions run and linked artifact | Windows x64 | NOT RUN |

| E-022 | REQ-014/017 first Windows CI | [Windows PR run 44388350586](https://github.com/ohanatechsolutions/TanDM/actions/runs/44388350586): pytest and Playwright | FAIL: 6 pytest failures (4 SQLite file handle locks, 2 missing pytest-asyncio), browser interactions passed but cleanup locked test database. No binary produced. | Windows 2025, Python 3.13.17 | FAIL — changes applied on feature branch, awaiting rerun |

## O.T.I.S. identity alignment — OMNI-ARCH-02

Owner decision OMNI-ARCH-02 (2026-11-27 HST): O.T.I.S. (Ohana Technology Intelligence System), developed by Ohana Tech Solutions, is the sole AI assistant identity powering TanDM. TanDM remains a separate communications application. No separate assistant or model installation is required. Preserve read-only summaries, drafts, workflow suggestions, approved knowledge, assignments, saved replies, explicit human sending and audit. Existing adapter remains OpenAI-compatible and disabled by default. Actual OMNICORE/Jan connection, scoped context isolation and authorization tests remain pending. No direct cloud delegation: any future external AI must use the independently enforced OMNICORE Privacy Gateway after HYB-01–06 approval. Existing remote HTTPS configuration is not authorization to bypass that policy; keep remote AI disabled pending integration. Added a synthetic adapter contract assertion for the sole identity, retained read-only and untrusted-content instructions, and absence of tools. Test execution NOT RUN in this connector session; live integration NOT RUN.
