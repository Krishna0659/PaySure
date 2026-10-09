"""Infrastructure acceptance: empty installation, previous data and drift detection."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from app.db.base import Base
from app.models import User, Milestone, Dispute, DisputeStatus, Application
from app.services.dashboard_service import get_dashboard_data
from tests.db_support import temporary_database, migrate, PREVIOUS_REVISION

pytestmark = pytest.mark.migration


def assert_model_compatible(engine):
    with engine.connect() as conn:
        differences = compare_metadata(
            MigrationContext.configure(conn, opts={"compare_server_default": True}),
            Base.metadata,
        )
        assert differences == [], differences
        enums = {e["name"]: e["labels"] for e in sa.inspect(conn).get_enums()}
        for table in Base.metadata.tables.values():
            for column in table.columns:
                if isinstance(column.type, sa.Enum):
                    assert enums[column.type.name] == column.type.enums
        # Alembic autogenerate does not reliably compare check constraints.
        for table in Base.metadata.tables.values():
            existing = {
                c["name"] for c in sa.inspect(conn).get_check_constraints(table.name)
            }
            expected = {
                c.name for c in table.constraints if isinstance(c, sa.CheckConstraint)
            }
            assert expected <= existing


def seed_previous_schema(engine):
    """Reflect the old schema; never instantiate newer ORM columns before upgrading."""
    metadata = sa.MetaData()
    metadata.reflect(engine)
    ids = {
        name: uuid.uuid4()
        for name in (
            "client",
            "freelancer",
            "admin",
            "invoice",
            "milestone",
            "dispute",
            "escrow",
            "payment",
            "wallet",
            "txn",
            "application",
        )
    }
    now = datetime(2026, 9, 1, 12, 0, tzinfo=timezone.utc)
    timed = {"created_at": now, "updated_at": now}
    with engine.begin() as conn:
        for role in ("client", "freelancer", "admin"):
            conn.execute(
                metadata.tables["users"]
                .insert()
                .values(
                    id=ids[role],
                    clerk_id="fixture_" + role,
                    full_name="Fixture " + role,
                    email=role + "@example.invalid",
                    role=role,
                    is_active=True,
                    is_verified=True,
                    is_onboarded=True,
                    **timed,
                )
            )
        conn.execute(
            metadata.tables["invoices"]
            .insert()
            .values(
                id=ids["invoice"],
                invoice_number="PREVIOUS-001",
                title="Funded prior invoice",
                total_amount=Decimal("1250.25"),
                currency="INR",
                status="in_progress",
                client_id=ids["client"],
                freelancer_id=ids["freelancer"],
                **timed,
            )
        )
        conn.execute(
            metadata.tables["milestones"]
            .insert()
            .values(
                id=ids["milestone"],
                invoice_id=ids["invoice"],
                title="Delivered work",
                order=1,
                amount=Decimal("1250.25"),
                status="submitted",
                submitted_at=now,
                **timed,
            )
        )
        conn.execute(
            metadata.tables["disputes"]
            .insert()
            .values(
                id=ids["dispute"],
                milestone_id=ids["milestone"],
                raised_by_id=ids["client"],
                reason="Evidence pending",
                description="Preserve dispute evidence",
                status="under_review",
                **timed,
            )
        )
        conn.execute(
            metadata.tables["escrow"]
            .insert()
            .values(
                id=ids["escrow"],
                invoice_id=ids["invoice"],
                total_amount=Decimal("1250.25"),
                released_amount=0,
                refunded_amount=0,
                currency="INR",
                status="funded",
                funded_at=now,
                **timed,
            )
        )
        conn.execute(
            metadata.tables["payments"]
            .insert()
            .values(
                id=ids["payment"],
                escrow_id=ids["escrow"],
                razorpay_order_id="order_fixture_previous",
                razorpay_payment_id="pay_fixture_previous",
                amount=Decimal("1250.25"),
                currency="INR",
                payment_type="deposit",
                status="captured",
                **timed,
            )
        )
        conn.execute(
            metadata.tables["wallets"]
            .insert()
            .values(
                id=ids["wallet"],
                user_id=ids["client"],
                balance=0,
                escrow_balance=Decimal("1250.25"),
                currency="INR",
                **timed,
            )
        )
        conn.execute(
            metadata.tables["wallet_transactions"]
            .insert()
            .values(
                id=ids["txn"],
                wallet_id=ids["wallet"],
                invoice_id=ids["invoice"],
                transaction_type="escrow_lock",
                amount=Decimal("1250.25"),
                currency="INR",
                status="completed",
                description="Preserve funding log",
                created_at=now,
            )
        )
        conn.execute(
            metadata.tables["applications"]
            .insert()
            .values(
                id=ids["application"],
                invoice_id=ids["invoice"],
                freelancer_id=ids["freelancer"],
                proposal_text="Preserve accepted proposal",
                status="accepted",
                **timed,
            )
        )
    return ids, metadata


def snapshot(engine, metadata):
    with engine.connect() as conn:
        return {
            name: [
                dict(row)
                for row in conn.execute(
                    sa.select(t).order_by(*t.primary_key.columns)
                ).mappings()
            ]
            for name, t in metadata.tables.items()
            if name != "alembic_version"
        }


def test_empty_postgresql_migrations_match_models():
    with temporary_database() as (url, engine):
        migrate(url)
        assert_model_compatible(engine)
        with engine.connect() as conn:
            assert "submission_notes" in {
                c["name"] for c in sa.inspect(conn).get_columns("milestones")
            }
            assert (
                len(sa.inspect(conn).get_table_names()) == len(Base.metadata.tables) + 1
            )  # 12 application tables plus Alembic


def test_upgrade_preserves_funded_project_and_all_old_columns():
    with temporary_database() as (url, engine):
        migrate(url, PREVIOUS_REVISION)
        ids, metadata = seed_previous_schema(engine)
        before = snapshot(engine, metadata)
        migrate(url)
        assert snapshot(engine, metadata) == before
        assert_model_compatible(engine)
        with Session(engine) as db:
            milestone = db.get(Milestone, ids["milestone"])
            assert milestone.submission_notes is None
            milestone.submission_notes = "Notes supported after upgrade"
            dispute = db.get(Dispute, ids["dispute"])
            dispute.status = DisputeStatus.resolved
            dispute.resolved_by_id = ids["admin"]
            db.commit()
            assert db.get(Dispute, ids["dispute"]).status == DisputeStatus.resolved
            for role in ("client", "freelancer"):
                dashboard = get_dashboard_data(db, db.get(User, ids[role]))
                assert dashboard["invoices"][0].id == ids["invoice"]
                assert (
                    dashboard["milestones"][0].submission_notes
                    == "Notes supported after upgrade"
                )
                assert dashboard["payments"][0].amount == Decimal("1250.25")


def test_duplicate_applications_block_upgrade_without_data_loss():
    with temporary_database() as (url, engine):
        migrate(url, PREVIOUS_REVISION)
        ids, metadata = seed_previous_schema(engine)
        # Representative drift from a legacy ORM-created schema missing this constraint.
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "ALTER TABLE applications DROP CONSTRAINT uq_application_freelancer_invoice"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO applications SELECT :id, invoice_id, freelancer_id, proposal_text, status, created_at, updated_at FROM applications"
                ),
                {"id": uuid.uuid4()},
            )
        before = snapshot(engine, metadata)
        with pytest.raises(RuntimeError, match="Duplicate applications block"):
            migrate(url)
        assert snapshot(engine, metadata) == before
        with engine.connect() as conn:
            assert (
                conn.execute(
                    sa.text("SELECT version_num FROM alembic_version")
                ).scalar()
                == PREVIOUS_REVISION
            )
            assert "submission_notes" not in {
                c["name"] for c in sa.inspect(conn).get_columns("milestones")
            }


def test_missing_application_constraint_is_added_after_clean_preflight():
    with temporary_database() as (url, engine):
        migrate(url, PREVIOUS_REVISION)
        ids, metadata = seed_previous_schema(engine)
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "ALTER TABLE applications DROP CONSTRAINT uq_application_freelancer_invoice"
                )
            )
        before = snapshot(engine, metadata)
        migrate(url)
        assert snapshot(engine, metadata) == before
        assert_model_compatible(engine)
        with Session(engine) as db:
            db.add(
                Application(invoice_id=ids["invoice"], freelancer_id=ids["freelancer"])
            )
            with pytest.raises(sa.exc.IntegrityError):
                db.commit()


def test_dashboard_http_runs_on_migrated_schema(client, client_headers):
    response = client.get("/api/v1/users/me/dashboard", headers=client_headers)
    assert response.status_code == 200, response.text


def test_preexisting_submission_notes_are_preserved():
    with temporary_database() as (url, engine):
        migrate(url, PREVIOUS_REVISION)
        ids, _ = seed_previous_schema(engine)
        with engine.begin() as conn:
            conn.execute(
                sa.text("ALTER TABLE milestones ADD COLUMN submission_notes TEXT")
            )
            conn.execute(
                sa.text(
                    "UPDATE milestones SET submission_notes = 'Previously patched evidence'"
                )
            )
        metadata = sa.MetaData()
        metadata.reflect(engine)
        before = snapshot(engine, metadata)
        migrate(url)
        migrate(url)  # Repeating deployment at head is a no-op.
        assert snapshot(engine, metadata) == before
        assert_model_compatible(engine)
