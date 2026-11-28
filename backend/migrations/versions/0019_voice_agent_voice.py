"""voice agents: the voice each call assistant speaks with (owner picks one of six)

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-29 01:40:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0019'
down_revision: Union[str, None] = '0018'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('voice_agents') as batch:
        batch.add_column(sa.Column('voice', sa.String(length=20), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('voice_agents') as batch:
        batch.drop_column('voice')
