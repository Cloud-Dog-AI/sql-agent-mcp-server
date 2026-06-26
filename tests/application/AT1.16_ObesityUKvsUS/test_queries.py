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
**************************************************
License: Apache 2.0
Ownership: Cloud Dog
Description: AT1.16 - Obesity Rate Comparison UK vs US
Tests query "Which has the highest rate of obesity – the UK or the US?" with API-only execution and strict validation.

RULES.md alignment:
- No hardcoded URLs, ports, API keys, or env files.
- API-only: uses /query + /jobs/{id} + /jobs/{id}/result?format=json.
- Fail hard on validation failures.
**************************************************
"""

import sys
from pathlib import Path
import json
import requests
import time
import re
from typing import Any, Dict

import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.slow]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from tests.application.AT1_SHARED_ASYNC_HELPER import wait_for_job_completion, submit_query_async
from tests.application.AT_SHARED_RESULT_SUMMARY import print_job_result_summary


def _parse_formatted_rows(api_base: str, api_key: str, job_id: str, *, api_timeout: float) -> list:
    r = requests.get(
        f"{api_base}/jobs/{job_id}/result?format=json",
        headers={"X-API-Key": api_key},
        timeout=api_timeout,
    )
    if r.status_code != 200:
        return []
    payload = r.json() or {}
    if not isinstance(payload, dict):
        return []
    result_str = payload.get("result")
    if not isinstance(result_str, str):
        return []
    try:
        parsed = json.loads(result_str)
    except Exception:
        return []
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict) and isinstance(parsed.get("rows"), list):
        return parsed.get("rows") or []
    return []


def _coerce_float(value) -> float | None:
    try:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        s = str(value).strip()
        if not s:
            return None
        return float(s)
    except Exception:
        return None


def _extract_name_and_value(row: Any) -> tuple[str | None, float | None]:
    if isinstance(row, dict):
        name = None
        for k, v in row.items():
            kl = str(k).lower()
            if ("country" in kl) or kl.endswith("_name") or kl == "name":
                if v is not None and str(v).strip():
                    name = str(v).strip()
                    break
        if name is None:
            for v in row.values():
                if isinstance(v, str) and v.strip():
                    name = v.strip()
                    break

        nums: list[float] = []
        for k, v in row.items():
            kl = str(k).lower()
            if kl in {"year", "rank", "row_index"}:
                continue
            f = _coerce_float(v)
            if f is not None:
                nums.append(f)
        value = nums[0] if nums else None
        return name, value

    if isinstance(row, (list, tuple)):
        name = next((str(v).strip() for v in row if isinstance(v, str) and str(v).strip()), None)
        nums = [_coerce_float(v) for v in row]
        nums = [n for n in nums if n is not None]
        value = nums[0] if nums else None
        return name, value

    return None, None


def validate_job_data(
    job_id: str,
    expected: Dict[str, Any],
    api_base: str,
    api_key: str,
    log_lines: int,
    query_responses_folder: Path,
    *,
    api_timeout: float,
) -> Dict[str, Any]:
    validation_results = {
        "job_submission": False,
        "job_status": False,
        "thinking_process": False,
        "sql_query": False,
        "answer": False,
        "data_results": False,
        "log_files": False,
        "query_responses": False,
        "overall": False,
    }

    status_resp = requests.get(
        f"{api_base}/jobs/{job_id}",
        headers={"X-API-Key": api_key},
        timeout=api_timeout,
    )
    if status_resp.status_code != 200:
        return validation_results
    job = status_resp.json() or {}
    validation_results["job_submission"] = True

    status = job.get("status")
    if status == "failed":
        raise AssertionError(f"Job failed: {job.get('error')}")
    assert status == "completed", f"Job status is not completed: {status}"
    validation_results["job_status"] = True

    thinking = job.get("thinking", "") or job.get("result", {}).get("thinking", "") or job.get("result", {}).get("answer", "")
    if thinking and len(str(thinking)) > 100:
        validation_results["thinking_process"] = True

    sql = (job.get("sql_query") or job.get("sql") or job.get("result", {}).get("sql_query") or "").strip()
    if sql:
        sql_upper = sql.upper()
        has_obesity = "OBES" in sql_upper
        has_order_desc = ("ORDER BY" in sql_upper) and ("DESC" in sql_upper)
        if has_obesity and has_order_desc:
            validation_results["sql_query"] = True

    answer = str(job.get("answer") or job.get("result", {}).get("answer") or "")
    if len(answer) > 50:
        validation_results["answer"] = True

    rows = _parse_formatted_rows(api_base, api_key, job_id, api_timeout=api_timeout)
    if not rows and isinstance(job.get("data"), list):
        rows = job.get("data") or []

    expected_rows = expected.get("rows")
    if isinstance(expected_rows, tuple):
        lo, hi = expected_rows[0], expected_rows[1]
        assert len(rows) >= lo, f"Expected at least {lo} rows, got {len(rows)}"
        if hi is not None:
            assert len(rows) <= hi, f"Expected at most {hi} rows, got {len(rows)}"
    elif isinstance(expected_rows, int):
        assert len(rows) == expected_rows, f"Expected {expected_rows} rows, got {len(rows)}"

    names: list[str] = []
    values: list[float] = []
    for row in rows:
        n, v = _extract_name_and_value(row)
        if n:
            names.append(n.strip())
        if v is not None:
            values.append(float(v))

    got_set = {n.strip() for n in names if n and n.strip()}
    assert {"UK", "US"}.issubset(got_set), f"Expected countries {{'UK','US'}}, got: {sorted(got_set)}"
    assert len(values) == len(rows), "Missing numeric obesity values"
    assert all(values[i] >= values[i + 1] for i in range(len(values) - 1)), "Not ordered DESC"
    validation_results["data_results"] = True

    # Validate log files (required: job must be present; no ERROR/CRITICAL for successful jobs)
    def _fetch_logs(n: int) -> list[str]:
        resp = requests.get(
            f"{api_base}/logs?lines={int(n)}",
            headers={"X-API-Key": api_key},
            timeout=api_timeout,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Logs endpoint returned {resp.status_code}")
        return (resp.json() or {}).get("logs", []) or []

    logs = _fetch_logs(log_lines)
    job_in_logs = any((job_id in str(log)) or (f"[{job_id}]" in str(log)) for log in logs)
    if not job_in_logs:
        logs = _fetch_logs(log_lines * log_lines)
        job_in_logs = any((job_id in str(log)) or (f"[{job_id}]" in str(log)) for log in logs)
    errors_in_logs = any(
        (job_id in str(log) or f"[{job_id}]" in str(log))
        and re.search(r"\b(ERROR|CRITICAL)\b", str(log)) is not None
        for log in logs
    )
    assert job_in_logs, "Job not found in recent logs"
    assert not errors_in_logs, "ERROR/CRITICAL entries present for this job"
    validation_results["log_files"] = True

    # Validate query responses file (required)
    qrf = Path(query_responses_folder)
    if not qrf.is_absolute():
        qrf = (project_root / qrf).resolve()
    assert qrf.exists(), f"Query responses folder does not exist: {qrf}"
    response_files = list(qrf.glob(f"*{job_id}*.json"))
    assert response_files, f"Query response file not found for job {job_id}"
    with open(response_files[0], "r") as f:
        response_data = json.load(f)
    assert (
        response_data.get("job_id") == job_id or response_data.get("guid") == job.get("guid")
    ), "Query response file content mismatch"
    validation_results["query_responses"] = True

    validation_results["overall"] = (
        validation_results["job_submission"]
        and validation_results["job_status"]
        and validation_results["thinking_process"]
        and validation_results["sql_query"]
        and validation_results["answer"]
        and validation_results["data_results"]
        and validation_results["log_files"]
        and validation_results["query_responses"]
    )

    return validation_results
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_at1_16(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    print("\n" + "=" * 80)
    print("AT1.16 - Obesity Rate Comparison UK vs US")
    print("=" * 80)

    query = (
        "Which has the highest rate of obesity – UK or US? "
        "Use the *countries* table canonical names (country_name = 'UK' and 'US') and join to who_obesity via ISO code "
        "(countries.country_code = who_obesity.iso_code). "
        "Return country_name and obesity value, ordered DESC."
    )

    print(f"\nQuery: {query}")
    print("Expected Outcome:")
    print("  - 2 rows, 2 columns (country, obesity_metric)")
    print("  - Includes UK and US (as per countries table)")
    print("  - Ordered by obesity DESC")

    expected = {"rows": 2}

    result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
    assert "error" not in result, f"API Error: {result.get('error')}"
    assert "job_id" in result, f"No job_id returned: {result}"

    job_id = result.get("job_id")
    print(f"✅ Job submitted: {job_id}")
    print("Waiting for completion...")

    start_time = time.time()
    job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=int(test_timeout), poll_interval=2)
    elapsed = time.time() - start_time
    print(f"\n✅ Query completed in {elapsed:.1f}s")

    print("\n" + "-" * 80)
    print("Validation Results:")
    print("-" * 80)

    validation = validate_job_data(
        job_id,
        expected,
        api_base_url,
        api_key,
        log_lines,
        query_responses_folder,
        api_timeout=float(test_timeout),
    )

    # End-of-test summary (question + rows/fields + key info)
    try:
        print_job_result_summary(
            api_base_url=api_base_url,
            api_key=api_key,
            job_id=job_id,
            expected_rows=expected.get("rows"),
            expected_fields=2,
            key_info_note="UK vs US obesity comparison using countries table names; expects 2 rows ordered DESC",
            timeout_seconds=float(test_timeout),
        )
    except Exception:
        pass

    print("\n" + "-" * 80)
    print("Summary:")
    print("-" * 80)
    print(f"  Job Submission: {'✅ PASS' if validation['job_submission'] else '❌ FAIL'}")
    print(f"  Job Status: {'✅ PASS' if validation['job_status'] else '❌ FAIL'}")
    print(f"  Thinking Process: {'✅ PASS' if validation['thinking_process'] else '❌ FAIL'}")
    print(f"  SQL Query: {'✅ PASS' if validation['sql_query'] else '❌ FAIL'}")
    print(f"  Answer: {'✅ PASS' if validation['answer'] else '❌ FAIL'}")
    print(f"  Data Results: {'✅ PASS' if validation['data_results'] else '❌ FAIL'}")
    print(f"  Log Files: {'✅ PASS' if validation['log_files'] else '❌ FAIL'}")
    print(f"  Query Responses: {'✅ PASS' if validation['query_responses'] else '❌ FAIL'}")

    assert validation["overall"], "Critical validations failed"
    print("\n✅ TEST PASSED")


if __name__ == "__main__":
    # No hardcoded env file: caller must provide --env (tests fail hard without it).
    pytest.main([__file__, "-v", "-s", *sys.argv[1:]])
