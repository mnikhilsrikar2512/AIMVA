"""lead_consents: what each lead agreed to, when and where (DPDP)

Revision ID: 0021
Revises: 0020
Create Date: 2026-11-29 16:30:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0021'
down_revision: Union[str, None] = '0020'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'lead_consents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('lead_id', sa.Integer(), nullable=False),
        sa.Column('purpose', sa.String(length=20), nullable=False),
        sa.Column('granted', sa.Boolean(), nullable=False),
        sa.Column('source', sa.String(length=20), nullable=False),
        sa.Column('notice', sa.Text(), nullable=False),
        sa.Column('ref', sa.String(length=160), nullable=False),
        sa.Column('ip_hash', sa.String(length=32), nullable=False),
        sa.Column('user_agent', sa.String(length=200), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_lead_consents_user_id', 'lead_consents', ['user_id'])
    op.create_index('ix_lead_consents_lead_id', 'lead_consents', ['lead_id'])
    op.create_index('ix_lead_consents_created_at', 'lead_consents', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_lead_consents_created_at', table_name='lead_consents')
    op.drop_index('ix_lead_consents_lead_id', table_name='lead_consents')
    op.drop_index('ix_lead_consents_user_id', table_name='lead_consents')
    op.drop_table('lead_consents')
