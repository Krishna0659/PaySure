"""Shared per-identity and IP quota buckets."""
from alembic import op
import sqlalchemy as sa
revision='f2a3b4c5d6e7'
down_revision='e1f2a3b4c5d6'
branch_labels=depends_on=None

def upgrade():
    op.create_table('rate_buckets',sa.Column('key',sa.String(180),primary_key=True),sa.Column('count',sa.Integer,nullable=False),sa.Column('expires_at',sa.BigInteger,nullable=False))
    op.create_index('ix_rate_buckets_expires_at','rate_buckets',['expires_at'])

def downgrade():
    op.drop_table('rate_buckets')
