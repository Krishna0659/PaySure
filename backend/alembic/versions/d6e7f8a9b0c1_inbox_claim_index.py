"""Index active provider inbox records in deterministic claim order."""
from alembic import op
import sqlalchemy as sa

revision = "d6e7f8a9b0c1"
down_revision = "c5d6e7f8a9b0"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_inbox_active_claim", "payment_inbox", ["scope", "created_at", "id"],
                    postgresql_where=sa.text("status IN ('pending','processing')"))


def downgrade():
    op.drop_index("ix_inbox_active_claim", table_name="payment_inbox")
