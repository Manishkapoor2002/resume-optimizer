"""add_user_default_ai_provider

Revision ID: 1e672a520d23
Revises: 92d23e689151
Create Date: 2026-12-10 00:11:16.169885
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "1e672a520d23"
down_revision: str | Sequence[str] | None = "92d23e689151"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "default_ai_provider",
            sa.String(20),
            nullable=False,
            server_default="gemini",
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "default_ai_provider")