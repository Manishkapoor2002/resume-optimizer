"""add_nemotron_api_key_fields

Revision ID: 92d23e689151
Revises: f3b9d2a1c4e8
Create Date: 2026-12-09 23:49:04.323129
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "92d23e689151"
down_revision: str | Sequence[str] | None = "f3b9d2a1c4e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Add nemotron API key fields to users table
    op.add_column(
        "users",
        sa.Column(
            "nemotron_api_key_encrypted",
            sa.Text(),
            nullable=True,
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "nemotron_key_hint",
            sa.String(16),
            nullable=True,
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "nemotron_key_updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "nemotron_key_updated_at")
    op.drop_column("users", "nemotron_key_hint")
    op.drop_column("users", "nemotron_api_key_encrypted")