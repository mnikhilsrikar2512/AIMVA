"""autopilot_actions: every move the Campaign Autopilot proposed or made, with before/after values for Undo

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-30 11:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0023'
down_revision: Union[str, None] = '0022'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'autopilot_actions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('key', sa.String(length=160), nullable=False),
        sa.Column('rule', sa.String(length=40), nullable=False),
        sa.Column('title', sa.String(length=300), nullable=False),
        sa.Column('why', sa.String(length=500), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('via', sa.String(length=20), nullable=False),
        sa.Column('numbers', sa.JSON(), nullable=False),
        sa.Column('before', sa.JSON(), nullable=False),
        sa.Column('after', sa.JSON(), nullable=False),
        sa.Column('result', sa.String(length=500), nullable=False),
        sa.Column('decided_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('done_at', sa.DateTime(), nullable=True),
        sa.Column('undone_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['decided_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'key'),
    )
    op.create_index(op.f('ix_autopilot_actions_user_id'), 'autopilot_actions', ['user_id'], unique=False)
    op.create_index(op.f('ix_autopilot_actions_status'), 'autopilot_actions', ['status'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_autopilot_actions_status'), table_name='autopilot_actions')
    op.drop_index(op.f('ix_autopilot_actions_user_id'), table_name='autopilot_actions')
    op.drop_table('autopilot_actions')
