"""bookings: the services a customer can pick, each with its own length, and the one they picked

Revision ID: 0029
Revises: 0028
Create Date: 2027-01-01 22:20:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0029'
down_revision: Union[str, None] = '0028'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('booking_settings') as b:
        b.add_column(sa.Column('services', sa.JSON(), nullable=True))
    with op.batch_alter_table('bookings') as b:
        b.add_column(sa.Column('service', sa.String(length=60), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('bookings') as b:
        b.drop_column('service')
    with op.batch_alter_table('booking_settings') as b:
        b.drop_column('services')
