"""Immutable provider notification evidence without email addresses or content."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
revision='c5d6e7f8a9b0'
down_revision='b4c5d6e7f8a9'
branch_labels=depends_on=None

def upgrade():
    op.create_table('email_events',sa.Column('id',sa.String(255),primary_key=True),sa.Column('notification_id',pg.UUID(as_uuid=True),sa.ForeignKey('notification_outbox.id'),nullable=False),sa.Column('kind',sa.String(30),nullable=False),sa.Column('body_hash',sa.String(64),nullable=False),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')))
    op.execute('CREATE TRIGGER immutable_email_events BEFORE UPDATE OR DELETE OR TRUNCATE ON email_events FOR EACH STATEMENT EXECUTE FUNCTION journal_immutable()')

def downgrade():raise RuntimeError('Retain delivery evidence; roll forward')
