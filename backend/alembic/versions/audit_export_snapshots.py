"""Freeze export content and enforce unique version numbers."""

import sqlalchemy as sa

from alembic import op

revision = "audit_export_snapshots"
down_revision = "1e672a520d23"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("generated_documents", sa.Column("structured_snapshot", sa.JSON(), nullable=True))
    op.add_column("generated_documents", sa.Column("markdown_snapshot", sa.Text(), nullable=True))
    op.execute(
        "UPDATE generated_documents SET structured_snapshot = (SELECT structured_json FROM resume_versions WHERE id = version_id), markdown_snapshot = (SELECT markdown_content FROM resume_versions WHERE id = version_id)"
    )
    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            "SELECT id, project_id, version_number FROM resume_versions ORDER BY project_id, version_number, created_at, id"
        )
    ).all()
    used: dict[str, set[int]] = {}
    maxima: dict[str, int] = {}
    for _, project, number in rows:
        maxima[project] = max(maxima.get(project, 0), number)
    for identifier, project, number in rows:
        numbers = used.setdefault(project, set())
        if number in numbers:
            maxima[project] += 1
            number = maxima[project]
            connection.execute(
                sa.text("UPDATE resume_versions SET version_number=:number WHERE id=:id"),
                {"number": number, "id": identifier},
            )
        numbers.add(number)
    op.create_index(
        "uq_project_version", "resume_versions", ["project_id", "version_number"], unique=True
    )


def downgrade() -> None:
    op.drop_index("uq_project_version", table_name="resume_versions")
    op.drop_column("generated_documents", "markdown_snapshot")
    op.drop_column("generated_documents", "structured_snapshot")
