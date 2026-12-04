"""add_unique_job_app_user_url_index

Revision ID: e831a1f94012
Revises: e1b2c3d4e5f6
Create Date: 2026-12-03 23:10:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'e831a1f94012'
down_revision: Union[str, Sequence[str], None] = 'e1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c['name'] for c in inspector.get_columns('nexus_job_applications')}
    if 'is_duplicate' not in existing_cols:
        op.add_column(
            'nexus_job_applications',
            sa.Column('is_duplicate', sa.Boolean(), nullable=False, server_default=sa.false()),
        )

    existing_idx = {idx['name'] for idx in inspector.get_indexes('nexus_job_applications')}

    # Preserve all legacy rows AND their original full-length navigable URLs.
    # Older duplicate (user_id, url) rows are flagged is_duplicate = TRUE while
    # the newest row per (user_id, url) remains active (is_duplicate = FALSE).
    op.execute(
        """
        UPDATE nexus_job_applications
        SET is_duplicate = TRUE
        WHERE url IS NOT NULL
          AND id NOT IN (
              SELECT MAX(id)
              FROM nexus_job_applications
              WHERE url IS NOT NULL
              GROUP BY user_id, url
          )
        """
    )
    if 'uq_job_app_user_url' not in existing_idx:
        op.create_index(
            "uq_job_app_user_url",
            "nexus_job_applications",
            ["user_id", "url"],
            unique=True,
            postgresql_where=sa.text("url IS NOT NULL AND is_duplicate IS FALSE"),
            sqlite_where=sa.text("url IS NOT NULL AND is_duplicate IS FALSE"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_idx = {idx['name'] for idx in inspector.get_indexes('nexus_job_applications')}
    if 'uq_job_app_user_url' in existing_idx:
        op.drop_index("uq_job_app_user_url", table_name="nexus_job_applications")
