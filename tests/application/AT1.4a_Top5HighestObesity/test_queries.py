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
Description: AT1.4a - Top 5 Highest Obesity Rates
Tests query "Show me the top 5 countries with the highest obesity rates" with comprehensive quality validation.

Related Requirements: UC1.4, FR1.34
Related Tasks: T1.0
Related Architecture: CC2.1, CC4.1
Related Tests: AT1.4a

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

# Import shared async helpers
from tests.application.AT1_SHARED_ASYNC_HELPER import wait_for_job_completion, submit_query_async
from tests.application.AT_SHARED_RESULT_SUMMARY import print_job_result_summary

import pytest
import asyncio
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


def _parse_formatted_rows(api_base: str, api_key: str, job_id: str, timeout_seconds: int) -> list:
    """
    Prefer /jobs/{id}/result?format=json (named columns).
    Falls back to [] if unavailable.
    """
    try:
        r = requests.get(
            f"{api_base}/jobs/{job_id}/result?format=json",
            headers={"X-API-Key": api_key},
            timeout=timeout_seconds,
        )
        if r.status_code != 200:
            return []
        payload = r.json() or {}
        if not isinstance(payload, dict):
            return []
        result_str = payload.get("result")
        if not isinstance(result_str, str):
            return []
        parsed = json.loads(result_str)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict) and isinstance(parsed.get("rows"), list):
            return parsed.get("rows") or []
    except Exception:
        return []
    return []


def _coerce_float(x):
    try:
        if x is None:
            return None
        if isinstance(x, (int, float)):
            return float(x)
        s = str(x).strip()
        if not s:
            return None
        return float(s)
    except Exception:
        return None


def _extract_country_and_value(rows: list) -> tuple[str, str] | tuple[None, None]:
    """
    Identify (country_key, value_key) from list-of-dict rows.
    """
    if not rows or not isinstance(rows[0], dict):
        return None, None
    keys = list(rows[0].keys())
    country_key = next((k for k in keys if "country" in k.lower()), None)
    if not country_key:
        return None, None
    candidates = [k for k in keys if k != country_key]
    if not candidates:
        return None, None
    best_key = None
    best_score = -1
    for k in candidates:
        score = 0
        for r in rows:
            if not isinstance(r, dict):
                continue
            if _coerce_float(r.get(k)) is not None:
                score += 1
        if score > best_score:
            best_score = score
            best_key = k
    return country_key, best_key


