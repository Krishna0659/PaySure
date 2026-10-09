"""Immutable case evidence, decisions and versioned work history."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
revision='c9d0e1f2a3b4'
down_revision='b8c9d0e1f2a3'
branch_labels=depends_on=None

def upgrade():
    op.execute("ALTER TYPE escrowstatus ADD VALUE IF NOT EXISTS 'settled' BEFORE 'created'")
    op.execute("ALTER TYPE milestonestatus ADD VALUE IF NOT EXISTS 'settled' BEFORE 'pending'")
    op.add_column('disputes',sa.Column('evidence_deadline',sa.DateTime(timezone=True)))
    op.add_column('disputes',sa.Column('decision_deadline',sa.DateTime(timezone=True)))
    op.create_table('project_events',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('invoice_id',pg.UUID(as_uuid=True),sa.ForeignKey('invoices.id'),nullable=False),sa.Column('milestone_id',pg.UUID(as_uuid=True),sa.ForeignKey('milestones.id')),sa.Column('actor_id',pg.UUID(as_uuid=True),sa.ForeignKey('users.id'),nullable=False),sa.Column('kind',sa.String(40),nullable=False),sa.Column('payload',pg.JSONB,nullable=False),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')))
    op.create_index('ix_project_events_invoice_id','project_events',['invoice_id'])
    op.create_table('settlement_decisions',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('invoice_id',pg.UUID(as_uuid=True),sa.ForeignKey('invoices.id'),nullable=False),sa.Column('milestone_id',pg.UUID(as_uuid=True),sa.ForeignKey('milestones.id'),unique=True),sa.Column('dispute_id',pg.UUID(as_uuid=True),sa.ForeignKey('disputes.id'),unique=True),sa.Column('adjudicator_id',pg.UUID(as_uuid=True),sa.ForeignKey('users.id'),nullable=False),sa.Column('reason',sa.Text,nullable=False),sa.Column('evidence_ids',pg.JSONB,nullable=False),sa.Column('release_paise',sa.BigInteger,nullable=False),sa.Column('refund_paise',sa.BigInteger,nullable=False),sa.Column('operation_key',sa.String(220),nullable=False,unique=True),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')),sa.CheckConstraint('release_paise>=0 AND refund_paise>=0 AND release_paise+refund_paise>0',name='decision_amounts'))
    op.create_index('ix_settlement_decisions_invoice_id','settlement_decisions',['invoice_id'])
    op.create_table('exit_requests',sa.Column('id',pg.UUID(as_uuid=True),primary_key=True),sa.Column('invoice_id',pg.UUID(as_uuid=True),sa.ForeignKey('invoices.id'),nullable=False),sa.Column('proposer_id',pg.UUID(as_uuid=True),sa.ForeignKey('users.id'),nullable=False),sa.Column('terms',pg.JSONB,nullable=False),sa.Column('fingerprint',sa.String(64),nullable=False),sa.Column('status',sa.String(16),nullable=False,server_default='pending'),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.text('now()')))
    op.create_index('ix_exit_requests_invoice_id','exit_requests',['invoice_id'])
    for table in ('project_events','settlement_decisions'):
        op.execute(f'CREATE TRIGGER immutable_history BEFORE UPDATE OR DELETE OR TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION journal_immutable()')
    op.execute('''CREATE FUNCTION resolved_case_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF OLD.status::text IN ('resolved','resolved_release','resolved_refund','closed') THEN RAISE EXCEPTION 'Resolved case is immutable; appeal separately'; END IF; RETURN NEW; END $$''')
    op.execute('CREATE TRIGGER resolved_case_immutable BEFORE UPDATE OR DELETE ON disputes FOR EACH ROW EXECUTE FUNCTION resolved_case_immutable()')

def downgrade():
    raise RuntimeError('Retain case evidence; roll forward')
