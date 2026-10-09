"""Reconcile the missing column, enum value and existing application constraint.

Never deduplicate, delete or revalue existing records. Ambiguous historical data
blocks this migration with a diagnostic and must be reconciled by an operator.
"""

from alembic import op
import sqlalchemy as sa

revision = "d4e5f6a7b8c9"
down_revision = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError("PaySure migrations require PostgreSQL")
    # Prevent a new duplicate between the preflight check and constraint creation.
    op.execute("LOCK TABLE applications IN SHARE ROW EXCLUSIVE MODE")
    duplicates = bind.execute(sa.text("""
        SELECT invoice_id, freelancer_id, count(*) AS copies
        FROM applications GROUP BY invoice_id, freelancer_id HAVING count(*) > 1
        ORDER BY invoice_id, freelancer_id LIMIT 10
    """)).mappings().all()
    if duplicates:
        raise RuntimeError(
            "Duplicate applications block uq_application_freelancer_invoice. "
            "No records were removed. Reconcile with an approved, recorded decision "
            "before retrying. Conflicting keys: " + str([dict(r) for r in duplicates])
        )
    inspector = sa.inspect(bind)
    columns = {c["name"]: c for c in inspector.get_columns("milestones")}
    if "submission_notes" not in columns:
        op.add_column(
            "milestones", sa.Column("submission_notes", sa.Text(), nullable=True)
        )
    elif (
        not isinstance(columns["submission_notes"]["type"], sa.Text)
        or not columns["submission_notes"]["nullable"]
    ):
        raise RuntimeError(
            "Existing submission_notes has incompatible type/nullability; no data changed"
        )
    # PostgreSQL 18 supports transactional enum additions. The new label is not
    # used until the migration commits; existing resolution labels are retained.
    op.execute(
        "ALTER TYPE disputestatus ADD VALUE IF NOT EXISTS 'resolved' BEFORE 'closed'"
    )
    uniques = inspector.get_unique_constraints("applications")
    if not any(
        set(c["column_names"]) == {"invoice_id", "freelancer_id"} for c in uniques
    ):
        op.create_unique_constraint(
            "uq_application_freelancer_invoice",
            "applications",
            ["invoice_id", "freelancer_id"],
        )
    # Repair defaults missing from ORM-created legacy databases without changing rows.
    for table, column, default in [
        ("applications", "status", "'pending'"),
        ("wallets", "balance", "0.00"),
        ("wallets", "escrow_balance", "0.00"),
        ("wallets", "currency", "'INR'"),
        ("wallet_transactions", "currency", "'INR'"),
        ("wallet_transactions", "status", "'completed'"),
    ]:
        op.alter_column(table, column, server_default=sa.text(default))


def downgrade():
    raise RuntimeError(
        "Forward-only reconciliation: preserve submission notes and dispute history. Restore a reviewed backup instead."
    )
