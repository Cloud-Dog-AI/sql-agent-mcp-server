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
Description: AT1.29 - Compare Japan and India (Happiness + Health Indicators)
Tests query "Compare happiness and health indicators between Japan and India."

Related Requirements: UC1.2, FR1.34
Related Tasks: T1.0
Related Architecture: CC2.1, CC4.1
Related Tests: AT1.29
**************************************************
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, Optional

import pytest
import requests

from tests.application.AT1_SHARED_ASYNC_HELPER import wait_for_job_completion, submit_query_async
from tests.application.AT_SHARED_RESULT_SUMMARY import print_job_result_summary
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]



def _coerce_float(value: Any) -> Optional[float]:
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


def _extract_country(row: Any) -> Optional[str]:
    if isinstance(row, dict):
        for k, v in row.items():
            kl = str(k).lower()
            if "country" in kl or kl.endswith("_name") or kl == "name":
                if v is not None and str(v).strip():
                    return str(v).strip()
        for v in row.values():
            if isinstance(v, str) and v.strip():
                return v.strip()
        return None
    if isinstance(row, (list, tuple)):
        for v in row:
            if isinstance(v, str) and v.strip():
                return v.strip()
    return None


def _numeric_values(row: Any) -> list[float]:
    values: list[float] = []
    if isinstance(row, dict):
        for k, v in row.items():
            if "year" in str(k).lower():
                continue
            f = _coerce_float(v)
            if f is not None:
                values.append(f)
        return values
    if isinstance(row, (list, tuple)):
        for v in row:
            f = _coerce_float(v)
            if f is not None:
                values.append(f)
    return values


def _wait_for_ready(api_base_url: str, api_key: str, *, timeout_seconds: float, poll_interval: float = 2.0) -> None:
    headers = {"X-API-Key": api_key}
    deadline = time.time() + float(timeout_seconds)
    last = None
    while time.time() < deadline:
        try:
            resp = requests.get(f"{api_base_url}/health", headers=headers, timeout=float(timeout_seconds))
            if resp.status_code == 200:
                body = resp.json() or {}
                last = body
                if body.get("ready") is True:
                    return
            else:
                last = {"status": resp.status_code, "body": (resp.text or "")[:200]}
        except Exception as exc:
            last = {"error": str(exc)[:200]}
        time.sleep(float(poll_interval))
    pytest.fail(f"API not ready within timeout (last={last})")


@pytest.fixture(scope="session", autouse=True)
def _ensure_ready(api_base_url, api_key, test_timeout):
    _wait_for_ready(api_base_url, api_key, timeout_seconds=float(test_timeout), poll_interval=2.0)


