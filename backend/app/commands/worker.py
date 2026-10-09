"""Run `python -m app.commands.worker`; SIGTERM stops after the active atomic item."""

import signal
import time
from app.db.session import SessionLocal
from app.services.provider_settlement import dispatch_once
from app.services.payment_inbox import run_once
from app.services.durable_work import run_job_once, run_email_once


def main():
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    import os, socket
    from app.services.operations import heartbeat

    key = f"{socket.gethostname()}:{os.getpid()}"
    last_reconciliation = 0
    while running:
        with SessionLocal() as db:
            heartbeat(db, key)
        worked = False
        for handler in (run_once, run_job_once, run_email_once, dispatch_once):
            if not running:
                break
            with SessionLocal() as db:
                try:
                    worked = handler(db) or worked
                except Exception:
                    db.rollback()
                    from app.core.logging import logger

                    logger.error("Worker handler failed: %s", handler.__name__)
                    with SessionLocal() as health_db:
                        heartbeat(health_db, key, "degraded")
        if time.monotonic() - last_reconciliation > 300:
            from app.services.provider_settlement import (
                reconcile_all,
                reconcile_payments,
            )
            from app.core.config import settings

            if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
                with SessionLocal() as db:
                    try:
                        reconcile_all(db)
                        reconcile_payments(db)
                    except Exception:
                        db.rollback()
                        from app.services.provider_settlement import flag_issue

                        flag_issue(
                            db,
                            "reconciliation-outage",
                            "provider",
                            "dependency_outage",
                            "Reconciliation transport unavailable",
                        )
            last_reconciliation = time.monotonic()
        if not worked:
            time.sleep(1)
    with SessionLocal() as db:
        heartbeat(db, key, "stopped")


if __name__ == "__main__":
    main()
