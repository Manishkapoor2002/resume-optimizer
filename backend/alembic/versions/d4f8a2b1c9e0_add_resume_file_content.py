"""add_resume_file_content

Revision ID: d4f8a2b1c9e0
Revises: c2e4f1a98b10
Create Date: 2026-12-07 11:50:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4f8a2b1c9e0"
down_revision: str | Sequence[str] | None = "c2e4f1a98b10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("resume_documents")}
    if "file_content" not in columns:
        with op.batch_alter_table("resume_documents", schema=None) as batch_op:
            batch_op.add_column(sa.Column("file_content", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("resume_documents", schema=None) as batch_op:
        batch_op.drop_column("file_content")
