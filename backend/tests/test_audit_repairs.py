"""Regression coverage for audit consistency repairs."""

from unittest.mock import patch

import pytest

from app.core.errors import ConflictError
from app.schemas.document import ExperienceItem, ParsedResume, SkillsSection
from app.services.rewrite_validation import validate_rewrite_facts


def test_rewrite_rejects_fabricated_identity_metric_and_skill():
    source = ParsedResume(
        experience=[
            ExperienceItem(
                id="e1",
                company="Acme",
                job_title="Engineer",
                responsibilities=["Reduced latency by 20%."],
            )
        ]
    )
    for mutation in ("title", "metric", "skill"):
        candidate = source.model_copy(deep=True)
        if mutation == "title":
            candidate.experience[0].job_title = "Director"
        elif mutation == "metric":
            candidate.experience[0].responsibilities = ["Reduced latency by 90%."]
        else:
            candidate.skills = SkillsSection(uncategorized=["Kubernetes"])
        with pytest.raises(ConflictError, match="unverified facts"):
            validate_rewrite_facts(source, candidate)
    candidate = source.model_copy(deep=True)
    candidate.experience[0].responsibilities = ["Cut latency by 20%."]
    validate_rewrite_facts(source, candidate)


async def test_failed_cleanup_keeps_project_retryable(api_client, test_storage):
    response = await api_client.post("/api/v1/projects", json={"title": "Delete retry"})
    identifier = response.json()["id"]
    directory = test_storage.get_project_dir(identifier)
    (directory / "private.txt").write_text("resume")
    with patch.object(type(test_storage), "delete_project_files", side_effect=OSError("failure")):
        response = await api_client.delete(f"/api/v1/projects/{identifier}")
    assert response.status_code == 409
    assert (await api_client.get(f"/api/v1/projects/{identifier}")).status_code == 200
    assert (await api_client.delete(f"/api/v1/projects/{identifier}")).status_code == 204
    assert not directory.exists()


async def test_version_numbers_are_unique(test_db_session):
    from sqlalchemy.exc import IntegrityError
    from test_exports import _seed_project_and_version

    from app.db.models.version import ResumeVersion

    project, version, _ = await _seed_project_and_version(
        test_db_session, approval_status="approved"
    )
    test_db_session.add(
        ResumeVersion(
            project_id=project.id,
            version_number=version.version_number,
            structured_json={},
            markdown_content="",
        )
    )
    with pytest.raises(IntegrityError):
        await test_db_session.flush()
    await test_db_session.rollback()


async def test_incomplete_pdf_cannot_be_evaluated(test_db_session, test_storage):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from test_exports import _seed_project_and_version

    from app.schemas.document import ProcessingMetadata
    from app.services.final_evaluator import evaluate_final_export

    project, version, _ = await _seed_project_and_version(
        test_db_session, approval_status="approved"
    )
    path = test_storage.get_exports_dir(project.id) / "incomplete.pdf"
    path.write_bytes(b"placeholder")
    export = SimpleNamespace(pdf_path=str(path), structured_snapshot=version.structured_json)
    extraction = SimpleNamespace(text="Jane Doe", metadata=ProcessingMetadata())
    with (
        patch("app.services.final_evaluator.extract_document_text", return_value=extraction),
        pytest.raises(ConflictError) as error,
    ):
        await evaluate_final_export(
            project=project,
            export_record=export,
            version=version,
            original_score_record=None,
            linked_job=None,
            analysis_record=None,
            storage=test_storage,
            ai_router=AsyncMock(),
            db=test_db_session,
        )
    assert error.value.code == "EXPORT_CONTENT_INCOMPLETE"
