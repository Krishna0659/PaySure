"""Accepted policy, transactional outbox and leased work."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
revision='d0e1f2a3b4c5'
down_revision='c9d0e1f2a3b4'
branch_labels=depends_on=None

def work_columns():
    return [sa.Column('status',sa.String(30),nullable=False,server_default='pending'),sa.Column('attempts',sa.Integer,nullable=False,server_default='0'),sa.Column('available_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')),sa.Column('lease_until',sa.DateTime(timezone=True)),sa.Column('last_error',sa.Text)]

def upgrade():
    op.create_table('agreement_policies',sa.Column('invoice_id',pg.UUID(as_uuid=True),sa.ForeignKey('invoices.id'),primary_key=True),sa.Column('version',sa.String(40),nullable=False),sa.Column('terms',pg.JSONB,nullable=False),sa.Column('client_accepted_at',sa.DateTime(timezone=True)),sa.Column('freelancer_accepted_at',sa.DateTime(timezone=True)))
    cols=work_columns();cols[0]=sa.Column('status',sa.String(30),nullable=False,server_default='queued')
    op.create_table('notification_outbox',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('operation_key',sa.String(220),unique=True,nullable=False),sa.Column('invoice_id',pg.UUID(as_uuid=True),sa.ForeignKey('invoices.id')),sa.Column('recipient_id',pg.UUID(as_uuid=True),sa.ForeignKey('users.id'),nullable=False),sa.Column('payload',pg.JSONB,nullable=False),*cols,sa.Column('provider_reference',sa.String(255)),sa.Column('accepted_at',sa.DateTime(timezone=True)),sa.Column('read_at',sa.DateTime(timezone=True)),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')))
    op.create_index('ix_notification_outbox_recipient_id','notification_outbox',['recipient_id'])
    op.create_table('durable_jobs',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('operation_key',sa.String(220),unique=True,nullable=False),sa.Column('kind',sa.String(40),nullable=False),sa.Column('payload',pg.JSONB,nullable=False),*work_columns())

def downgrade():
    raise RuntimeError('Do not discard pending work; roll forward')
