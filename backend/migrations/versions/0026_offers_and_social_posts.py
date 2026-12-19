"""offers and social posts: template values + batch on scheduled WhatsApp messages (offers to past customers),
and posts to the owner's Facebook page and Instagram

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-19 17:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0026'
down_revision: Union[str, None] = '0025'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('wa_scheduled') as b:
        b.add_column(sa.Column('params', sa.JSON(), nullable=True))
        b.add_column(sa.Column('batch', sa.String(length=40), server_default='', nullable=False))
        b.create_index(b.f('ix_wa_scheduled_batch'), ['batch'], unique=False)
    op.create_table(
        'social_posts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('media_url', sa.String(length=500), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('caption', sa.Text(), nullable=False),
        sa.Column('targets', sa.JSON(), nullable=False),
        sa.Column('post_at', sa.DateTime(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('results', sa.JSON(), nullable=False),
        sa.Column('error', sa.String(length=500), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('posted_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_social_posts_user_id'), 'social_posts', ['user_id'], unique=False)
    op.create_index(op.f('ix_social_posts_post_at'), 'social_posts', ['post_at'], unique=False)
    op.create_index(op.f('ix_social_posts_status'), 'social_posts', ['status'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_social_posts_status'), table_name='social_posts')
    op.drop_index(op.f('ix_social_posts_post_at'), table_name='social_posts')
    op.drop_index(op.f('ix_social_posts_user_id'), table_name='social_posts')
    op.drop_table('social_posts')
    with op.batch_alter_table('wa_scheduled') as b:
        b.drop_index(b.f('ix_wa_scheduled_batch'))
        b.drop_column('batch')
        b.drop_column('params')