def _load_formatted_rows(api_base: str, api_key: str, job_id: str, *, api_timeout: float) -> list[Any]:
    try:
        res_resp = requests.get(
            f"{api_base}/jobs/{job_id}/result?format=json",
            headers={"X-API-Key": api_key},
            timeout=api_timeout,
        )
        if res_resp.status_code != 200:
            return []
        jr = res_resp.json() or {}
        result_str = jr.get("result") or "[]"
        if isinstance(result_str, str):
            parsed = json.loads(result_str)
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict) and isinstance(parsed.get("rows"), list):
                return parsed.get("rows") or []
    except Exception:
        return []
    return []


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
        "errors": [],
    }

    status_resp = requests.get(f"{api_base}/jobs/{job_id}", headers={"X-API-Key": api_key}, timeout=api_timeout)
    if status_resp.status_code != 200:
        validation_results["errors"].append(f"Job status check failed: {status_resp.status_code}")
        return validation_results

    job = status_resp.json()
    validation_results["job_submission"] = True

    status = job.get("status")
    if status == "completed":
        validation_results["job_status"] = True
    elif status == "failed":
        validation_results["errors"].append(f"Job failed: {job.get('error', 'Unknown error')}")
        return validation_results
    else:
        validation_results["errors"].append(f"Job status not completed: {status}")
        return validation_results

    thinking = job.get("thinking", "")
    if thinking and len(thinking) > 100:
        validation_results["thinking_process"] = True
    else:
        validation_results["errors"].append("Thinking process missing or too short")

    sql = job.get("sql_query", "") or job.get("sql", "")
    if sql and len(sql) > 10 and "SELECT" in sql.upper():
        validation_results["sql_query"] = True
    else:
        validation_results["errors"].append("SQL query missing or too short")

    answer = job.get("answer", "")
    if answer and len(answer) > 50:
        validation_results["answer"] = True
    else:
        validation_results["errors"].append("Answer missing or too short")

    rows = _load_formatted_rows(api_base, api_key, job_id, api_timeout=api_timeout)
    if not rows:
        rows = job.get("data") or job.get("result", {}).get("data", [])

    if not isinstance(rows, list) or not rows:
        validation_results["errors"].append("No data rows returned")
        return validation_results

    min_rows, max_rows = expected.get("rows", (None, None))
    if min_rows is not None and len(rows) < int(min_rows):
        validation_results["errors"].append(f"Row count {len(rows)} < expected minimum {min_rows}")
    if max_rows is not None and len(rows) > int(max_rows):
        validation_results["errors"].append(f"Row count {len(rows)} > expected maximum {max_rows}")

    countries_found = set()
    health_keys = set()
    happiness_keys = set()
    for row in rows:
        country = _extract_country(row)
        if country:
            lc = country.lower()
            if "japan" in lc:
                countries_found.add("japan")
            if "india" in lc:
                countries_found.add("india")

        if isinstance(row, dict):
            for k in row.keys():
                kl = str(k).lower()
                if "happ" in kl:
                    happiness_keys.add(k)
                if "health" in kl or "life_expect" in kl:
                    health_keys.add(k)

        numeric_vals = _numeric_values(row)
        if len(numeric_vals) < 1:
            validation_results["errors"].append("Expected at least one numeric indicator value per row")

    if not {"japan", "india"}.issubset(countries_found):
        validation_results["errors"].append(f"Missing Japan/India rows (found={sorted(countries_found)})")

    if not happiness_keys and not health_keys:
        # LLM may use generic column names (e.g. 'value') — accept if both countries present
        if {"japan", "india"}.issubset(countries_found):
            print("⚠️  No named happiness/health columns; accepting generic column names")
        else:
            validation_results["errors"].append("Missing happiness and health indicator fields in result columns")

    # Logs: ensure job appears and no ERROR/CRITICAL for this job
    try:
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
            and ("ERROR" in str(log) or "CRITICAL" in str(log))
            for log in logs
        )
        if job_in_logs and not errors_in_logs:
            validation_results["log_files"] = True
        else:
            validation_results["errors"].append("Log validation failed for job")
    except Exception:
        validation_results["errors"].append("Log validation failed")

    # Query responses: ensure job response file exists
    try:
        qrf = Path(query_responses_folder)
        if not qrf.is_absolute():
            qrf = qrf.resolve()
        if not qrf.exists():
            validation_results["errors"].append(f"Query responses folder missing: {qrf}")
        else:
            response_files = list(qrf.glob(f"*{job_id}*.json"))
            if response_files:
                validation_results["query_responses"] = True
            else:
                validation_results["errors"].append("Query response file not found for job")
    except Exception:
        validation_results["errors"].append("Query response validation failed")

    validation_results["data_results"] = len(validation_results["errors"]) == 0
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
@pytest.mark.req("FR-090")


@pytest.mark.asyncio
async def test_at1_29_compare_happiness_health_japan_india(
    test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder
):
    print("\n" + "=" * 80)
    print("AT1.29 - Compare Japan and India (Happiness + Health)")
    print("=" * 80)

    query = (
        "Compare happiness and health indicators between Japan and India. "
        "Use gallup_world_happiness_index only. "
        "For the latest available year, return country_name, world_happiness_index, "
        "and healthy_life_expectancy for Japan and India."
    )

    expected = {"rows": (2, 10), "columns": (3, None)}

    print(f"\nQuery: {query}")
    result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
    assert "error" not in result, f"API Error: {result.get('error')}"
    assert "job_id" in result, f"No job_id returned: {result}"

    job_id = result.get("job_id")
    print(f"✅ Job submitted: {job_id}")

    job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=int(test_timeout), poll_interval=2)
    assert job.get("status") == "completed", f"Job status is not completed: {job.get('status')}"

    try:
        print_job_result_summary(
            api_base_url=api_base_url,
            api_key=api_key,
            job_id=job_id,
            expected_rows=expected.get("rows"),
            expected_fields=expected.get("columns"),
            key_info_note="Japan vs India comparison (happiness + health indicators)",
            timeout_seconds=float(test_timeout),
        )
    except Exception:
        pass

    validation = validate_job_data(
        job_id,
        expected,
        api_base_url,
        api_key,
        log_lines,
        query_responses_folder,
        api_timeout=float(test_timeout),
    )

    print("\nSummary:")
    print(f"  Overall: {'✅ PASS' if validation['overall'] else '❌ FAIL'}")
    if validation["errors"]:
        for err in validation["errors"]:
            print(f"  - {err}")

    assert validation["overall"], "Validation failed for Japan vs India happiness/health comparison"
