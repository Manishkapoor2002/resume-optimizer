"""Local filesystem storage management for project files and exports."""

import shutil
import uuid
from pathlib import Path

from app.core.config import settings
from app.core.security import safe_resolve_within, sanitize_filename


class StorageService:
    """Manages local per-project storage directories safely."""

    def __init__(self, base_path: Path | None = None) -> None:
        self.base_path = (base_path or settings.storage_path).resolve()
        self.projects_root = self.base_path / "projects"

    def ensure_base_dirs(self) -> None:
        """Create root storage directories if they do not exist."""
        self.projects_root.mkdir(parents=True, exist_ok=True)

    def get_project_dir(self, project_id: str) -> Path:
        """Return and validate the root directory for a project."""
        return safe_resolve_within(self.projects_root, project_id)

    def get_original_dir(self, project_id: str) -> Path:
        """Return directory holding immutable original uploads."""
        path = self.get_project_dir(project_id) / "original"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_exports_dir(self, project_id: str) -> Path:
        """Return directory holding generated PDF/Markdown exports."""
        path = self.get_project_dir(project_id) / "exports"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def allocate_upload_path(self, project_id: str, original_filename: str) -> Path:
        """Generate a UUID-prefixed safe path for a newly uploaded file."""
        safe_name = sanitize_filename(original_filename)
        unique_name = f"{uuid.uuid4().hex}_{safe_name}"
        return safe_resolve_within(self.get_original_dir(project_id), unique_name)

    def allocate_export_path(
        self,
        project_id: str,
        version_number: int,
        template_id: str,
        page_size: str,
        extension: str = "pdf",
    ) -> Path:
        """Generate a safe path under exports/ for a rendered PDF or Markdown file."""
        safe_tpl = sanitize_filename(template_id)
        safe_size = sanitize_filename(page_size)
        safe_ext = sanitize_filename(extension.lstrip("."))
        short_id = uuid.uuid4().hex[:8]
        unique_name = f"resume_v{version_number}_{safe_tpl}_{safe_size}_{short_id}.{safe_ext}"
        return safe_resolve_within(self.get_exports_dir(project_id), unique_name)

    def delete_project_files(self, project_id: str) -> None:
        """Delete all local files belonging to a project."""
        project_dir = self.get_project_dir(project_id)
        if project_dir.exists() and project_dir.is_dir():
            shutil.rmtree(project_dir)
