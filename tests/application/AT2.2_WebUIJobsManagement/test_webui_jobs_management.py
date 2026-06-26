#!/usr/bin/env python3
# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
AT2.2 - Web UI Jobs Management (RULES-aligned)

Validates the Jobs panel backend behaviour via Web UI proxy:
- List jobs (limit/status filtering)
- Get job details
- Rerun and delete endpoints behave correctly
"""

# Covers: FR-19
# Covers: FR-20
# Covers: FR-21
# Covers: FR-22
# Covers: FR-23
# Covers: FR-24
# Covers: FR-25
# Covers: FR-26
# Covers: FR-27
# Covers: FR-54

from tests.application.AT2_SHARED_WEB_HELPER import (
    login_webui_json,
    wait_for_job_completed_via_web_proxy,
)
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.slow]



def _create_completed_job(*, session, web_base_url, test_timeout) -> str:
    submit = session.client.post(
        f"{web_base_url}/api/v1/query",
        json={
            "question": (
                "Show the top 5 countries by happiness score "
                "(latest year), ordered descending. Return country and numeric score."
            ),
            "use_history": False,
        },
        headers={"Content-Type": "application/json"},
    )
    assert submit.status_code in (200, 201), submit.text[:200]
    job_id = (submit.json() or {}).get("job_id")
    assert isinstance(job_id, str) and job_id.startswith("JOB-")

    job = wait_for_job_completed_via_web_proxy(
        session=session,
        web_base_url=web_base_url,
        job_id=job_id,
        timeout_seconds=float(test_timeout),
    )
    assert job.get("status") == "completed", f"Job did not complete: {job}"
    return job_id
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-19", "FR-90")  # W28E-1806A semantic binding: archived probe semantic binding


def test_jobs_list_and_filters_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    r = session.client.get(f"{web_base_url}/api/v1/jobs?limit=5")
    assert r.status_code == 200, r.text[:200]
    payload = r.json() or {}
    assert "jobs" in payload and isinstance(payload["jobs"], list)
    assert "total_jobs" in payload
    assert len(payload["jobs"]) <= 5

    r2 = session.client.get(f"{web_base_url}/api/v1/jobs?status=completed&limit=5")
    assert r2.status_code == 200
    payload2 = r2.json() or {}
    assert isinstance(payload2.get("jobs"), list)
    for j in payload2.get("jobs") or []:
        assert (j.get("status") or "").lower() == "completed"

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-19")  # W28E-1806A semantic binding: archived probe semantic binding


def test_job_details_rerun_and_delete_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    job_id = _create_completed_job(session=session, web_base_url=web_base_url, test_timeout=test_timeout)

    detail = session.client.get(f"{web_base_url}/api/v1/jobs/{job_id}")
    assert detail.status_code == 200, detail.text[:200]
    job = detail.json() or {}
    assert job.get("job_id") == job_id
    assert (job.get("status") or "").lower() == "completed"
    assert isinstance(job.get("question"), str) and len(job["question"]) > 5

    rerun = session.client.post(f"{web_base_url}/api/v1/jobs/{job_id}/rerun")
    assert rerun.status_code in (200, 201), rerun.text[:200]
    rerun_payload = rerun.json() or {}
    assert rerun_payload.get("success") is True
    assert isinstance(rerun_payload.get("new_job_id"), str) and rerun_payload["new_job_id"].startswith("JOB-")

    delete = session.client.delete(f"{web_base_url}/api/v1/jobs/{job_id}")
    assert delete.status_code in (200, 204), delete.text[:200]

    after = session.client.get(f"{web_base_url}/api/v1/jobs/{job_id}")
    assert after.status_code in (404, 410)

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-19")  # W28E-1806A semantic binding: archived probe semantic binding


def test_job_stop_endpoint_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    """
    The Web UI Jobs panel provides a Stop action which calls:
    POST /api/v1/jobs/{job_id}/stop
    """
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    # Submit async job (do not wait)
    submit = session.client.post(
        f"{web_base_url}/api/v1/query",
        json={
            "question": (
                "Show the top 5 countries by happiness score "
                "(latest year), ordered descending. Return country and numeric score."
            ),
            "use_history": False,
            "wait": False,
        },
        headers={"Content-Type": "application/json"},
    )
    assert submit.status_code in (200, 201), submit.text[:200]
    job_id = (submit.json() or {}).get("job_id")
    assert isinstance(job_id, str) and job_id.startswith("JOB-")

    stop = session.client.post(f"{web_base_url}/api/v1/jobs/{job_id}/stop")
    # API returns 200 for success/warning; 404 only if job is unknown
    assert stop.status_code == 200, stop.text[:200]
    payload = stop.json() or {}
    assert payload.get("status") in ("success", "warning")
    assert isinstance(payload.get("message"), str) and payload["message"]

    session.client.close()
