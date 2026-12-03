"""Record server reception time on new signed receipts only."""
from alembic import op
import sqlalchemy as sa

revision = '0011_device_reception'
down_revision = '0010_device_provisioning'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('virtual_signed_events', sa.Column('received_at', sa.String(40), nullable=True))
    op.create_index('ix_virtual_receipt_key_time', 'virtual_signed_events', ['key_id', 'received_at'])


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