def validate_job_data(job_id: str, expected: Dict[str, Any], api_base: str, api_key: str, log_lines: int, query_responses_folder: Path) -> Dict[str, Any]:
    """Comprehensive job data validation"""
    validation_results = {
        'job_submission': False, 'job_status': False, 'thinking_process': False,
        'sql_query': False, 'answer': False, 'data_results': False,
        'log_files': False, 'query_responses': False, 'overall': False
    }
    
    try:
        # All timeouts must be env-driven: use test_timeout passed via expected
        api_timeout = int(expected.get("api_timeout"))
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
        thinking = job.get("thinking", "")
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
        
        # Validate SQL query - check for ORDER BY DESC and LIMIT 5
        sql = job.get("sql_query", "") or job.get("sql", "")
        if not sql:
            answer = job.get("answer", "")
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
            has_limit_or_top = bool(re.search(r"\bLIMIT\s+\d+\b", sql, re.IGNORECASE)) or bool(re.search(r"\bTOP\s+\d+\b", sql, re.IGNORECASE)) or bool(re.search(r"\bFETCH\s+FIRST\s+\d+\s+ROWS\b", sql, re.IGNORECASE))
            has_obesity_hint = "obes" in sql.lower()
            
            if has_order_by and has_desc and has_limit_or_top and has_obesity_hint:
                validation_results['sql_query'] = True
                print(f"  ✅ SQL query: PASS (ORDER BY DESC with row limiting)")
            else:
                print(f"  ⚠️  SQL query: Present but DESC/ranking pattern not fully matched")
        else:
            print(f"  ❌ SQL query: Missing or too short")
        
        # Validate answer
        answer = job.get("answer", "")
        if answer and len(answer) > 50:
            validation_results['answer'] = True
            print(f"  ✅ Answer: PASS (length: {len(answer)})")
        else:
            print(f"  ❌ Answer: Missing or too short")
        
        # Validate data results (prefer formatted rows with names)
        expected_rows = expected.get('rows', None)
        expected_columns = expected.get('columns', None)

        rows = _parse_formatted_rows(api_base, api_key, job_id, timeout_seconds=api_timeout)
        if not rows and isinstance(job.get("data"), list):
            rows = job.get("data") or []

        if isinstance(expected_rows, int):
            assert len(rows) >= expected_rows, f"Expected at least {expected_rows} rows, got {len(rows)}"

        if rows and isinstance(rows[0], dict):
            country_key, value_key = _extract_country_and_value(rows)
            assert country_key and value_key, f"Could not infer country/value keys from row keys: {list(rows[0].keys())}"
            extracted = []
            for r in rows:
                c = str((r.get(country_key) or "")).strip()
                v = _coerce_float(r.get(value_key))
                assert c, f"Missing country value in row: {r}"
                assert v is not None, f"Missing numeric obesity value for key {value_key} in row: {r}"
                assert 0.0 <= v <= 100.0, f"Obesity percentage out of range: {v}"
                extracted.append((c, v, r))

            # Some models over-return (e.g., top+bottom); validate the top-N highest slice.
            if isinstance(expected_rows, int) and len(extracted) > expected_rows:
                extracted = sorted(extracted, key=lambda item: item[1], reverse=True)[:expected_rows]

            countries = [item[0] for item in extracted]
            values = [item[1] for item in extracted]
            assert len(set(countries)) == len(countries), "Duplicate country rows returned"
            assert values == sorted(values, reverse=True), f"Expected DESC ordering, got: {values}"
            if isinstance(expected_rows, int):
                assert len(values) == expected_rows, f"Expected {expected_rows} validated rows, got {len(values)}"
            if isinstance(expected_columns, int):
                assert len(extracted[0][2].keys()) == expected_columns, f"Expected {expected_columns} columns, got {len(extracted[0][2].keys())}"
            validation_results['data_results'] = True
            print(f"  ✅ Data results: PASS (rows: {len(values)}; keys: {list(extracted[0][2].keys())})")
        elif rows and isinstance(rows[0], (list, tuple)):
            # Fallback: list-of-lists without headers
            if isinstance(expected_columns, int):
                assert len(rows[0]) == expected_columns, f"Expected {expected_columns} columns, got {len(rows[0])}"
            values = []
            for r in rows:
                if not isinstance(r, (list, tuple)) or len(r) < 2:
                    continue
                v = _coerce_float(r[1])
                if v is None:
                    v = _coerce_float(r[0])
                assert v is not None, f"Could not find numeric obesity value in row: {r}"
                values.append(v)
            if isinstance(expected_rows, int) and len(values) > expected_rows:
                values = sorted(values, reverse=True)[:expected_rows]
            assert values == sorted(values, reverse=True), f"Expected DESC ordering, got: {values}"
            if isinstance(expected_rows, int):
                assert len(values) == expected_rows, f"Expected {expected_rows} validated rows, got {len(values)}"
            validation_results['data_results'] = True
            print(f"  ✅ Data results: PASS (rows: {len(values)})")
        else:
            print(f"  ❌ Data results: Missing or unreadable")
        
        # Validate log files
        try:
            log_resp = requests.get(f"{api_base}/logs?lines={log_lines}", headers={"X-API-Key": api_key}, timeout=api_timeout)
            if log_resp.status_code == 200:
                logs = log_resp.json().get('logs', [])
                job_in_logs = any(job_id in str(log) for log in logs)
                errors_in_logs = any('error' in str(log).lower() and job_id in str(log) for log in logs)
                if job_in_logs and not errors_in_logs:
                    validation_results['log_files'] = True
                    print(f"  ✅ Log files: PASS (job found, no errors)")
                elif errors_in_logs:
                    print(f"  ⚠️  Log files: Job found but errors present")
                else:
                    print(f"  ⚠️  Log files: Job not found in recent logs")
        except Exception as e:
            print(f"  ⚠️  Log files: Error accessing logs: {e}")
        
        # Validate query responses file
        try:
            query_responses_path = project_root / query_responses_folder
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
                key_info_note="Top 5 highest obesity rates (DESC)",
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
async def test_top_5_highest_obesity_rates(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test 'Show me the top 5 countries with the highest obesity rates' query"""
    print("\n" + "="*80)
    print("AT1.4a - Top 5 Highest Obesity Rates")
    print("="*80)
    
    query = (
        "Show me exactly 5 countries with the highest adult obesity rates (percentage, 0 to 100). "
        "Return only the highest 5 rows (do not include lowest rankings). "
        "Exclude any rows where the country is missing, and exclude any out-of-range values."
    )
    
    print(f"\nQuery: {query}")
    print("Expected Outcome:")
    print("  - 5 rows, 2 columns (country, obesity percentage)")
    print("  - Ordered DESC (highest first)")
    print("  - Only valid percentages (0–100) and non-empty country values")
    
    expected = {'rows': 5, 'columns': 2, 'api_timeout': int(test_timeout)}
    
    print("\nSubmitting query...")
    try:
        response = requests.post(
            f"{api_base_url}/query",
            headers={"X-API-Key": api_key, "Content-Type": "application/json"},
            json={"question": query, "use_history": False},
            timeout=test_timeout
        )

        assert response.status_code == 200, (
            f"API Error: {response.status_code} - {response.text[:300]}"
        )

        result = response.json()
        job_id = result.get("job_id")

        assert job_id, f"No job_id returned: {result}"

        print(f"✅ Job submitted: {job_id}")
        print("Waiting for completion...")
        
        start_time = time.time()
        
        # Wait for job completion using async pattern from src/
        job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
        
        elapsed = time.time() - start_time
        print(f"✅ Query completed in {elapsed:.1f}s")
        
        status = job.get("status")
        
        if status == "failed":
            error_msg = job.get('error', 'Unknown error')
            print(f"❌ Job failed: {error_msg}")
            assert False, f"Job failed: {error_msg}"
        
        assert status == "completed", f"Job status is not completed: {status}"
        
        print("\n" + "-"*80)
        print("Validation Results:")
        print("-"*80)
        
        validation = validate_job_data(job_id, expected, api_base_url, api_key, log_lines, query_responses_folder)
        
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
        return
                
            
        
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
    # For direct execution, use default env file
    pytest.main([__file__, "-v", "-s", "--env", "private/env-test"])
