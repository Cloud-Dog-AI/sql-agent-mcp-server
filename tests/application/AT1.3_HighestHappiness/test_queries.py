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
Description: AT1.3 - Highest Happiness Scores
Tests query "Which countries have the highest happiness scores?" with comprehensive quality validation.

Related Requirements: UC1.4, FR1.34
Related Tasks: T1.0
Related Architecture: CC2.1, CC4.1
Related Tests: AT1.3

Recent Changes (max 10):
- [hash]: Created comprehensive test implementation with quality validation
- [hash]: Updated to use pytest fixtures and proper configuration hierarchy
- [hash]: Updated to use async patterns from src/servers/a2a/a2a_server.py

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
import asyncio
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.slow]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

# Import shared async helpers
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


def _extract_country_and_score(row: Any) -> tuple[str | None, float | None]:
    # Prefer dict rows (named columns) for robustness.
    if isinstance(row, dict):
        # Country
        country = None
        for k, v in row.items():
            kl = str(k).lower()
            if "country" in kl or kl.endswith("_name") or kl == "name":
                if v is not None and str(v).strip():
                    country = str(v).strip()
                    break
        if country is None:
            for v in row.values():
                if isinstance(v, str) and v.strip():
                    country = v.strip()
                    break

        # Score: prefer numeric values in a plausible happiness range.
        candidates: list[float] = []
        fallback: list[float] = []
        for k, v in row.items():
            kl = str(k).lower()
            if "year" in kl or "rank" in kl:
                continue
            f = _coerce_float(v)
            if f is None:
                continue
            fallback.append(f)
            if 0.0 <= f <= 10.0:
                candidates.append(f)
        score = candidates[0] if candidates else (fallback[0] if fallback else None)
        return country, score

    # List/tuple rows: pick first string as country and first plausible score.
    if isinstance(row, (list, tuple)):
        country = next((str(v).strip() for v in row if isinstance(v, str) and str(v).strip()), None)
        nums = [_coerce_float(v) for v in row]
        nums = [n for n in nums if n is not None]
        candidates = [n for n in nums if 0.0 <= n <= 10.0]
        score = candidates[0] if candidates else (nums[0] if nums else None)
        return country, score

    return None, None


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
        # Handle both old format (thinking at top level) and new format (thinking in result)
        thinking = job.get("thinking", "") or job.get("result", {}).get("thinking", "") or job.get("result", {}).get("answer", "")
        if thinking and len(thinking) > 100:
            has_discovery = "discovery" in thinking.lower() or "phase 1" in thinking.lower()
            has_tool_execution = "tool" in thinking.lower() or "phase 2" in thinking.lower()
            has_sql_generation = "sql" in thinking.lower() or "phase 3" in thinking.lower()
            if has_discovery or has_tool_execution or has_sql_generation:
                validation_results['thinking_process'] = True
                print(f"  ✅ Thinking process: PASS (length: {len(thinking)})")
            else:
                print(f"  ⚠️  Thinking process: Present but phases not clearly identified")
        else:
            print(f"  ❌ Thinking process: Missing or too short")
        
        # Validate SQL query (structure; schema-agnostic)
        # Handle both old format (sql at top level) and new format (sql in result)
        sql = job.get("sql_query", "") or job.get("sql", "") or job.get("result", {}).get("sql_query", "")
        if not sql:
            answer = job.get("answer", "") or job.get("result", {}).get("answer", "")
            if answer:
                sql_match = re.search(r'```sql\s*(.*?)```', answer, re.DOTALL)
                if sql_match:
                    sql = sql_match.group(1).strip()
                if not sql:
                    sql_match = re.search(r'SQL:\s*(.*?)(?:\n\n|\n```|$)', answer, re.DOTALL)
                    if sql_match:
                        sql = sql_match.group(1).strip()
        
        if sql and len(sql) > 10:
            sql_upper = sql.upper()
            has_order_by = "ORDER BY" in sql_upper
            has_desc = "DESC" in sql_upper
            has_limit = (" LIMIT " in sql_upper) or (" TOP " in sql_upper)

            if has_order_by and has_desc and has_limit:
                validation_results["sql_query"] = True
                print("  ✅ SQL query: PASS (ORDER BY DESC + LIMIT/TOP)")
            else:
                print("  ❌ SQL query: FAIL (missing ORDER BY DESC and/or LIMIT/TOP)")
        else:
            print(f"  ❌ SQL query: Missing or too short")
        
        # Validate answer
        # Handle both old format (answer at top level) and new format (answer in result)
        answer = job.get("answer", "") or job.get("result", {}).get("answer", "")
        if answer and len(answer) > 50:
            validation_results['answer'] = True
            print(f"  ✅ Answer: PASS (length: {len(answer)})")
        else:
            print(f"  ❌ Answer: Missing or too short")
        
        # Validate data results (prefer formatted result for named columns)
        data_rows = None
        try:
            res_resp = requests.get(
                f"{api_base}/jobs/{job_id}/result?format=json",
                headers={"X-API-Key": api_key},
                timeout=api_timeout,
            )
            if res_resp.status_code == 200:
                jr = res_resp.json() or {}
                result_str = jr.get("result") or "[]"
                if isinstance(result_str, str):
                    data_rows = json.loads(result_str)
        except Exception:
            data_rows = None

        if data_rows is None:
            data_rows = job.get("data") or job.get("result", {}).get("data", [])

        if isinstance(data_rows, list) and len(data_rows) > 0:
            # Row expectations
            expected_rows = expected.get("rows")
            if isinstance(expected_rows, tuple):
                min_rows = int(expected_rows[0])
                max_rows = int(expected_rows[1]) if expected_rows[1] is not None else None
                if len(data_rows) < min_rows or (max_rows is not None and len(data_rows) > max_rows):
                    print(f"  ❌ Data results: FAIL (rows: {len(data_rows)}, expected range: {expected_rows})")
                    return validation_results

            # Extract country + score and verify sorting
            countries: list[str] = []
            scores: list[float] = []
            for row in data_rows:
                c, s = _extract_country_and_score(row)
                if c is not None:
                    countries.append(c)
                if s is not None:
                    scores.append(float(s))

            if len(countries) < 3:
                print("  ❌ Data results: FAIL (not enough country values)")
                return validation_results
            if len(scores) < 3:
                print("  ❌ Data results: FAIL (not enough numeric score values)")
                return validation_results

            # Sorting check (DESC)
            for a, b in zip(scores, scores[1:]):
                if a + 1e-9 < b:
                    print("  ❌ Data results: FAIL (scores not sorted DESC)")
                    return validation_results

            validation_results["data_results"] = True
            print(f"  ✅ Data results: PASS (rows: {len(data_rows)})")
        else:
            print("  ❌ Data results: No data returned")
        
        # Validate log files
        try:
            log_resp = requests.get(f"{api_base}/logs?lines={log_lines}", headers={"X-API-Key": api_key}, timeout=api_timeout)
            if log_resp.status_code == 200:
                logs = log_resp.json().get('logs', [])
                # Some log lines may include a bracketed variant like "[JOB-000123]".
                job_in_logs = any((job_id in str(log)) or (f"[{job_id}]" in str(log)) for log in logs)
                # Be precise: only treat ERROR/CRITICAL level log lines as job errors.
                errors_in_logs = any(
                    (job_id in str(log) or f"[{job_id}]" in str(log))
                    and re.search(r"\b(ERROR|CRITICAL)\b", str(log)) is not None
                    for log in logs
                )
                if job_in_logs and not errors_in_logs:
                    validation_results['log_files'] = True
                    print(f"  ✅ Log files: PASS (job found, no errors)")
                elif errors_in_logs:
                    validation_results["overall"] = False
                    print("  ❌ Log files: FAIL (ERROR/CRITICAL entries present for this job)")
                    return validation_results
                else:
                    # In RULES.md terms this is a real validation failure (tests must not pass with partial checks).
                    validation_results["overall"] = False
                    print(f"  ❌ Log files: FAIL (job not found in recent logs)")
                    return validation_results
        except Exception as e:
            validation_results["overall"] = False
            print(f"  ❌ Log files: FAIL (error accessing logs: {e})")
            return validation_results
        
        # Validate query responses file
        try:
            query_responses_path = Path(query_responses_folder)
            if not query_responses_path.is_absolute():
                query_responses_path = (project_root / query_responses_path).resolve()
            if query_responses_path.exists():
                response_files = list(query_responses_path.glob(f"*{job_id}*.json"))
                if response_files:
                    with open(response_files[0], 'r') as f:
                        response_data = json.load(f)
                    if response_data.get('job_id') == job_id or response_data.get('guid') == job.get('guid'):
                        validation_results['query_responses'] = True
                        print(f"  ✅ Query responses: PASS (file found and validated)")
                    else:
                        print(f"  ⚠️  Query responses: File found but content mismatch")
                else:
                    print(f"  ⚠️  Query responses: File not found for job {job_id}")
            else:
                print(f"  ⚠️  Query responses: Folder does not exist: {query_responses_path}")
        except Exception as e:
            print(f"  ⚠️  Query responses: Error checking file: {e}")
        
        # Overall assessment
        all_critical = (
            validation_results['job_submission'] and validation_results['job_status'] and
            validation_results['sql_query'] and validation_results['answer'] and validation_results['data_results']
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
                key_info_note="Top-ranked countries by a happiness-style score (DESC order)",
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
async def test_highest_happiness_scores(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """
    Test 'Which countries have the highest happiness scores?' query
    
    Uses pytest fixtures from conftest.py which load configuration via:
    os.environ -> env file (--env parameter) -> config.yaml -> defaults.yaml
    
    Uses async patterns from src/servers/a2a/a2a_server.py for proper job polling
    """
    print("\n" + "="*80)
    print("AT1.3 - Highest Happiness Scores")
    print("="*80)
    
    query = "Show the top 10 countries by happiness score (latest year), ordered descending. Return country and numeric score."
    
    print(f"\nQuery: {query}")
    print("Expected Outcome:")
    print("  - Multiple rows (top-ranked countries)")
    print("  - Country + numeric score")
    print("  - Ordered DESC by score")
    
    expected = {"rows": (3, 50), "columns": 2}
    
    print("\nSubmitting query...")
    try:
        # Submit query asynchronously
        result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
        
        assert "error" not in result, f"API Error: {result.get('error')}"
        assert "job_id" in result, f"No job_id returned: {result}"
        
        job_id = result.get("job_id")
        print(f"✅ Job submitted: {job_id}")
        print("Waiting for completion...")
        
        start_time = time.time()
        
        # Wait for job completion using async pattern from src/
        job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
        
        elapsed = time.time() - start_time
        print(f"\n✅ Query completed in {elapsed:.1f}s")
        
        status = job.get("status")
        
        if status == "failed":
            error_msg = job.get('error', 'Unknown error')
            print(f"\n❌ Job failed: {error_msg}")
            assert False, f"Job failed: {error_msg}"
        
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
        print(f"  Log Files: {'✅ PASS' if validation['log_files'] else '⚠️  PARTIAL'}")
        print(f"  Query Responses: {'✅ PASS' if validation['query_responses'] else '⚠️  PARTIAL'}")
        
        assert validation['overall'], "Critical validations failed"
        print("\n✅ TEST PASSED")
        
    except AssertionError:
        raise
    except TimeoutError as e:
        print(f"\n❌ {e}")
        assert False, str(e)
    except Exception as e:
        print(f"\n❌ Test error: {e}")
        import traceback
        traceback.print_exc()
        raise


if __name__ == "__main__":
    # For direct execution, pass through CLI args (caller must provide --env)
    pytest.main([__file__, "-v", "-s"] + sys.argv[1:])
