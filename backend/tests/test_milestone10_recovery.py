import importlib.util, json, os, uuid, time
from pathlib import Path
from datetime import datetime, timezone, timedelta
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from cryptography.exceptions import InvalidTag
from app.models import User, Invoice, Milestone, Escrow, DurableJob
from app.core.policy import atomic_command
from app.services.accounting import post, balance
from tests.db_support import (
    temporary_database,
    migrate,
    test_database_url as database_url,
)

spec = importlib.util.spec_from_file_location(
    "backup", Path(__file__).parents[2] / "scripts/encrypted_backup.py"
)
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


def snapshot(engine):
    result = {}
    from app.db.base import Base

    with engine.connect() as conn:
        for table in Base.metadata.sorted_tables:
            rows = (
                conn.execute(text(f'SELECT row_to_json(t)::text FROM "{table.name}" t'))
                .scalars()
                .all()
            )
            result[table.name] = sorted(rows)
    return result


def test_truncated_archive_fails_before_restore(tmp_path):
    archive=tmp_path/'short.pse';archive.write_bytes(backup.MAGIC+b'nonce')
    with pytest.raises(ValueError,match='Truncated'):
        backup.restore('postgresql://audit@127.0.0.1/paysure_restore_empty',archive)


def test_encrypted_restore_integrity_and_safe_resume(tmp_path, monkeypatch):
    if os.name == "nt":
        # Windows chmod does not enforce POSIX mode bits. Keep the synthetic
        # test key only in memory. Linux CI exercises the 0600 file contract.
        ephemeral = os.urandom(32)
        monkeypatch.setattr(backup, "key_bytes", lambda: ephemeral)
    else:
        key = tmp_path / "key"
        key.write_bytes(os.urandom(32))
        key.chmod(0o600)
        monkeypatch.setenv("BACKUP_KEY_FILE", str(key))
    if not Path(backup.executable("pg_dump")).exists():
        pytest.fail(
            "PG_BIN must contain PostgreSQL 18 pg_dump and pg_restore; recovery cannot be skipped"
        )
    with temporary_database() as (url, engine):
        migrate(url)
        with Session(engine) as db:
            client = User(
                clerk_id="restore-fixture",
                email="restore@example.com",
                full_name="Restore fixture",
                role="client",
                is_active=True,
                is_onboarded=True,
            )
            db.add(client)
            db.flush()
            inv = Invoice(
                invoice_number="RESTORE",
                title="Funded restore fixture",
                client_id=client.id,
                created_by_id=client.id,
                total_amount=100,
                currency="INR",
                status="funded",
            )
            db.add(inv)
            db.flush()
            iid = inv.id
            db.add(
                Escrow(
                    invoice_id=iid,
                    total_amount=100,
                    released_amount=0,
                    refunded_amount=0,
                    status="funded",
                )
            )
            db.add(
                Milestone(
                    invoice_id=iid,
                    title="Unassigned work",
                    amount=100,
                    order=1,
                    status="pending",
                )
            )
            db.add(
                DurableJob(
                    operation_key="restored-lease",
                    kind="notification_escalation",
                    payload={"invoice_id": str(iid)},
                    status="processing",
                    attempts=1,
                    available_at=datetime.now(timezone.utc) - timedelta(minutes=5),
                    lease_until=datetime.now(timezone.utc) - timedelta(minutes=1),
                )
            )
            db.info["project_command_depth"] = 1
            post(
                db,
                "capture:restore-fixture",
                str(iid),
                [
                    ("clearing:fixture", "clearing", -10000),
                    (f"escrow:{iid}", "escrow", 10000),
                ],
            )
            db.commit()
        import subprocess
        import sys
        marker = time.monotonic()
        expected = snapshot(engine)
        archive = tmp_path / "backup.pse"
        scheduled = sys.platform == "linux" and url.host in ("localhost", "127.0.0.1")
        if scheduled:
            root = Path(__file__).parents[2]
            credential = tmp_path / "database_url"
            credential.write_text(url.render_as_string(hide_password=False))
            credential.chmod(0o600)
            key.rename(tmp_path / "backup_key")
            monkeypatch.setenv("BACKUP_KEY_FILE", str(tmp_path / "backup_key"))
            tmp_path.chmod(0o700)
            env = dict(os.environ, CREDENTIALS_DIRECTORY=str(tmp_path), STATE_DIRECTORY=str(tmp_path))
            backed = json.loads(subprocess.check_output(
                [sys.executable, str(root / "scripts/scheduled_backup.py")],
                env=env, text=True, timeout=90))
            archive, = tmp_path.glob("*.pse")
        else:
            backed = backup.backup(url.render_as_string(hide_password=False), archive)
        # A commit deliberately outside the snapshot must not appear on restore.
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO worker_heartbeats(key,status,seen_at) VALUES ('after-snapshot','stopped',now())"))
        recovery_start = time.monotonic()
        assert b"Restore fixture" not in archive.read_bytes()
        name = "paysure_restore_" + uuid.uuid4().hex
        admin = create_engine(
            database_url().set(database="postgres"), isolation_level="AUTOCOMMIT"
        )
        restored_url = url.set(database=name)
        restored_engine = create_engine(restored_url)
        with admin.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            result = backup.restore(
                restored_url.render_as_string(hide_password=False), archive
            )
            assert snapshot(restored_engine) == expected
            with restored_engine.connect() as restored:
                assert restored.scalar(text("select count(*) from worker_heartbeats where key='after-snapshot'")) == 0
            verified_seconds = time.monotonic() - recovery_start
            with Session(restored_engine) as db:
                from app.services.operations import metrics
                from app.services.durable_work import claim

                assert metrics(db)["unbalanced_operations"] == 0
                assert metrics(db)["negative_protected_accounts"] == 0
                assert balance(db, f"escrow:{iid}") == 10000
                item = claim(db, DurableJob)
                assert item is not None
                assert db.query(DurableJob).one().attempts == 2
                from sqlalchemy.exc import DBAPIError

                with pytest.raises(DBAPIError):
                    db.execute(text("DELETE FROM journal_postings"))
                db.rollback()
            with pytest.raises(ValueError, match="empty"):
                backup.restore(
                    restored_url.render_as_string(hide_password=False), archive
                )
            data = bytearray(archive.read_bytes())
            data[-20] ^= 1
            archive.write_bytes(data)
            with pytest.raises(InvalidTag):
                backup.restore(
                    restored_url.render_as_string(hide_password=False), archive
                )
            evidence = {
                "backup": backed,
                "job_entrypoint": scheduled,
                "restore_and_compare_seconds": round(verified_seconds, 3),
                "last_fixture_commit_age_at_drill_seconds": round(recovery_start - marker, 3),
                "post_snapshot_marker_excluded": True,
                "restore": result,
                "tables_preserved": len(expected),
                "rows_preserved": sum(map(len, expected.values())),
                "fixture_data_loss_rows": 0,
                "drift_paise": 0,
                "worker_lease_reclaimed": True,
                "immutability_verified": True,
                "tamper_rejected": True,
                "rto_target_seconds": 900,
                "rpo_target_seconds": 86400,
                "scope": "isolated local PostgreSQL fixture; production schedule and offsite restore UNVERIFIED",
            }
            assert result["seconds"] < 900
            print(json.dumps(evidence, sort_keys=True))
            out = os.environ.get("RECOVERY_EVIDENCE_FILE")
            if out:
                Path(out).write_text(json.dumps(evidence, indent=2))
        finally:
            restored_engine.dispose()
            with admin.connect() as conn:
                conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
            admin.dispose()
