"""add_users_sessions_and_ownership

Revision ID: c2e4f1a98b10
Revises: bd108ee7b356
Create Date: 2026-12-06 18:20:00.000000
"""

import secrets
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import context, op

revision: str = "c2e4f1a98b10"
down_revision: str | Sequence[str] | None = "bd108ee7b356"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ensure_users_and_sessions(existing_tables: set[str]) -> None:
    if "users" not in existing_tables:
        op.create_table(
            "users",
            sa.Column("email", sa.String(length=320), nullable=False),
            sa.Column("full_name", sa.String(length=120), nullable=False),
            sa.Column("password_hash", sa.String(length=255), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("users", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_users_email"), ["email"], unique=True)

    if "user_sessions" not in existing_tables:
        op.create_table(
            "user_sessions",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("csrf_token_hash", sa.String(length=64), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("user_agent", sa.String(length=255), nullable=True),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("user_sessions", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_user_sessions_user_id"), ["user_id"], unique=False
            )


def _resolve_or_create_legacy_owner(bind: sa.Connection) -> str:
    existing_owner = bind.execute(
        sa.text("SELECT id FROM users ORDER BY created_at ASC LIMIT 1")
    ).scalar_one_or_none()
    if existing_owner is not None:
        return str(existing_owner)

    owner_id = str(uuid.uuid4())
    now = datetime.now(UTC)
    users_tbl = sa.table(
        "users",
        sa.column("id", sa.String(36)),
        sa.column("email", sa.String(320)),
        sa.column("full_name", sa.String(120)),
        sa.column("password_hash", sa.String(255)),
        sa.column("role", sa.String(20)),
        sa.column("is_active", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    bind.execute(
        users_tbl.insert().values(
            id=owner_id,
            email="legacy@local.invalid",
            full_name="Legacy Local Owner",
            password_hash=f"!disabled!{secrets.token_hex(16)}",
            role="user",
            is_active=False,
            created_at=now,
            updated_at=now,
        )
    )
    return owner_id


def _upgrade_resume_projects(bind: sa.Connection | None, has_owner_col: bool) -> None:
    if has_owner_col:
        return

    project_count = 0
    if bind is not None:
        project_count = int(
            bind.execute(sa.text("SELECT COUNT(*) FROM resume_projects")).scalar() or 0
        )

    if project_count > 0 and bind is not None:
        owner_id = _resolve_or_create_legacy_owner(bind)
        with op.batch_alter_table("resume_projects", schema=None) as batch_op:
            batch_op.add_column(sa.Column("owner_id", sa.String(length=36), nullable=True))
        bind.execute(
            sa.text("UPDATE resume_projects SET owner_id = :owner_id WHERE owner_id IS NULL"),
            {"owner_id": owner_id},
        )
        with op.batch_alter_table("resume_projects", schema=None) as batch_op:
            batch_op.alter_column(
                "owner_id", existing_type=sa.String(length=36), nullable=False
            )
            batch_op.create_index(
                batch_op.f("ix_resume_projects_owner_id"), ["owner_id"], unique=False
            )
            batch_op.create_foreign_key(
                "fk_resume_projects_owner_id_users",
                "users",
                ["owner_id"],
                ["id"],
                ondelete="CASCADE",
            )
        return

    with op.batch_alter_table("resume_projects", schema=None) as batch_op:
        batch_op.add_column(sa.Column("owner_id", sa.String(length=36), nullable=False))
        batch_op.create_index(batch_op.f("ix_resume_projects_owner_id"), ["owner_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_resume_projects_owner_id_users",
            "users",
            ["owner_id"],
            ["id"],
            ondelete="CASCADE",
        )


def upgrade() -> None:
    if context.is_offline_mode():
        _ensure_users_and_sessions(set())
        _upgrade_resume_projects(None, has_owner_col=False)
        usage_has_user = False
        bind: sa.Connection | None = None
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())
        if "_alembic_tmp_resume_projects" in existing_tables:
            op.drop_table("_alembic_tmp_resume_projects")
            existing_tables.discard("_alembic_tmp_resume_projects")

        _ensure_users_and_sessions(existing_tables)

        project_cols = {col["name"] for col in inspector.get_columns("resume_projects")}
        _upgrade_resume_projects(bind, has_owner_col="owner_id" in project_cols)

        usage_cols = {col["name"] for col in inspector.get_columns("ai_usage_logs")}
        usage_has_user = "user_id" in usage_cols

    if not usage_has_user:
        with op.batch_alter_table("ai_usage_logs", schema=None) as batch_op:
            batch_op.add_column(sa.Column("user_id", sa.String(length=36), nullable=True))
            batch_op.create_index(
                batch_op.f("ix_ai_usage_logs_user_id"), ["user_id"], unique=False
            )
            batch_op.create_foreign_key(
                "fk_ai_usage_logs_user_id_users",
                "users",
                ["user_id"],
                ["id"],
                ondelete="CASCADE",
            )


def downgrade() -> None:
    with op.batch_alter_table("ai_usage_logs", schema=None) as batch_op:
        batch_op.drop_constraint("fk_ai_usage_logs_user_id_users", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_ai_usage_logs_user_id"))
        batch_op.drop_column("user_id")

    with op.batch_alter_table("resume_projects", schema=None) as batch_op:
        batch_op.drop_constraint("fk_resume_projects_owner_id_users", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_resume_projects_owner_id"))
        batch_op.drop_column("owner_id")

    with op.batch_alter_table("user_sessions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_user_sessions_user_id"))
    op.drop_table("user_sessions")

    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_users_email"))
    op.drop_table("users")
