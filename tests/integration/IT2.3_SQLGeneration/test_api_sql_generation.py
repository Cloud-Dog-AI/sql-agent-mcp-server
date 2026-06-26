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
IT2.3 - SQL Generation (API-driven)

This suite verifies the end-to-end SQL generation path via the API server:
- Natural language question -> SQL generation -> execution -> final answer

CRITICAL:
- Uses pytest fixtures from `tests/conftest.py` (configuration via --env).
- No hardcoded ports/URLs/API keys.
"""

import pytest
import httpx
import time
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [
    pytest.mark.integration,
    pytest.mark.db,
    pytest.mark.llm,
    pytest.mark.slow,
    pytest.mark.heavy,
]



def _wait_for_completed_result(client, base, headers, job_id, timeout):
    deadline = time.monotonic() + timeout
    last_status = None
    while time.monotonic() < deadline:
        job = client.get(f"{base}/jobs/{job_id}", headers=headers, timeout=timeout)
        assert job.status_code == 200, f"Job status returned {job.status_code}: {job.text[:200]}"
        job_data = job.json()
        last_status = str(job_data.get("status") or "").lower()
        if last_status == "completed":
            job_result = client.get(
                f"{base}/jobs/{job_id}/result?format=json",
                headers=headers,
                timeout=timeout,
            )
            assert job_result.status_code == 200, (
                f"Job result returned {job_result.status_code}: {job_result.text[:200]}"
            )
            return job_data, job_result.json()
        if last_status in {"failed", "stopped", "cancelled"}:
            raise AssertionError(f"Job {job_id} ended with status={last_status}: {job_data}")
        time.sleep(2)
    raise AssertionError(f"Timed out waiting for job {job_id}; last_status={last_status}")
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


@pytest.mark.timeout(600)
def test_query_sync_generates_sql_and_answer(api_base_url, api_key, test_timeout):
    """
    Ensure /query-sync returns a completed result including sql_query and answer.
    """
    question = "List 2 countries"
    timeout = float(test_timeout) if test_timeout else 600.0

    base = str(api_base_url).rstrip("/")
    headers = {"X-API-Key": str(api_key)}

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(
            f"{base}/query-sync",
            json={"question": question, "use_history": False},
            headers=headers,
        )

        assert resp.status_code in (200, 202), f"Expected 200/202, got {resp.status_code}: {resp.text[:200]}"
        data = resp.json()

        job_id = str(data.get("job_id") or "").strip()
        assert job_id, "Missing job_id"

        if resp.status_code == 202:
            assert data.get("sync_budget_exceeded") is True
            job_data, jr = _wait_for_completed_result(client, base, headers, job_id, timeout)
            answer = str(job_data.get("answer") or "").strip()
        else:
            assert str(data.get("status", "")).lower() == "completed", f"Unexpected status: {data.get('status')}"
            answer = str(data.get("answer") or "").strip()
            job_result = client.get(
                f"{base}/jobs/{job_id}/result?format=json",
                headers=headers,
                timeout=timeout,
            )
            assert job_result.status_code == 200, (
                f"Job result returned {job_result.status_code}: {job_result.text[:200]}"
            )
            jr = job_result.json()

    assert answer, "Missing answer"
    assert len(answer) > 20, "Answer unexpectedly short"

    # SQL is available via job endpoints
    sql = str(jr.get("sql_query") or "").strip()
    assert sql, "Missing sql_query in job result"
