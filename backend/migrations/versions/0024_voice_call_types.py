"""voice call types: per-assistant settings for the four kinds of call, and which kind each call was

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-03 16:30:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0024'
down_revision: Union[str, None] = '0023'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('voice_agents') as b:
        b.add_column(sa.Column('call_types', sa.JSON(), nullable=True))
    with op.batch_alter_table('calls') as b:
        b.add_column(sa.Column('kind', sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('calls') as b:
        b.drop_column('kind')
    with op.batch_alter_table('voice_agents') as b:
        b.drop_column('call_types')
