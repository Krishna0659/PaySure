"""Run python -m app.commands.worker. Each lane owns its sessions."""
from concurrent.futures import ThreadPoolExecutor
import logging
import os
import signal
import socket
import threading
import time

from sqlalchemy import text

from app.core.config import settings
from app.db.session import SessionLocal, engine
from app.services.durable_work import run_job_once, run_email_once
from app.services.operations import heartbeat
from app.services.payment_inbox import run_once
from app.services.provider_settlement import (
    dispatch_once, flag_issue, reconcile_all, reconcile_payments,
)

log = logging.getLogger("paysure.worker")
HANDLERS = {"inbox": run_once, "jobs": run_job_once, "email": run_email_once,
            "settlement": dispatch_once}
LOCK = 71204562031
CLAIM = """
INSERT INTO worker_heartbeats(key, seen_at, status)
VALUES ('scheduler:reconciliation', clock_timestamp(), 'scheduled')
ON CONFLICT (key) DO UPDATE SET seen_at=clock_timestamp(), status='scheduled'
WHERE worker_heartbeats.seen_at <= clock_timestamp() - interval '5 minutes'
RETURNING key
"""


def reconcile_due(stop=None):
    # Pin one connection across commits in business sessions. Never return a
    # potentially locked connection to the pool, even on cancellation.
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        try:
            acquired = conn.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK})
        except BaseException:
            conn.invalidate()
            raise
        if not acquired:
            return False
        try:
            if not conn.scalar(text(CLAIM)):
                return False
            with SessionLocal() as db:
                try:
                    reconcile_all(db, stop)
                    if stop is None or not stop.is_set():
                        reconcile_payments(db, stop)
                except Exception:
                    db.rollback()
                    flag_issue(db, "reconciliation-outage", "provider",
                               "dependency_outage", "Reconciliation transport unavailable")
                    raise
            return True
        finally:
            try:
                conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK})
            except BaseException:
                conn.invalidate()
                raise


def configuration(env):
    count = int(env.get("WORKER_CONCURRENCY", "1"))
    roles = tuple(dict.fromkeys(x.strip() for x in env.get(
        "WORKER_ROLES", "inbox,jobs,email,settlement,reconcile").split(",")))
    if not 1 <= count <= 8 or set(roles) - (set(HANDLERS) | {"reconcile"}):
        raise ValueError("Invalid worker concurrency or roles")
    return (1 if roles == ("reconcile",) else count), roles


def report(key, status):
    try:
        with SessionLocal() as db:
            heartbeat(db, key, status)
    except Exception:
        log.error("worker_heartbeat_failed")


def lane(stop, index, roles):
    key = f"{socket.gethostname()[:60]}:{os.getpid()}:{index}"
    next_ping = next_scan = 0
    degraded = False
    try:
        while not stop.is_set():
            now = time.monotonic()
            if now >= next_ping:
                report(key, "degraded" if degraded else "running")
                next_ping, degraded = now + 20, False
            worked = False
            for role in roles:
                if stop.is_set():
                    break
                try:
                    if role == "reconcile":
                        if (index == 0 and time.monotonic() >= next_scan
                                and settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET):
                            next_scan = time.monotonic() + 15
                            reconcile_due(stop)
                    else:
                        with SessionLocal() as db:
                            worked = HANDLERS[role](db) or worked
                except Exception:
                    degraded = True
                    log.error("worker_handler_failed role=%s", role)
            if not worked:
                stop.wait(1)
    except BaseException:
        stop.set()
        raise
    finally:
        report(key, "stopped")


def main():
    count, roles = configuration(os.environ)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [pool.submit(lane, stop, i, roles) for i in range(count)]
        for future in futures:
            future.result()


if __name__ == "__main__":
    main()
