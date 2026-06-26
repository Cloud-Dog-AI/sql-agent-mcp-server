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
Description: AT1.10 - Highest Obesity Levels Comparison
Tests query "Which has the highest levels of obesity - Japan, Sweden or Chile?" with comprehensive quality validation.

Related Requirements: UC1.9, FR1.34
Related Tasks: T1.0
Related Architecture: CC2.1, CC4.1
Related Tests: AT1.10

Recent Changes (max 10):
- [hash]: Created comprehensive test implementation with quality validation, get_config(), log files, query responses

**************************************************
"""

import sys
import os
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
from tests.application.AT1_SHARED_ASYNC_HELPER import wait_for_job_completion, submit_query_async
from tests.application.AT_SHARED_RESULT_SUMMARY import print_job_result_summary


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
    """Comprehensive job data validation"""
    validation_results = {
        'job_submission': False, 'job_status': False, 'thinking_process': False,
        'sql_query': False, 'answer': False, 'data_results': False,
        'log_files': False, 'query_responses': False, 'overall': False
    }
    
    try:
        status_resp = requests.get(f"{api_base}/jobs/{job_id}", headers={"X-API-Key": api_key}, timeout=api_timeout)
        if status_resp.status_code != 200:
            print(f"  ❌ Job status check failed: {status_resp.status_code}")
            return validation_results
        
        job = status_resp.json()
        validation_results['job_submission'] = True
        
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
        
        # Validate SQL query - require ORDER BY DESC for "highest" comparison
        sql = job.get("sql_query", "") or job.get("sql", "") or job.get("result", {}).get("sql_query", "")
        
        if sql and len(sql) > 10:
            sql_upper = sql.upper()
            has_order_by = "ORDER BY" in sql_upper
            has_desc = "DESC" in sql_upper
            
            if has_order_by and has_desc:
                validation_results['sql_query'] = True
                print(f"  ✅ SQL query: PASS (ORDER BY DESC)")
            else:
                print("  ❌ SQL query: FAIL (missing ORDER BY DESC)")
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
        
        # Validate data results (prefer formatted results; some endpoints wrap JSON in payload['result'])
        rows = []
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

        if rows:
            exp_rows = expected.get("rows")
            if isinstance(exp_rows, int) and len(rows) != exp_rows:
                print(f"  ❌ Data results: FAIL (rows: {len(rows)}, expected: {exp_rows})")
                return validation_results

            # Verify required countries are present and results are ordered DESC by numeric value
            names: list[str] = []
            values: list[float] = []
            for row in rows:
                n, v = _extract_name_and_value(row)
                if n:
                    names.append(n.strip())
                if v is not None:
                    values.append(float(v))

            required = {"japan", "sweden", "chile"}
            got = {n.lower() for n in names}
            if not required.issubset(got):
                print(f"  ❌ Data results: FAIL (missing required countries; got: {sorted(got)})")
                return validation_results
            if len(values) < 3:
                print("  ❌ Data results: FAIL (missing numeric values)")
                return validation_results
            for a, b in zip(values, values[1:]):
                if a + 1e-9 < b:
                    print("  ❌ Data results: FAIL (values not sorted DESC)")
                    return validation_results

            validation_results["data_results"] = True
            print(f"  ✅ Data results: PASS (rows: {len(rows)})")
        else:
            data = job.get("data", [])
            if isinstance(data, list) and len(data) > 0:
                exp_rows = expected.get("rows")
                if isinstance(exp_rows, int) and len(data) != exp_rows:
                    print(f"  ❌ Data results: FAIL (rows: {len(data)}, expected: {exp_rows})")
                    return validation_results

                # Fallback: only validate presence of the required countries and DESC order if possible
                names = []
                values = []
                for row in data:
                    n, v = _extract_name_and_value(row)
                    if n:
                        names.append(n.strip())
                    if v is not None:
                        values.append(float(v))
                required = {"japan", "sweden", "chile"}
                got = {n.lower() for n in names}
                if not required.issubset(got):
                    print(f"  ❌ Data results: FAIL (missing required countries; got: {sorted(got)})")
                    return validation_results
                if len(values) >= 2:
                    for a, b in zip(values, values[1:]):
                        if a + 1e-9 < b:
                            print("  ❌ Data results: FAIL (values not sorted DESC)")
                            return validation_results

                validation_results["data_results"] = True
                print(f"  ✅ Data results: PASS (rows: {len(data)})")
            else:
                print("  ❌ Data results: No data returned")
                return validation_results
        
        # Validate log files (required: job must be present; no ERROR/CRITICAL for successful jobs)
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
            validation_results['job_submission'] and validation_results['job_status'] and
            validation_results['thinking_process'] and
            validation_results['sql_query'] and validation_results['answer'] and validation_results['data_results'] and
            validation_results['log_files'] and validation_results['query_responses']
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
                key_info_note="Multi-country comparison; see sample rows and fields",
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
@pytest.mark.req("FR-090")


@pytest.mark.asyncio
async def test_at1_10(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test three-country obesity comparison (highest first)"""
    print("\n" + "="*80)
    print("AT1.10 - Highest Obesity Levels Comparison")
    print("="*80)
    
    query = "Which has the highest levels of obesity - Japan, Sweden or Chile?"
    
    print(f"\nQuery: {query}")
    print("Expected Outcome:")
    print("  - 3 rows, 2 columns (country, obesity_rate/score)")
    print("  - Includes Japan, Sweden, Chile")
    print("  - Ordered DESC (highest obesity first)")
    
    expected = {'rows': 3, 'columns': 2}
    
    print("\nSubmitting query...")
    result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
    assert "error" not in result, f"API Error: {result.get('error')}"
    assert "job_id" in result, f"No job_id returned: {result}"

    job_id = result.get("job_id")
    print(f"✅ Job submitted: {job_id}")
    print("Waiting for completion...")

    start_time = time.time()
    job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
    elapsed = time.time() - start_time
    print(f"\n✅ Query completed in {elapsed:.1f}s")

    status = job.get("status")
    if status == "failed":
        raise AssertionError(f"Job failed: {job.get('error')}")
    assert status == "completed", f"Job status is not completed: {status}"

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

    assert validation["overall"], "Critical validations failed"
    print("\n✅ TEST PASSED")


if __name__ == "__main__":
    # No hardcoded env file: caller must provide --env (tests fail hard without it).
    pytest.main([__file__, "-v", "-s", *sys.argv[1:]])
