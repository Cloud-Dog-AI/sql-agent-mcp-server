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
Description: AT1.1 - Most Corrupt Countries
Tests query "Identify the most corrupt countries" with comprehensive quality validation.

Related Requirements: UC1.1, FR1.34
Related Tasks: T1.0
Related Architecture: CC2.1, CC4.1
Related Tests: AT1.1

Recent Changes (max 10):
- [hash]: Created comprehensive test implementation with quality validation, get_config(), log files, query responses

**************************************************
"""

# Covers: FR-01
# Covers: FR-02
# Covers: FR-03
# Covers: FR-04
# Covers: FR-05
# Covers: FR-06
# Covers: FR-07
# Covers: FR-08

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
    """
    Schema-agnostic extraction: choose a likely country field and a likely corruption score field.
    """
    if isinstance(row, dict):
        items = list(row.items())
        # Country: prefer keys containing 'country' or 'name'
        country = None
        for k, v in items:
            kl = str(k).lower()
            if "country" in kl or kl.endswith("_name") or kl == "name":
                if v is not None and str(v).strip():
                    country = str(v).strip()
                    break
        if country is None:
            for _, v in items:
                if isinstance(v, str) and v.strip():
                    country = v.strip()
                    break

        # Score: prefer metric-like numeric columns, skip technical IDs/year.
        score = None
        exact_metric = []
        metric_first = []
        numeric_fallback = []
        for k, v in items:
            kl = str(k).lower()
            if any(skip in kl for skip in ("year", "row_index", "_id", "id", "code", "iso")):
                continue
            f = _coerce_float(v)
            if f is None:
                continue
            numeric_fallback.append(f)
            if kl in {"corruption_perception_index", "cpi", "corruption_index"}:
                exact_metric.append(f)
            if any(tok in kl for tok in ("corrupt", "index", "score", "rate", "value")):
                metric_first.append(f)

        if exact_metric:
            score = exact_metric[0]
        elif metric_first:
            score = metric_first[-1]
        elif numeric_fallback:
            bounded = [n for n in numeric_fallback if 0.0 <= n <= 100.0]
            score = bounded[-1] if bounded else numeric_fallback[-1]

        return country, score

    if isinstance(row, (list, tuple)) and row:
        country = next((str(v).strip() for v in row if isinstance(v, str) and str(v).strip()), None)
        nums = [_coerce_float(v) for v in row if _coerce_float(v) is not None]
        nums = [n for n in nums if n is not None]
        bounded = [n for n in nums if 0.0 <= n <= 100.0]
        score = bounded[-1] if bounded else (nums[-1] if nums else None)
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
        
        # Validate SQL query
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
            # For "most corrupt" we expect ascending ordering (lowest score first).
            has_asc = "ASC" in sql_upper or ("ORDER BY" in sql_upper and "DESC" not in sql_upper)
            has_limit = "LIMIT" in sql_upper
            
            if has_order_by and has_asc:
                validation_results['sql_query'] = True
                if has_limit:
                    print("  ✅ SQL query: PASS (ORDER BY ASC + LIMIT)")
                else:
                    print("  ✅ SQL query: PASS (ORDER BY ASC; LIMIT not detected)")
            else:
                print(f"  ⚠️  SQL query: Present but ORDER BY/LIMIT pattern not fully matched")
        else:
            print(f"  ❌ SQL query: Missing or too short")
        
        # Validate answer
        answer = job.get("answer", "")
        if answer and len(answer) > 50:
            validation_results['answer'] = True
            print(f"  ✅ Answer: PASS (length: {len(answer)})")
        else:
            print(f"  ❌ Answer: Missing or too short")
        
        # Prefer formatted rows with named columns when available.
        data = []
        try:
            formatted_resp = requests.get(
                f"{api_base}/jobs/{job_id}/result?format=json",
                headers={"X-API-Key": api_key},
                timeout=api_timeout,
            )
            if formatted_resp.status_code == 200:
                formatted_payload = formatted_resp.json() or {}
                formatted_result = formatted_payload.get("result")
                if isinstance(formatted_result, str) and formatted_result.strip():
                    parsed = json.loads(formatted_result)
                    if isinstance(parsed, list):
                        data = parsed
        except Exception:
            data = []
        if not data:
            data = job.get("data", [])

        # Validate data results
        if isinstance(data, list):
            expected_rows = expected.get("rows", None)
            expected_columns = expected.get("columns", None)

            if expected_rows is not None and len(data) != expected_rows:
                print(f"  ❌ Data results: FAIL (rows: {len(data)}, expected: {expected_rows})")
                return validation_results

            # Validate each row has a country + numeric score and that ordering is ASC by score
            countries = []
            scores = []
            for row in data:
                c, s = _extract_country_and_score(row)
                countries.append(c)
                scores.append(s)

            if any(c is None for c in countries):
                print("  ❌ Data results: FAIL (missing country value in at least one row)")
                return validation_results
            if any(s is None for s in scores):
                print("  ❌ Data results: FAIL (missing numeric score in at least one row)")
                return validation_results

            # Basic plausibility for an index-like score
            if any((s < 0.0 or s > 100.0) for s in scores if s is not None):
                print("  ❌ Data results: FAIL (score out of [0,100] range)")
                return validation_results

            # No duplicate countries
            if len(set(countries)) != len(countries):
                print("  ❌ Data results: FAIL (duplicate countries in results)")
                return validation_results

            # ASC ordering (allow equality)
            if any(scores[i] > scores[i + 1] for i in range(len(scores) - 1)):
                print("  ❌ Data results: FAIL (results not ordered ASC by score)")
                return validation_results

            # Column count check (if feasible)
            if expected_columns is not None and data:
                first = data[0]
                col_count = len(first.keys()) if isinstance(first, dict) else (len(first) if isinstance(first, (list, tuple)) else 0)
                if col_count < expected_columns:
                    print(f"  ❌ Data results: FAIL (columns: {col_count}, expected at least: {expected_columns})")
                    return validation_results

            validation_results["data_results"] = True
            print(f"  ✅ Data results: PASS (rows: {len(data)}, fields: {expected_columns})")
        else:
            print(f"  ⚠️  Data results: Not a list")
        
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
                key_info_note="Most corrupt countries (ORDER BY ASC; lowest CPI first)",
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
async def test_most_corrupt_countries(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """
    Test 'Identify the most corrupt countries' query
    
    Uses pytest fixtures from conftest.py which load configuration via:
    os.environ -> env file (--env parameter) -> config.yaml -> defaults.yaml
    
    Uses async patterns from src/servers/a2a/a2a_server.py for proper job polling
    """
    print("\n" + "="*80)
    print("AT1.1 - Most Corrupt Countries")
    print("="*80)
    
    query = "Identify the most corrupt countries"
    
    print(f"\nQuery: {query}")
    print("Expected Outcome:")
    print("  - 10 rows, 2 fields (country + corruption score/index)")
    print("  - Ordered ASC (lowest score = most corrupt first)")
    
    expected = {
        'rows': 10,
        'columns': 2,
    }
    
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
        job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=int(test_timeout), poll_interval=2)
        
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
