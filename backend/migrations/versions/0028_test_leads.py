"""leads.is_test: leads sent only to check the lead pipe, never counted

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-22 06:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0028'
down_revision: Union[str, None] = '0027'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('leads') as b:
        b.add_column(sa.Column('is_test', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table('leads') as b:
        b.drop_column('is_test')
