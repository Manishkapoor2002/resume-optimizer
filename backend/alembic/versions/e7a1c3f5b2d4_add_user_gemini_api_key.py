"""add_user_gemini_api_key

Revision ID: e7a1c3f5b2d4
Revises: c2e4f1a98b10
Create Date: 2026-12-07 13:05:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e7a1c3f5b2d4"
down_revision: str | Sequence[str] | None = "c2e4f1a98b10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("gemini_api_key_encrypted", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("gemini_key_hint", sa.String(length=16), nullable=True))
        batch_op.add_column(
            sa.Column("gemini_key_updated_at", sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("gemini_key_updated_at")
        batch_op.drop_column("gemini_key_hint")
        batch_op.drop_column("gemini_api_key_encrypted")
