"""Regression tests for legacy jobs backup table context metadata."""

import pytest

from src.database.context_builder import ContextBuilder

pytestmark = [pytest.mark.unit, pytest.mark.db, pytest.mark.fast]


@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")
def test_legacy_jobs_backup_metadata_fills_known_operational_fields():
    field_descriptions = {"job_id": "Existing job identifier description."}
    field_names_readable = {"job_id": "Existing Job ID"}
    field_translations = {"job_id": "Existing job identifier translation."}

    ContextBuilder._apply_legacy_jobs_backup_field_metadata(
        "jobs_legacy_ps75_backup_20260323_160956",
        ["job_id", "error", "progress_message"],
        field_descriptions,
        field_names_readable,
        field_translations,
    )

    assert field_descriptions["job_id"] == "Existing job identifier description."
    assert field_names_readable["job_id"] == "Existing Job ID"
    assert field_translations["job_id"] == "Existing job identifier translation."

    assert field_descriptions["error"]
    assert field_names_readable["error"] == "Error"
    assert field_translations["error"]
    assert field_descriptions["progress_message"]
    assert field_names_readable["progress_message"] == "Progress Message"
    assert field_translations["progress_message"]


@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")
def test_legacy_jobs_backup_metadata_ignores_non_backup_tables():
    field_descriptions = {}
    field_names_readable = {}
    field_translations = {}

    ContextBuilder._apply_legacy_jobs_backup_field_metadata(
        "jobs",
        ["error", "progress_message"],
        field_descriptions,
        field_names_readable,
        field_translations,
    )

    assert field_descriptions == {}
    assert field_names_readable == {}
    assert field_translations == {}
