"""Ensure callers cannot choose sealing transaction IDs."""
from alembic import op
revision = 'a7b8c9d0e1f2'
down_revision = 'f6a7b8c9d0e1'
branch_labels = depends_on = None

def upgrade():
    op.execute('''CREATE FUNCTION journal_stamp() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN NEW.created_xid=txid_current(); NEW.created_at=now(); RETURN NEW; END $$''')
    op.execute('CREATE TRIGGER journal_stamp BEFORE INSERT ON journal_operations FOR EACH ROW EXECUTE FUNCTION journal_stamp()')

def downgrade():
    raise RuntimeError('Roll forward only')
