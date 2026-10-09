"""Retained identity closure and versioned commercial terms."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
revision='a3b4c5d6e7f8'
down_revision='f2a3b4c5d6e7'
branch_labels=depends_on=None

def upgrade():
    op.create_table('closure_requests',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('user_id',pg.UUID(as_uuid=True),sa.ForeignKey('users.id'),nullable=False,unique=True),sa.Column('status',sa.String(30),nullable=False),sa.Column('blockers',pg.JSONB,nullable=False),sa.Column('requested_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')),sa.Column('eligible_after',sa.DateTime(timezone=True)),sa.Column('completed_at',sa.DateTime(timezone=True)),sa.Column('policy_reference',sa.String(255)))
    op.create_table('commercial_terms',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('invoice_id',pg.UUID(as_uuid=True),sa.ForeignKey('invoices.id'),nullable=False),sa.Column('version',sa.Integer,nullable=False),sa.Column('gross_paise',sa.BigInteger,nullable=False),sa.Column('platform_fee_paise',sa.BigInteger,nullable=False),sa.Column('withholding_paise',sa.BigInteger),sa.Column('net_before_withholding_paise',sa.BigInteger,nullable=False),sa.Column('tax_policy_reference',sa.String(255),nullable=False),sa.Column('document_reference',sa.String(100),nullable=False,unique=True),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')),sa.UniqueConstraint('invoice_id','version',name='uq_commercial_terms_version'),sa.CheckConstraint('gross_paise>0 AND platform_fee_paise>=0 AND net_before_withholding_paise=gross_paise-platform_fee_paise',name='commercial_conservation'))
    op.execute('CREATE TRIGGER immutable_commercial_terms BEFORE UPDATE OR DELETE OR TRUNCATE ON commercial_terms FOR EACH STATEMENT EXECUTE FUNCTION journal_immutable()')

def downgrade():
    raise RuntimeError('Retain lifecycle history and terms; roll forward')
