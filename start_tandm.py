"""Windows-testable TanDM desktop launcher for the self-hosted web application.

Binds loopback only. It does not replace the approved HTTPS service deployment
needed for employees on other devices. External providers remain default-off.
"""
from __future__ import annotations

import argparse
import http.client
import os
import socket
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path
from unittest.mock import patch

VERSION = "0.1.0-alpha.2"


def _user_database() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
    return base / "Ohana Tech Solutions" / "TanDM" / "tandm.sqlite3"


def _set_runtime(port: int) -> None:
    if not os.environ.get("TANDM_DATABASE"):
        database = _user_database()
        database.parent.mkdir(parents=True, exist_ok=True)
        os.environ["TANDM_DATABASE"] = str(database)
    os.environ["TANDM_ORIGIN"] = f"http://127.0.0.1:{port}"


def _request(port: int, path: str) -> tuple[int, bytes, dict[str, str]]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read(), dict(response.getheaders())
    finally:
        connection.close()


def _wait_for_http(port: int, seconds: float = 15) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            status, body, _ = _request(port, "/health")
            if status == 200 and b'"ok"' in body:
                return
        except (OSError, TimeoutError):
            pass
        time.sleep(0.15)
    raise RuntimeError("TanDM did not become available on the local HTTP port")


def self_test() -> int:
    """Exercise the packaged binary's actual HTTP listener, assets and auth gate."""
    with tempfile.TemporaryDirectory(prefix="tandm-preflight-") as temp:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(2048)
            port = listener.getsockname()[1]
            fake_env = {key: "" for key in os.environ if key.startswith("TANDM_")}
            fake_env.update({
                "TANDM_DATABASE": str(Path(temp) / "smoke.sqlite3"),
                "TANDM_ORIGIN": f"http://127.0.0.1:{port}",
                "TANDM_ORG_SLUG": "smoke-organization",
                "TANDM_META_CHANNEL_BINDINGS": "[]",
                "TANDM_ENABLE_SENDING": "false",
                "TANDM_ENABLE_AI": "false",
                "TANDM_SMTP_ENABLED": "false",
            })
            # No real Google/Meta/SMTP/O.T.I.S. credentials or customer data.
            with patch.dict(os.environ, fake_env):
                from tandm.app import create_app, Settings
                import uvicorn

                service = uvicorn.Server(uvicorn.Config(
                    create_app(Settings()), host="127.0.0.1", port=port,
                    access_log=False, log_level="error", lifespan="off",
                ))
                thread = threading.Thread(target=service.run, kwargs={"sockets": [listener]}, daemon=True)
                thread.start()
                try:
                    _wait_for_http(port)
                    health, health_body, _ = _request(port, "/health")
                    home, home_body, headers = _request(port, "/")
                    js, js_body, _ = _request(port, "/static/app.js")
                    css, css_body, _ = _request(port, "/static/style.css")
                    unauthorized, _, _ = _request(port, "/api/me")
                    unconfigured, _, _ = _request(port, "/auth/google")
                    if not (health == 200 and b'"ok"' in health_body
                            and home == 200 and b"TanDM" in home_body
                            and "content-security-policy" in {key.lower() for key in headers}
                            and js == 200 and b"async" in js_body
                            and css == 200 and len(css_body) > 500
                            and unauthorized == 401 and unconfigured == 503):
                        raise RuntimeError(f"Packaged HTTP, assets or authorization failed: health={health}, home={home}, js={js}, css={css}, auth={unauthorized}/{unconfigured}")
                finally:
                    service.should_exit = True
                    thread.join(timeout=10)
                    if thread.is_alive():
                        raise RuntimeError("Packaged server did not shut down cleanly")
    print("SELF-TEST PASS: packaged server, static assets, security headers, login guard and shutdown")
    return 0


def serve(port: int, open_browser: bool) -> int:
    _set_runtime(port)
    # Import only after setting the process environment, because app startup
    # creates the database from the configured path.
    from tandm.app import Settings, create_app
    import uvicorn

    settings = Settings()
    app = create_app(settings)
    url = f"http://127.0.0.1:{port}"
    print(f"TanDM {VERSION} — local testing only")
    print(f"Local inbox: {url} (press Ctrl+C to stop)")
    print(f"Database: {settings.database}")
    if not settings.google_client_id or not settings.google_client_secret or not settings.bootstrap_email:
        print("Google login is not configured. See the README and set Google OAuth environment variables.")
    if open_browser:
        def open_after_ready() -> None:
            try:
                _wait_for_http(port)
                webbrowser.open(url)
            except RuntimeError as exc:
                print(f"Browser did not open automatically: {exc}", file=sys.stderr)
        threading.Thread(target=open_after_ready, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="TanDM local Windows prerelease launcher")
    parser.add_argument("--self-test", action="store_true", help="Run isolated HTTP and packaged-assets verification")
    parser.add_argument("--version", action="version", version=f"TanDM {VERSION}")
    parser.add_argument("--port", type=int, default=8000, help="Local HTTP port; default 8000")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open the web browser")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if not 1024 <= args.port <= 65535:
        parser.error("port must be between 1024 and 65535")
    try:
        return serve(args.port, not args.no_browser)
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"TanDM could not start: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())