from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from src.servers.api.job_endpoint_utils import (
    JOB_MANAGER_UNAVAILABLE_DETAIL,
    JOB_STORE_UNAVAILABLE_DETAIL,
    enrich_persisted_job,
    get_job_snapshot,
    require_job_db,
    require_job_manager,
)


pytestmark = [pytest.mark.unit, pytest.mark.fast]


class _JobDB:
    def __init__(self, payload=None):
        self.payload = payload

    def get_job(self, _job_id):
        return self.payload
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_get_job_snapshot_prefers_runtime_job() -> None:
    runtime_job = SimpleNamespace(to_dict=lambda: {"job_id": "JOB-1", "status": "running"})
    runtime_manager = SimpleNamespace(get_job=lambda _job_id: runtime_job)

    job = get_job_snapshot("JOB-1", runtime_manager, _JobDB({"job_id": "JOB-1", "status": "failed"}))

    assert job["status"] == "running"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_get_job_snapshot_falls_back_to_persisted_job_and_extracts_recommendations() -> None:
    runtime_manager = SimpleNamespace(get_job=lambda _job_id: None)
    job_db = _JobDB(
        {
            "job_id": "JOB-1",
            "status": "retry",
            "result_json": '{"recommendations": ["retry later"]}',
        }
    )

    job = get_job_snapshot("JOB-1", runtime_manager, job_db)

    assert job["status"] == "retry"
    assert job["recommendations"] == ["retry later"]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_get_job_snapshot_raises_503_when_store_is_unavailable() -> None:
    with pytest.raises(HTTPException) as exc_info:
        get_job_snapshot("JOB-1", None, None)

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == JOB_STORE_UNAVAILABLE_DETAIL
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_require_job_manager_raises_503_when_manager_is_unavailable() -> None:
    with pytest.raises(HTTPException) as exc_info:
        require_job_manager(None)

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == JOB_MANAGER_UNAVAILABLE_DETAIL
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_require_job_db_raises_503_when_store_is_unavailable() -> None:
    with pytest.raises(HTTPException) as exc_info:
        require_job_db(None)

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == JOB_STORE_UNAVAILABLE_DETAIL
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_enrich_persisted_job_ignores_invalid_result_json() -> None:
    enriched = enrich_persisted_job({"job_id": "JOB-1", "result_json": "not-json"})

    assert enriched["job_id"] == "JOB-1"
    assert "recommendations" not in enriched
