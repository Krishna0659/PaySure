"""Add verified paise journal; retain and quarantine unverified historical totals."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
revision = 'f6a7b8c9d0e1'
down_revision = 'e5f6a7b8c9d0'
branch_labels = depends_on = None


def upgrade():
    op.create_table('journal_accounts', sa.Column('key', sa.String(180), primary_key=True), sa.Column('kind', sa.String(30), nullable=False), sa.Column('currency', sa.String(3), nullable=False, server_default='INR'), sa.CheckConstraint("currency = 'INR'", name='journal_account_inr'), sa.CheckConstraint("kind IN ('escrow','entitlement','refund','reservation','clearing','loss','reserve')", name='journal_account_kind'))
    op.create_table('journal_operations', sa.Column('id', pg.UUID(as_uuid=True), primary_key=True), sa.Column('operation_key', sa.String(220), unique=True, nullable=False), sa.Column('fingerprint', sa.String(64), nullable=False), sa.Column('reference', sa.String(220), nullable=False), sa.Column('currency', sa.String(3), nullable=False, server_default='INR'), sa.Column('created_xid', sa.BigInteger(), nullable=False, server_default=sa.text('txid_current()')), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')), sa.CheckConstraint("currency = 'INR'", name='journal_operation_inr'))
    op.create_table('journal_postings', sa.Column('id', pg.UUID(as_uuid=True), primary_key=True), sa.Column('operation_id', pg.UUID(as_uuid=True), sa.ForeignKey('journal_operations.id'), nullable=False), sa.Column('account_key', sa.String(180), sa.ForeignKey('journal_accounts.key'), nullable=False), sa.Column('amount_paise', sa.BigInteger(), nullable=False), sa.CheckConstraint('amount_paise <> 0 AND abs(amount_paise) <= 100000000', name='journal_posting_amount'))
    op.create_index('ix_journal_postings_operation_id', 'journal_postings', ['operation_id'])
    op.create_index('ix_journal_postings_account_key', 'journal_postings', ['account_key'])
    op.create_table('legacy_money_quarantine', sa.Column('id', pg.UUID(as_uuid=True), primary_key=True), sa.Column('source', sa.String(30), nullable=False), sa.Column('snapshot', pg.JSONB, nullable=False), sa.Column('reason', sa.Text, nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')))
    for table in ('wallets', 'escrow'):
        op.execute(sa.text(f"INSERT INTO legacy_money_quarantine (id,source,snapshot,reason) SELECT id,'{table}',to_jsonb(t),'UNVERIFIED legacy balance: provider evidence and independent reconciliation required' FROM {table} t"))
    op.execute('''CREATE FUNCTION journal_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Financial history is immutable; use compensating entries'; END $$''')
    for table in ('journal_accounts', 'journal_operations', 'journal_postings', 'legacy_money_quarantine'):
        op.execute(f'CREATE TRIGGER immutable_money BEFORE UPDATE OR DELETE OR TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION journal_immutable()')
    op.execute('''CREATE FUNCTION journal_post_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF (SELECT created_xid FROM journal_operations WHERE id=NEW.operation_id) <> txid_current() THEN RAISE EXCEPTION 'Journal operation is sealed'; END IF;
      PERFORM 1 FROM journal_accounts WHERE key=NEW.account_key FOR UPDATE;
      RETURN NEW;
    END $$''')
    op.execute('CREATE TRIGGER journal_post_guard BEFORE INSERT ON journal_postings FOR EACH ROW EXECUTE FUNCTION journal_post_guard()')
    op.execute('''CREATE FUNCTION journal_validate() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE opid uuid; total numeric; n integer;
    BEGIN
      IF TG_TABLE_NAME='journal_operations' THEN opid=NEW.id; ELSE opid=NEW.operation_id; END IF;
      SELECT COALESCE(sum(amount_paise),0),count(*) INTO total,n FROM journal_postings WHERE operation_id=opid;
      IF total<>0 OR n<2 THEN RAISE EXCEPTION 'Unbalanced or empty journal operation %',opid; END IF;
      IF EXISTS (SELECT 1 FROM journal_accounts a JOIN journal_postings p ON p.account_key=a.key WHERE a.kind IN ('escrow','entitlement','refund','reservation','reserve') AND a.key IN (SELECT account_key FROM journal_postings WHERE operation_id=opid) GROUP BY a.key HAVING sum(p.amount_paise)<0) THEN RAISE EXCEPTION 'Protected account overdraw'; END IF;
      RETURN NULL;
    END $$''')
    for table in ('journal_operations', 'journal_postings'):
        op.execute(f'CREATE CONSTRAINT TRIGGER journal_balanced AFTER INSERT ON {table} DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION journal_validate()')


def downgrade():
    raise RuntimeError('Financial history cannot be dropped; roll forward')
