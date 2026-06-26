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
Description: AT1.19 - Semantic Interpretation: Most Corrupt Countries
Tests semantic interpretation for "most corrupt" query with correct ORDER BY direction.
Validates FR2.2.1, FR2.2.2, UC2.2.1

Related Requirements: FR2.2.1, FR2.2.2, UC2.2.1
Related Tasks: T2.9
Related Architecture: CC4.1
Related Tests: AT1.19

Recent Changes (max 10):
- [hash]: Enhanced with comprehensive quality validation, get_config(), log files, query responses

**************************************************
"""

import sys
from pathlib import Path
import requests
import json
import time
import re
from typing import Dict, Any
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.slow]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

import pytest
from tests.application.AT_SHARED_RESULT_SUMMARY import print_job_result_summary
from tests.application.AT1_SHARED_ASYNC_HELPER import wait_for_job_completion, submit_query_async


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
    """
    Comprehensive job data validation
    
    Args:
        job_id: Job ID to validate
        expected: Expected outcome specification
        
    Returns:
        Dictionary with validation results
    """
    validation_results = {
        'job_submission': False,
        'job_status': False,
        'thinking_process': False,
        'sql_query': False,
        'answer': False,
        'data_results': False,
        'log_files': False,
        'query_responses': False,
        'overall': False
    }
    
    try:
        # Get job status
        status_resp = requests.get(
            f"{api_base}/jobs/{job_id}",
            headers={"X-API-Key": api_key},
            timeout=api_timeout,
        )
        
        if status_resp.status_code != 200:
            print(f"  ❌ Job status check failed: {status_resp.status_code}")
            return validation_results
        
        job = status_resp.json()
        validation_results['job_submission'] = True
        
        # Validate status
        status = job.get("status")
        if status == "completed":
            validation_results['job_status'] = True
        elif status == "failed":
            print(f"  ❌ Job failed: {job.get('error', 'Unknown error')}")
            return validation_results
        else:
            print(f"  ⚠️  Job status: {status}")
            return validation_results
        
        # Validate thinking process
        thinking = job.get("thinking", "") or job.get("result", {}).get("thinking", "") or job.get("result", {}).get("answer", "")
        if thinking and len(thinking) > 100:
            validation_results['thinking_process'] = True
            print(f"  ✅ Thinking process: PASS (length: {len(thinking)})")
        else:
            print(f"  ❌ Thinking process: Missing or too short")
            return validation_results
        
        # Validate SQL query
        sql = job.get("sql_query", "") or job.get("sql", "") or job.get("result", {}).get("sql_query", "")
        
        if sql and len(sql) > 10:
            # Verify SQL has ORDER BY ASC for "most corrupt"
            sql_upper = sql.upper()
            has_order_by = "ORDER BY" in sql_upper
            # Most corrupt => lowest CPI first => ASC on CPI-like field
            has_asc = "ASC" in sql_upper
            has_corruption_field = ("CORRUP" in sql_upper) or ("CPI" in sql_upper)
            
            if has_order_by and has_asc and has_corruption_field:
                validation_results['sql_query'] = True
                print(f"  ✅ SQL query: PASS (ORDER BY ASC for most corrupt)")
            else:
                print("  ❌ SQL query: FAIL (missing ORDER BY ASC on corruption/CPI)")
                return validation_results
        else:
            print(f"  ❌ SQL query: Missing or too short")
            return validation_results
        
        # Validate answer
        answer = job.get("answer", "") or job.get("result", {}).get("answer", "")
        if answer and len(answer) > 50:
            validation_results['answer'] = True
            print(f"  ✅ Answer: PASS (length: {len(answer)})")
        else:
            print(f"  ❌ Answer: Missing or too short")
            return validation_results
        
        # Validate data results (prefer formatted results)
        rows: list[Any] = []
        try:
            res = requests.get(
                f"{api_base}/jobs/{job_id}/result?format=json",
                headers={"X-API-Key": api_key},
                timeout=api_timeout,
            )
            if res.status_code == 200:
                payload = res.json() or {}
                if isinstance(payload, dict) and isinstance(payload.get("result"), str):
                    parsed = json.loads(payload["result"])
                    if isinstance(parsed, list):
                        rows = parsed
                    elif isinstance(parsed, dict) and isinstance(parsed.get("rows"), list):
                        rows = parsed.get("rows") or []
        except Exception:
            rows = []

        if not rows and isinstance(job.get("data"), list):
            rows = job.get("data") or []

        if not isinstance(rows, list) or len(rows) < 1:
            print("  ❌ Data results: FAIL (no rows returned)")
            return validation_results

        # Basic semantic check: values should be non-decreasing (ASC) if numeric values are present.
        names: list[str] = []
        values: list[float] = []
        for r in rows:
            n, v = _extract_name_and_value(r)
            if n:
                names.append(n)
            if v is not None:
                values.append(float(v))
        if len(values) >= 2:
            for a, b in zip(values, values[1:]):
                if a > b + 1e-9:
                    print("  ❌ Data results: FAIL (numeric values not sorted ASC)")
                    return validation_results

        validation_results['data_results'] = True
        print(f"  ✅ Data results: PASS (rows: {len(rows)})")
        
        # Validate log files (required: job must be present; no ERROR/CRITICAL for successful jobs)
        try:
            log_resp = requests.get(
                f"{api_base}/logs?lines={log_lines}",
                headers={"X-API-Key": api_key},
                timeout=api_timeout,
            )
            if log_resp.status_code != 200:
                raise RuntimeError(f"Logs endpoint returned {log_resp.status_code}")
            logs = (log_resp.json() or {}).get('logs', []) or []
            job_in_logs = any((job_id in str(log)) or (f"[{job_id}]" in str(log)) for log in logs)
            if not job_in_logs:
                log_resp2 = requests.get(
                    f"{api_base}/logs?lines={int(log_lines) * int(log_lines)}",
                    headers={"X-API-Key": api_key},
                    timeout=api_timeout,
                )
                if log_resp2.status_code == 200:
                    logs = (log_resp2.json() or {}).get("logs", []) or []
                    job_in_logs = any((job_id in str(log)) or (f"[{job_id}]" in str(log)) for log in logs)

            errors_in_logs = any(
                (job_id in str(log) or f"[{job_id}]" in str(log))
                and re.search(r"\b(ERROR|CRITICAL)\b", str(log)) is not None
                for log in logs
            )
            if not job_in_logs:
                print("  ❌ Log files: FAIL (job not found in recent logs)")
                return validation_results
            if errors_in_logs:
                print("  ❌ Log files: FAIL (ERROR/CRITICAL entries present for this job)")
                return validation_results

            validation_results['log_files'] = True
            print("  ✅ Log files: PASS (job found, no errors)")
        except Exception as e:
            print(f"  ❌ Log files: FAIL (error accessing logs: {e})")
            return validation_results
        
        # Validate query responses file (required)
        try:
            qrf = Path(query_responses_folder)
            if not qrf.is_absolute():
                qrf = (project_root / qrf).resolve()
            if not qrf.exists():
                print(f"  ❌ Query responses: FAIL (folder does not exist: {qrf})")
                return validation_results
            response_files = list(qrf.glob(f"*{job_id}*.json"))
            if not response_files:
                print(f"  ❌ Query responses: FAIL (file not found for job {job_id})")
                return validation_results
            with open(response_files[0], 'r') as f:
                response_data = json.load(f)
            if response_data.get('job_id') == job_id or response_data.get('guid') == job.get('guid'):
                validation_results['query_responses'] = True
                print("  ✅ Query responses: PASS (file found and validated)")
            else:
                print("  ❌ Query responses: FAIL (file found but content mismatch)")
                return validation_results
        except Exception as e:
            print(f"  ❌ Query responses: FAIL (error checking file: {e})")
            return validation_results
        
        # Overall assessment
        all_critical = (
            validation_results['job_submission'] and
            validation_results['job_status'] and
            validation_results['thinking_process'] and
            validation_results['sql_query'] and
            validation_results['answer'] and
            validation_results['data_results'] and
            validation_results['log_files'] and
            validation_results['query_responses']
        )
        
        validation_results['overall'] = all_critical

        # End-of-test summary (question + rows/fields + key info)
        try:
            print_job_result_summary(
                api_base_url=api_base,
                api_key=api_key,
                job_id=job_id,
                expected_rows=expected.get("rows"),
                expected_fields=expected.get("columns"),
                key_info_note="Most corrupt semantic check; see sample rows",
                timeout_seconds=api_timeout,
            )
        except Exception:
            pass
        
    except Exception as e:
        print(f"  ❌ Validation error: {e}")
        import traceback
        traceback.print_exc()
    
    return validation_results
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-092")


@pytest.mark.asyncio
async def test_most_corrupt_countries(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test 'most corrupt countries' query uses correct ORDER BY ASC"""
    print("\n" + "="*80)
    print("AT1.19 - Most Corrupt Countries (Semantic Interpretation)")
    print("="*80)
    
    query = "Show me the most corrupt countries"
    
    print(f"\nQuery: {query}")
    print("Expected Outcome:")
    print("  - ORDER BY corruption_perception_index ASC (lowest = most corrupt)")
    print("  - Multiple rows with countries ordered by lowest CPI first")
    print("  - Scale interpretation applied (higher_is_better = false for corruption)")
    
    expected = {
        'rows': (1, None),  # At least 1 row
        'columns': None,  # Variable
    }
    
    print("\nSubmitting query...")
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

    status = job.get("status")
    if status == "failed":
        raise AssertionError(f"Job failed: {job.get('error')}")
    assert status == "completed", f"Job status is not completed: {status}"

    # Comprehensive validation
    print("\n" + "-"*80)
    print("Validation Results:")
    print("-"*80)

    validation = validate_job_data(
        job_id,
        expected,
        api_base_url,
        api_key,
        log_lines,
        query_responses_folder,
        api_timeout=float(test_timeout),
    )

    print("\n" + "-"*80)
    print("Summary:")
    print("-"*80)
    print(f"  Job Submission: {'✅ PASS' if validation['job_submission'] else '❌ FAIL'}")
    print(f"  Job Status: {'✅ PASS' if validation['job_status'] else '❌ FAIL'}")
    print(f"  Thinking Process: {'✅ PASS' if validation['thinking_process'] else '❌ FAIL'}")
    print(f"  SQL Query: {'✅ PASS' if validation['sql_query'] else '❌ FAIL'}")
    print(f"  Answer: {'✅ PASS' if validation['answer'] else '❌ FAIL'}")
    print(f"  Data Results: {'✅ PASS' if validation['data_results'] else '❌ FAIL'}")
    print(f"  Log Files: {'✅ PASS' if validation['log_files'] else '❌ FAIL'}")
    print(f"  Query Responses: {'✅ PASS' if validation['query_responses'] else '❌ FAIL'}")

    assert validation['overall'], "Critical validations failed"
    print("\n✅ TEST PASSED")


if __name__ == "__main__":
    # No hardcoded env file: caller must provide --env (tests fail hard without it).
    pytest.main([__file__, "-v", "-s", *sys.argv[1:]])
