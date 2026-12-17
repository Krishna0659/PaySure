"""Disposable PostgreSQL role and real worker process rehearsal."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import DurableJob
from app.services.operations import metrics
from tests.db_support import temporary_database, migrate


def test_runtime_role_grants():
    with temporary_database() as (url, engine):
        migrate(url)
        script = Path(__file__).parents[2] / "infra/application-role.sql"
        with engine.begin() as conn:
            conn.execute(text(script.read_text()))
            conn.execute(text("SET LOCAL ROLE paysure_app"))
            assert conn.scalar(text("select current_user")) == "paysure_app"
            for table in ("journal_accounts", "journal_operations", "journal_postings",
                          "security_events", "settlement_decisions"):
                for grant in ("UPDATE", "DELETE", "TRUNCATE"):
                    assert not conn.scalar(text("select has_table_privilege(:tab,:grant)"),
                                           {"tab":table, "grant":grant})
            assert not conn.scalar(text("select has_schema_privilege('public','CREATE')"))
            assert conn.scalar(text("select has_table_privilege('durable_jobs','UPDATE')"))
            assert conn.scalar(text("select has_table_privilege('journal_postings','INSERT')"))
            assert not conn.scalar(text("select has_table_privilege('alembic_version','UPDATE')"))


@pytest.mark.skipif(os.name == "nt", reason="POSIX SIGTERM drain runs on Linux CI")
@pytest.mark.parametrize("processes", [1, 2, 4])
def test_worker_processes(processes):
    with temporary_database() as (url, engine):
        migrate(url)
        env = dict(os.environ, DATABASE_URL=url.render_as_string(hide_password=False),
                   WORKER_CONCURRENCY="1", WORKER_ROLES="jobs",
                   LIVE_MONEY_ENABLED="false", PAYMENT_OPERATING_MODEL_APPROVED="false",
                   ROUTE_SETTLEMENT_APPROVED="false", APP_ENV="test",
                   RAZORPAY_KEY_ID="", RAZORPAY_KEY_SECRET="", EMAIL_PROVIDER="")
        workers = []
        def wait_until(statement, expected):
            deadline = time.monotonic()+90
            while time.monotonic()<deadline:
                assert all(w.poll() is None for w in workers)
                with engine.connect() as conn:
                    if conn.scalar(text(statement)) == expected:
                        return
                time.sleep(.05)
            raise AssertionError("Worker progress timeout")
        try:
            for _ in range(processes):
                workers.append(subprocess.Popen([sys.executable, "-m", "app.commands.worker"],
                                                env=env, stdout=subprocess.DEVNULL))
            wait_until("select count(*) from worker_heartbeats where status='running'", processes)
            with Session(engine) as db:
                for n in range(200):
                    db.add(DurableJob(operation_key=f"test:{n}", kind="notification_escalation",
                                      payload={"notification_id":str(UUID(int=n+1))},
                                      available_at=datetime.now(timezone.utc)))
                db.commit()
            started = time.monotonic()
            wait_until("select count(*) from durable_jobs where status='done'", 200)
            elapsed = time.monotonic()-started
        finally:
            for w in workers:
                if w.poll() is None:
                    w.terminate()
            for w in workers:
                try:
                    w.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    w.kill()
                    w.wait()
        assert all(w.returncode == 0 for w in workers)
        with Session(engine) as db:
            assert db.scalar(text("select count(*) from durable_jobs where attempts=1 and status='done'")) == 200
            assert db.scalar(text("select count(*) from worker_heartbeats where status='stopped'")) == processes
            alarms = metrics(db)
            assert not any(alarms[k] for k in ("unbalanced_operations","negative_protected_accounts","escrow_state_drift","job_failures"))
            deadlocks = db.scalar(text("select deadlocks from pg_stat_database where datname=current_database()"))
            print("WORKER_RESULT",json.dumps(dict(processes=processes, jobs=200,
                  drain_seconds=round(elapsed,3),deadlocks=deadlocks)))
            assert deadlocks == 0
