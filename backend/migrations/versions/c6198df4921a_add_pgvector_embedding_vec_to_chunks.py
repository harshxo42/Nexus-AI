"""add_pgvector_embedding_vec_to_chunks

Revision ID: c6198df4921a
Revises: 30b4ff0605f1
Create Date: 2026-11-19 00:47:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision: str = 'c6198df4921a'
down_revision: Union[str, Sequence[str], None] = '30b4ff0605f1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Ensure vector extension exists in PostgreSQL
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    # Add 768-dim vector column to nexus_chunks
    op.add_column(
        'nexus_chunks',
        sa.Column('embedding_vec', Vector(768), nullable=True)
    )

    # Add HNSW vector cosine similarity index for fast ANN search
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_nexus_chunks_embedding_hnsw "
        "ON nexus_chunks USING hnsw (embedding_vec vector_cosine_ops);"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_nexus_chunks_embedding_hnsw;")
    op.drop_column('nexus_chunks', 'embedding_vec')
