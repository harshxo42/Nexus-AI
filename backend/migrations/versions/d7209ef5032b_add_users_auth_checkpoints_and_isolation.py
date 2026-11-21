"""add_users_auth_checkpoints_and_isolation

Revision ID: d7209ef5032b
Revises: c6198df4921a
Create Date: 2026-11-21 23:40:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'd7209ef5032b'
down_revision: Union[str, Sequence[str], None] = 'c6198df4921a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create nexus_users
    op.create_table(
        'nexus_users',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('email', sa.String(length=256), nullable=False),
        sa.Column('name', sa.String(length=256), nullable=False),
        sa.Column('picture', sa.String(length=1024), nullable=True),
        sa.Column('provider', sa.String(length=64), server_default='local', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_nexus_users_id'), 'nexus_users', ['id'], unique=False)
    op.create_index(op.f('ix_nexus_users_email'), 'nexus_users', ['email'], unique=True)

    # 2. Create nexus_refresh_tokens
    op.create_table(
        'nexus_refresh_tokens',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('token_hash', sa.String(length=128), nullable=False),
        sa.Column('user_id', sa.String(length=64), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['nexus_users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_nexus_refresh_tokens_id'), 'nexus_refresh_tokens', ['id'], unique=False)
    op.create_index(op.f('ix_nexus_refresh_tokens_token_hash'), 'nexus_refresh_tokens', ['token_hash'], unique=True)
    op.create_index(op.f('ix_nexus_refresh_tokens_user_id'), 'nexus_refresh_tokens', ['user_id'], unique=False)

    # 3. Add user_id column to nexus_documents
    op.add_column('nexus_documents', sa.Column('user_id', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_nexus_documents_user_id'), 'nexus_documents', ['user_id'], unique=False)
    op.create_foreign_key('fk_nexus_documents_user_id', 'nexus_documents', 'nexus_users', ['user_id'], ['id'], ondelete='CASCADE')

    # 4. Add user_id column to nexus_agent_sessions
    op.add_column('nexus_agent_sessions', sa.Column('user_id', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_nexus_agent_sessions_user_id'), 'nexus_agent_sessions', ['user_id'], unique=False)
    op.create_foreign_key('fk_nexus_agent_sessions_user_id', 'nexus_agent_sessions', 'nexus_users', ['user_id'], ['id'], ondelete='CASCADE')

    # 5. Add user_id column to nexus_job_analyses
    op.add_column('nexus_job_analyses', sa.Column('user_id', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_nexus_job_analyses_user_id'), 'nexus_job_analyses', ['user_id'], unique=False)
    op.create_foreign_key('fk_nexus_job_analyses_user_id', 'nexus_job_analyses', 'nexus_users', ['user_id'], ['id'], ondelete='CASCADE')

    # 6. Create nexus_checkpoints (durable LangGraph state)
    op.create_table(
        'nexus_checkpoints',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('thread_id', sa.String(length=128), nullable=False),
        sa.Column('checkpoint_ns', sa.String(length=128), server_default='', nullable=False),
        sa.Column('checkpoint_id', sa.String(length=128), nullable=False),
        sa.Column('parent_checkpoint_id', sa.String(length=128), nullable=True),
        sa.Column('user_id', sa.String(length=64), nullable=True),
        sa.Column('checkpoint_data', sa.JSON(), nullable=False),
        sa.Column('metadata_data', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['nexus_users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_nexus_checkpoints_thread_id'), 'nexus_checkpoints', ['thread_id'], unique=False)
    op.create_index(op.f('ix_nexus_checkpoints_checkpoint_id'), 'nexus_checkpoints', ['checkpoint_id'], unique=False)
    op.create_index(op.f('ix_nexus_checkpoints_user_id'), 'nexus_checkpoints', ['user_id'], unique=False)

    # 7. Create nexus_checkpoint_writes
    op.create_table(
        'nexus_checkpoint_writes',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('thread_id', sa.String(length=128), nullable=False),
        sa.Column('checkpoint_ns', sa.String(length=128), server_default='', nullable=False),
        sa.Column('checkpoint_id', sa.String(length=128), nullable=False),
        sa.Column('task_id', sa.String(length=128), nullable=False),
        sa.Column('idx', sa.Integer(), nullable=False),
        sa.Column('channel', sa.String(length=128), nullable=False),
        sa.Column('write_data', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_nexus_checkpoint_writes_thread_id'), 'nexus_checkpoint_writes', ['thread_id'], unique=False)
    op.create_index(op.f('ix_nexus_checkpoint_writes_checkpoint_id'), 'nexus_checkpoint_writes', ['checkpoint_id'], unique=False)


def downgrade() -> None:
    op.drop_table('nexus_checkpoint_writes')
    op.drop_table('nexus_checkpoints')

    op.drop_constraint('fk_nexus_job_analyses_user_id', 'nexus_job_analyses', type_='foreignkey')
    op.drop_index(op.f('ix_nexus_job_analyses_user_id'), table_name='nexus_job_analyses')
    op.drop_column('nexus_job_analyses', 'user_id')

    op.drop_constraint('fk_nexus_agent_sessions_user_id', 'nexus_agent_sessions', type_='foreignkey')
    op.drop_index(op.f('ix_nexus_agent_sessions_user_id'), table_name='nexus_agent_sessions')
    op.drop_column('nexus_agent_sessions', 'user_id')

    op.drop_constraint('fk_nexus_documents_user_id', 'nexus_documents', type_='foreignkey')
    op.drop_index(op.f('ix_nexus_documents_user_id'), table_name='nexus_documents')
    op.drop_column('nexus_documents', 'user_id')

    op.drop_table('nexus_refresh_tokens')
    op.drop_table('nexus_users')
