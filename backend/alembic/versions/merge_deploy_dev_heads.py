"""Join deployment file recovery and development audit schema branches."""
from collections.abc import Sequence

revision: str = "merge_deploy_dev_heads"
down_revision: str | Sequence[str] | None = ("d4f8a2b1c9e0", "audit_export_snapshots")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
