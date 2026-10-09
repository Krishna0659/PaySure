"""Persist provider attempts and durable signed inbox."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
revision='b8c9d0e1f2a3'
down_revision='a7b8c9d0e1f2'
branch_labels=depends_on=None

def upgrade():
    conn=op.get_bind()
    for column in ('razorpay_order_id','razorpay_payment_id'):
        if conn.execute(sa.text(f'SELECT {column} FROM payments WHERE {column} IS NOT NULL GROUP BY {column} HAVING count(*)>1 LIMIT 1')).first():
            raise RuntimeError('Duplicate provider references require reconciliation; no records changed')
    op.add_column('payments',sa.Column('provider_scope',sa.String(255),nullable=False,server_default='legacy'))
    op.add_column('payments',sa.Column('attempt_state',sa.String(30),nullable=False,server_default='legacy'))
    op.add_column('payments',sa.Column('payer_id',pg.UUID(as_uuid=True),sa.ForeignKey('users.id')))
    op.create_unique_constraint('uq_provider_payment','payments',['provider_scope','razorpay_payment_id'])
    op.create_unique_constraint('uq_provider_order','payments',['provider_scope','razorpay_order_id'])
    op.create_table('payment_inbox',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('scope',sa.String(255),nullable=False),sa.Column('event_id',sa.String(255),nullable=False),sa.Column('body_hash',sa.String(64),nullable=False),sa.Column('raw_body',sa.LargeBinary,nullable=False),sa.Column('signature',sa.String(64),nullable=False),sa.Column('status',sa.String(30),nullable=False,server_default='pending'),sa.Column('attempts',sa.Integer,nullable=False,server_default='0'),sa.Column('available_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')),sa.Column('lease_until',sa.DateTime(timezone=True)),sa.Column('last_error',sa.Text),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')),sa.UniqueConstraint('scope','event_id',name='uq_payment_inbox_event'))

def downgrade():
    raise RuntimeError('Payment evidence is retained; roll forward')
