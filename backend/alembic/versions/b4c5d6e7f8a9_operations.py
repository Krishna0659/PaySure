"""Persist incident control and worker health; no automatic money enablement."""
from alembic import op
import sqlalchemy as sa
revision='b4c5d6e7f8a9'
down_revision='a3b4c5d6e7f8'
branch_labels=depends_on=None

def upgrade():
    op.create_table('money_controls',sa.Column('key',sa.String(30),primary_key=True),sa.Column('enabled',sa.Boolean,nullable=False),sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')),sa.Column('reason',sa.Text,nullable=False))
    op.create_table('worker_heartbeats',sa.Column('key',sa.String(100),primary_key=True),sa.Column('seen_at',sa.DateTime(timezone=True),nullable=False),sa.Column('status',sa.String(30),nullable=False))
    op.execute('CREATE TRIGGER immutable_security_events BEFORE UPDATE OR DELETE OR TRUNCATE ON security_events FOR EACH STATEMENT EXECUTE FUNCTION journal_immutable()')

def downgrade():
    raise RuntimeError('Incident evidence is retained; roll forward')
