"""bookings: a secret key for the calendar feed link, so the owner can reset a link that leaked

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-29 14:30:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0020'
down_revision: Union[str, None] = '0019'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('booking_settings') as batch:
        batch.add_column(sa.Column('feed_key', sa.String(length=40), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('booking_settings') as batch:
        batch.drop_column('feed_key')
