"""translations: customers' words in the language the owner reads

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-20 04:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0027'
down_revision: Union[str, None] = '0026'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'translations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('key', sa.String(length=64), nullable=False),
        sa.Column('lang', sa.String(length=12), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'key', 'lang', name='uq_translation'),
    )
    op.create_index(op.f('ix_translations_user_id'), 'translations', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_translations_user_id'), table_name='translations')
    op.drop_table('translations')
