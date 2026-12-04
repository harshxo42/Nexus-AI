"""add_resumes_and_job_applications_tables

Revision ID: e1b2c3d4e5f6
Revises: d7209ef5032b
Create Date: 2026-12-04 00:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision: str = 'e1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = 'd7209ef5032b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _ensure_missing_columns(table_name: str, expected_columns: list[sa.Column]) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c['name'] for c in inspector.get_columns(table_name)}
    for col in expected_columns:
        if col.name not in existing_cols:
            op.add_column(table_name, col)


def _ensure_index(table_name: str, index_name: str, columns: list[str], unique: bool = False) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_idx = {idx['name'] for idx in inspector.get_indexes(table_name)}
    if index_name not in existing_idx:
        op.create_index(index_name, table_name, columns, unique=unique)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if bind.dialect.name == 'postgresql':
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # 1. nexus_resumes
    if 'nexus_resumes' not in existing_tables:
        op.create_table(
            'nexus_resumes',
            sa.Column('id', sa.String(length=64), nullable=False),
            sa.Column('user_id', sa.String(length=64), nullable=False),
            sa.Column('filename', sa.String(length=256), nullable=False),
            sa.Column('name', sa.String(length=256), nullable=False),
            sa.Column('category', sa.String(length=64), nullable=False, server_default='General'),
            sa.Column('raw_text', sa.Text(), nullable=False),
            sa.Column('parsed_data', sa.JSON(), nullable=False),
            sa.Column('embedding_json', sa.JSON(), nullable=True),
            sa.Column('embedding_vec', Vector(768), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['nexus_users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
    else:
        _ensure_missing_columns(
            'nexus_resumes',
            [
                sa.Column('category', sa.String(length=64), nullable=False, server_default='General'),
                sa.Column('embedding_json', sa.JSON(), nullable=True),
                sa.Column('embedding_vec', Vector(768), nullable=True),
                sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            ],
        )
    _ensure_index('nexus_resumes', op.f('ix_nexus_resumes_id'), ['id'], unique=False)
    _ensure_index('nexus_resumes', op.f('ix_nexus_resumes_user_id'), ['user_id'], unique=False)

    # 2. nexus_job_applications
    if 'nexus_job_applications' not in existing_tables:
        op.create_table(
            'nexus_job_applications',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('user_id', sa.String(length=64), nullable=False),
            sa.Column('company', sa.String(length=256), nullable=False),
            sa.Column('role', sa.String(length=512), nullable=False),
            sa.Column('url', sa.String(length=2048), nullable=True),
            sa.Column('location', sa.String(length=256), nullable=True),
            sa.Column('workplace_type', sa.String(length=64), nullable=True, server_default='onsite'),
            sa.Column('salary_range', sa.String(length=256), nullable=True),
            sa.Column('job_description', sa.Text(), nullable=True),
            sa.Column('resume_id', sa.String(length=64), nullable=True),
            sa.Column('match_score', sa.Float(), nullable=True),
            sa.Column('match_breakdown', sa.JSON(), nullable=True),
            sa.Column('status', sa.String(length=64), nullable=False, server_default='saved'),
            sa.Column('is_duplicate', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('applied_date', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['nexus_users.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['resume_id'], ['nexus_resumes.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
        )
    else:
        _ensure_missing_columns(
            'nexus_job_applications',
            [
                sa.Column('url', sa.String(length=2048), nullable=True),
                sa.Column('location', sa.String(length=256), nullable=True),
                sa.Column('workplace_type', sa.String(length=64), nullable=True, server_default='onsite'),
                sa.Column('salary_range', sa.String(length=256), nullable=True),
                sa.Column('job_description', sa.Text(), nullable=True),
                sa.Column('resume_id', sa.String(length=64), nullable=True),
                sa.Column('match_score', sa.Float(), nullable=True),
                sa.Column('match_breakdown', sa.JSON(), nullable=True),
                sa.Column('status', sa.String(length=64), nullable=False, server_default='saved'),
                sa.Column('is_duplicate', sa.Boolean(), nullable=False, server_default=sa.false()),
                sa.Column('notes', sa.Text(), nullable=True),
                sa.Column('applied_date', sa.DateTime(timezone=True), nullable=True),
                sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            ],
        )
    _ensure_index('nexus_job_applications', op.f('ix_nexus_job_applications_id'), ['id'], unique=False)
    _ensure_index('nexus_job_applications', op.f('ix_nexus_job_applications_user_id'), ['user_id'], unique=False)
    _ensure_index('nexus_job_applications', op.f('ix_nexus_job_applications_resume_id'), ['resume_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_nexus_job_applications_resume_id'), table_name='nexus_job_applications')
    op.drop_index(op.f('ix_nexus_job_applications_user_id'), table_name='nexus_job_applications')
    op.drop_index(op.f('ix_nexus_job_applications_id'), table_name='nexus_job_applications')
    op.drop_table('nexus_job_applications')

    op.drop_index(op.f('ix_nexus_resumes_user_id'), table_name='nexus_resumes')
    op.drop_index(op.f('ix_nexus_resumes_id'), table_name='nexus_resumes')
    op.drop_table('nexus_resumes')
