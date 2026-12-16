"""terms accepted: which version of the Terms and Privacy Policy each user agreed to, and when (DPDP proof of consent)

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-07 12:30:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0025'
down_revision: Union[str, None] = '0024'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('users') as b:
        b.add_column(sa.Column('terms_version', sa.String(length=20), nullable=True))
        b.add_column(sa.Column('terms_accepted_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('users') as b:
        b.drop_column('terms_accepted_at')
        b.drop_column('terms_version')
