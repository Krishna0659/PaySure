"""Provider reservations, reconciliation and risk holds."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
revision='e1f2a3b4c5d6'
down_revision='d0e1f2a3b4c5'
branch_labels=depends_on=None

def upgrade():
    op.create_table('beneficiaries',sa.Column('user_id',pg.UUID(as_uuid=True),sa.ForeignKey('users.id'),primary_key=True),sa.Column('account_reference',sa.String(255),unique=True,nullable=False),sa.Column('provider_scope',sa.String(255),nullable=False),sa.Column('status',sa.String(30),nullable=False),sa.Column('hold_until',sa.DateTime(timezone=True),nullable=False),sa.Column('verified_at',sa.DateTime(timezone=True),nullable=False))
    op.create_table('settlement_intents',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('invoice_id',pg.UUID(as_uuid=True),sa.ForeignKey('invoices.id'),nullable=False),sa.Column('payment_id',pg.UUID(as_uuid=True),sa.ForeignKey('payments.id'),nullable=False),sa.Column('user_id',pg.UUID(as_uuid=True),sa.ForeignKey('users.id'),nullable=False),sa.Column('kind',sa.String(16),nullable=False),sa.Column('amount_paise',sa.BigInteger,nullable=False),sa.Column('operation_key',sa.String(220),nullable=False,unique=True),sa.Column('fingerprint',sa.String(64),nullable=False),sa.Column('provider_scope',sa.String(255),nullable=False),sa.Column('beneficiary_reference',sa.String(255)),sa.Column('status',sa.String(30),nullable=False,server_default='reserved'),sa.Column('bank_status',sa.String(30),nullable=False,server_default='unverified'),sa.Column('provider_reference',sa.String(255)),sa.Column('reversal_paise',sa.BigInteger,nullable=False,server_default='0'),sa.Column('last_error',sa.Text),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')),sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')),sa.CheckConstraint("kind IN ('transfer','refund') AND amount_paise>0 AND amount_paise<=100000000 AND reversal_paise>=0 AND reversal_paise<=amount_paise",name='settlement_intent_terms'),sa.UniqueConstraint('provider_scope','provider_reference',name='uq_settlement_provider_reference'))
    op.create_index('ix_settlement_intents_invoice_id','settlement_intents',['invoice_id'])
    op.create_table('reconciliation_issues',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('operation_key',sa.String(220),nullable=False,unique=True),sa.Column('reference',sa.String(255),nullable=False),sa.Column('category',sa.String(60),nullable=False),sa.Column('status',sa.String(30),nullable=False,server_default='open'),sa.Column('detail',sa.Text,nullable=False),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')))
    op.create_table('risk_holds',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('user_id',pg.UUID(as_uuid=True),sa.ForeignKey('users.id'),nullable=False),sa.Column('reason',sa.String(255),nullable=False),sa.Column('operation_key',sa.String(220),nullable=False,unique=True),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')))
    op.create_index('ix_risk_holds_user_id','risk_holds',['user_id'])

def downgrade():
    raise RuntimeError('Provider records must be retained')
