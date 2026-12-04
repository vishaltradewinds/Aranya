"""Bind canonical virtual keys to sets; preserve receipts and disable legacy keys."""
from alembic import op
import sqlalchemy as sa

revision = '0009_set_device_binding'
down_revision = '0008_asu_sets'
branch_labels = None
depends_on = None

KEYS = 'virtual_device_keys'
EVENTS = 'virtual_signed_events'
OLD = ['organization_id', 'unit_id', 'actor_id', 'device']
NEW = ['organization_id', 'unit_id', 'set_id', 'device']
SCOPE = ['organization_id', 'unit_id', 'set_id', 'actor_id']
TARGET = ['organization_id', 'unit_id', 'set_id', 'user_id']
CONVENTION = {'uq': 'uq_%(table_name)s_%(column_0_N_name)s'}
DEVICE_CHECK = "device IN ('camera-01','gas-01','weather-01')"


def _receipt_table():
    op.create_table(EVENTS,
        sa.Column('key_id', sa.String(36), sa.ForeignKey(KEYS + '.id'), primary_key=True),
        sa.Column('run', sa.String(20), primary_key=True),
        sa.Column('sequence', sa.Integer(), primary_key=True),
        sa.Column('payload_hex', sa.Text(), nullable=False),
        sa.Column('signature_hex', sa.String(128), nullable=False),
        sa.Column('payload_sha256', sa.String(64), nullable=False),
        sa.Column('observation_id', sa.String(36), sa.ForeignKey('wildfire_observations.id'), unique=True),
        sa.CheckConstraint('sequence BETWEEN 1 AND 10000'))


def upgrade():
    c = op.get_bind()
    dialect = c.dialect.name
    if dialect not in {'sqlite', 'postgresql'}:
        raise RuntimeError('Unsupported device registry migration dialect')
    copy_from = None
    if dialect == 'sqlite':
        # Explicit transaction: SQLite's legacy driver may otherwise auto-commit DDL.
        if not c.connection.driver_connection.in_transaction:
            c.exec_driver_sql('BEGIN IMMEDIATE')
        if not c.exec_driver_sql('PRAGMA foreign_keys').scalar_one():
            raise RuntimeError('SQLite foreign key enforcement required')
        # Only the known receipt table may refer to the registry during rebuild.
        inspector = sa.inspect(c)
        for table in inspector.get_table_names():
            if table != EVENTS and any(f['referred_table'] in {KEYS, EVENTS} for f in inspector.get_foreign_keys(table)):
                raise RuntimeError('Unexpected dependent table; review device migration')
        # Explicit reflection: accept only the known unnamed legacy CHECK.
        # Never allow Alembic to silently omit additional unnamed constraints.
        copy_from = sa.Table(KEYS, sa.MetaData(naming_convention=CONVENTION), autoload_with=c)
        unnamed = [constraint for constraint in copy_from.constraints
                   if isinstance(constraint, sa.CheckConstraint) and constraint.name is None]
        if len(unnamed) != 1 or str(unnamed[0].sqltext) != DEVICE_CHECK:
            raise RuntimeError('Unexpected unnamed device CHECK constraints; review device migration')
        copy_from.constraints.remove(unnamed[0])
        c.exec_driver_sql('CREATE TEMP TABLE asu_receipt_backup AS SELECT * FROM virtual_signed_events')
        op.drop_table(EVENTS)
    constraints = [x for x in sa.inspect(c).get_unique_constraints(KEYS) if x['column_names'] == OLD]
    if len(constraints) != 1:
        raise RuntimeError('Unexpected legacy key uniqueness')
    old_name = constraints[0]['name']
    if dialect == 'postgresql' and not old_name:
        raise RuntimeError('Unnamed PostgreSQL key constraint')
    op.execute(sa.text('UPDATE virtual_device_keys SET active=false'))
    with op.batch_alter_table(KEYS, naming_convention=CONVENTION, copy_from=copy_from) as batch:
        batch.add_column(sa.Column('set_id', sa.String(36), nullable=True))
        batch.drop_constraint(old_name or 'uq_virtual_device_keys_organization_id_unit_id_actor_id_device', type_='unique')
        batch.create_unique_constraint('uq_virtual_device_keys_set_device', NEW)
        batch.create_foreign_key('fk_virtual_device_set_grant', 'forest_asu_set_grants', SCOPE, TARGET)
        batch.create_check_constraint('ck_virtual_device_set_required', 'set_id IS NOT NULL OR active = false')
        if dialect == 'sqlite':
            # Reinstatement of the explicitly identified legacy CHECK.
            batch.create_check_constraint('ck_virtual_device_role', DEVICE_CHECK)
    if dialect == 'sqlite':
        _receipt_table()
        columns = 'key_id,run,sequence,payload_hex,signature_hex,payload_sha256,observation_id'
        c.exec_driver_sql(f'INSERT INTO {EVENTS} ({columns}) SELECT {columns} FROM asu_receipt_backup')
        c.exec_driver_sql('DROP TABLE asu_receipt_backup')
        if c.exec_driver_sql('PRAGMA foreign_key_check').first() is not None:
            raise RuntimeError('Device migration foreign key check failed')


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
