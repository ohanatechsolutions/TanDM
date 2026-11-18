"""Optional, opt-in assignment email outbox worker.

Run only after configuring approved, TLS-protected SMTP credentials. One-shot
mode is recommended under an existing scheduler; daemon mode has a stop signal.
"""
from __future__ import annotations

import argparse
import signal
import time

from .app import Settings, connect, transaction
from .integrations import send_assignment_email


def process_one(settings: Settings) -> str:
    if not settings.smtp_enabled:
        return "disabled"
    with connect(settings) as db:
        with transaction(db):
            row = db.execute("""SELECT q.*,u.email FROM notification_outbox q JOIN users u ON u.id=q.recipient_id
                JOIN memberships m ON m.org_id=q.org_id AND m.user_id=q.recipient_id
                WHERE q.status='queued' AND q.next_attempt_at<=? ORDER BY q.id LIMIT 1""",(int(time.time()),)).fetchone()
            if not row:
                return "empty"
            db.execute("UPDATE notification_outbox SET status='processing',attempts=attempts+1 WHERE id=?",(row["id"],))
    try:
        send_assignment_email(settings.smtp_host,settings.smtp_port,settings.smtp_user,
                              settings.smtp_password,settings.smtp_from,row["email"],row["subject"],row["body"])
    except Exception:
        # SMTP can fail after accepting delivery; never auto-resend ambiguously.
        with connect(settings) as db:
            db.execute("UPDATE notification_outbox SET status='uncertain' WHERE id=?",(row["id"],))
        return "uncertain"
    with connect(settings) as db:
        db.execute("UPDATE notification_outbox SET status='sent' WHERE id=?",(row["id"],))
    return "sent"


def main() -> None:
    parser = argparse.ArgumentParser(description="Process TanDM notification outbox")
    parser.add_argument("--daemon",action="store_true",help="Poll for queued notifications")
    args = parser.parse_args()
    settings = Settings()
    if not settings.smtp_enabled:
        parser.error("SMTP is not enabled; no messages were sent")
    if not args.daemon:
        while True:
            if process_one(settings) == "empty":
                return
    running = True
    def stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGINT,stop)
    signal.signal(signal.SIGTERM,stop)
    while running:
        process_one(settings)
        time.sleep(5)


if __name__ == "__main__":
    main()