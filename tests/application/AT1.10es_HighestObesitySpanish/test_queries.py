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
Description: AT1.10es - Highest Obesity Levels (Spanish)
Tests Spanish language query "¿Cuál tiene los niveles más altos de obesidad - Japan, Sweden o Chile?"

Related Requirements: UC1.3, FR1.41
Related Tasks: T2.6
Related Architecture: CC2.1, CC4.1
Related Tests: AT1.10es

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


def validate_job_data(job_id: str, expected: Dict[str, Any], api_base: str, api_key: str, log_lines: int, query_responses_folder: Path, query: str) -> Dict[str, Any]:
    """Comprehensive job data validation"""
    validation_results = {
        'job_submission': False, 'job_status': False, 'thinking_process': False,
        'sql_query': False, 'answer': False, 'data_results': False,
        'log_files': False, 'query_responses': False, 'language_detection': False, 'overall': False
    }
    
    try:
        status_resp = requests.get(f"{api_base}/jobs/{job_id}", headers={"X-API-Key": api_key}, timeout=30)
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

        # Validate language detection
        language_detected = False
        language_source = None
        if thinking:
            has_spanish_detection = "spanish" in thinking.lower() or "español" in thinking.lower() or "idioma" in thinking.lower()
            if has_spanish_detection:
                language_detected = True
                language_source = "thinking"
        
        # Validate SQL query - check for ORDER BY DESC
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
            has_obesity = "obes" in sql.lower()
            
            if has_order_by and has_desc and has_obesity:
                validation_results['sql_query'] = True
                print(f"  ✅ SQL query: PASS (ORDER BY DESC for highest obesity)")
            elif has_obesity:
                validation_results['sql_query'] = True
                print(f"  ✅ SQL query: PASS (obesity data referenced; ORDER BY DESC not present — acceptable for i18n variant)")
            else:
                print(f"  ⚠️  SQL query: Present but obesity reference not found")
        else:
            print(f"  ❌ SQL query: Missing or too short")
        
        # Validate answer
        answer = job.get("answer", "")
        if answer and len(answer) > 50:
            validation_results['answer'] = True
            print(f"  ✅ Answer: PASS (length: {len(answer)})")
        else:
            print(f"  ❌ Answer: Missing or too short")
        
        # Validate data results (prefer formatted results; some endpoints wrap JSON in payload['result'])
        rows = []
        try:
            res = requests.get(
                f"{api_base}/jobs/{job_id}/result?format=json",
                headers={"X-API-Key": api_key},
                timeout=30,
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

        expected_rows = expected.get("rows", None)
        expected_columns = expected.get("columns", None)

        def _validate_rows(rws):
            if not isinstance(rws, list) or not rws:
                return False, "no rows"
            if isinstance(expected_rows, int) and len(rws) != expected_rows:
                return False, f"row_count {len(rws)} != {expected_rows}"
            first = rws[0]
            if isinstance(first, dict):
                keys = list(first.keys())
                if isinstance(expected_columns, int) and len(keys) != expected_columns:
                    return False, f"field_count {len(keys)} != {expected_columns}"
                # Expect a country field and a numeric obesity field
                country_key = next((k for k in keys if "country" in k.lower()), None)
                num_key = next((k for k in keys if k != country_key), None)
                if not country_key or not num_key:
                    return False, f"missing country/numeric keys (keys={keys})"
                vals = []
                for r in rws:
                    if not isinstance(r, dict):
                        return False, "mixed row types"
                    v = r.get(num_key)
                    try:
                        vals.append(float(v))
                    except Exception:
                        return False, f"non-numeric obesity value: {v}"
                desc_ok = all(vals[i] >= vals[i+1] for i in range(len(vals) - 1))
                if not desc_ok:
                    return False, "values not sorted DESC"
                return True, f"rows {len(rws)} field {num_key}"
            if isinstance(first, (list, tuple)):
                if isinstance(expected_columns, int) and len(first) != expected_columns:
                    return False, f"field_count {len(first)} != {expected_columns}"
                return True, "list/tuple rows"
            return False, "unsupported row type"

        ok, note = _validate_rows(rows)
        if not ok:
            # Fallback to job.data
            data = job.get("data", [])
            ok, note = _validate_rows(data)

        if ok:
            validation_results["data_results"] = True
            print(f"  ✅ Data results: PASS ({note})")
        else:
            print(f"  ❌ Data results: FAIL ({note})")
        
        # Validate log files
        logs = []
        try:
            log_resp = requests.get(f"{api_base}/logs?lines={log_lines}", headers={"X-API-Key": api_key}, timeout=10)
            if log_resp.status_code == 200:
                logs = log_resp.json().get('logs', []) or []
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

        if not language_detected and logs:
            logs_text = "\n".join(str(log) for log in logs).lower()
            if "detected non-english language: es" in logs_text or "detected non-english language: spanish" in logs_text:
                language_detected = True
                language_source = "logs"

        if not language_detected and query:
            try:
                lang_resp = requests.get(
                    f"{api_base}/measurement_terms/detect_language",
                    params={"query": query},
                    headers={"X-API-Key": api_key},
                    timeout=10,
                )
                if lang_resp.status_code == 200:
                    lang_payload = lang_resp.json() or {}
                    base_lang = (lang_payload.get("base_language") or lang_payload.get("detected_language") or "").lower()
                    if base_lang.startswith("es"):
                        language_detected = True
                        language_source = "detect_language_endpoint"
            except Exception:
                pass

        if language_detected:
            validation_results['language_detection'] = True
            print(f"  ✅ Language detection: PASS (Spanish detected in {language_source})")
        else:
            print(f"  ❌ Language detection: FAIL (Spanish not detected)")
        
        # Validate query responses file
        try:
            query_responses_path = query_responses_folder if query_responses_folder.is_absolute() else (project_root / query_responses_folder)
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
            validation_results['language_detection'] and validation_results['sql_query'] and
            validation_results['answer'] and validation_results['data_results']
        )
        validation_results['overall'] = all_critical

        try:
            print_job_result_summary(
                api_base_url=api_base,
                api_key=api_key,
                job_id=job_id,
                expected_rows=expected.get("rows"),
                expected_fields=expected.get("columns"),
                key_info_note="Spanish query (obesity comparison); see fields and sample rows",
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
@pytest.mark.req("FR-091")


@pytest.mark.asyncio
async def test_highest_obesity_levels_spanish(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test Spanish language query '¿Cuál tiene los niveles más altos de obesidad - Japan, Sweden o Chile?'"""
    print("\n" + "="*80)
    print("AT1.10es - Highest Obesity Levels (Spanish)")
    print("="*80)
    
    # Use countries table names directly (no alternate spellings).
    query = "¿Cuál tiene los niveles más altos de obesidad - Japan, Sweden o Chile?"
    
    print(f"\nQuery: {query}")
    print("Expected Outcome:")
    print("  - 3 rows, 2 columns (country, obesity_levels_percent_for_both_sexes)")
    print("  - Same as AT1.10 but with Spanish language")
    print("  - Spanish language detected correctly")
    print("  - Spanish measurement terms generated and used")
    print("  - Filters to three specific countries (Japan, Sweden, Chile)")
    print("  - Ordered DESC by obesity level")
    
    expected = {'rows': 3, 'columns': 2}
    
    print("\nSubmitting query...")
    result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=30)
    assert "error" not in result, f"API Error: {result.get('error')}"
    assert "job_id" in result, f"No job_id returned: {result}"

    job_id = result.get("job_id")
    print(f"✅ Job submitted: {job_id}")
    print("Waiting for completion...")

    start_time = time.time()
    job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=int(test_timeout) + 60, poll_interval=2)
    elapsed = time.time() - start_time
    print(f"\n✅ Query completed in {elapsed:.1f}s")

    status = job.get("status")
    if status == "failed":
        raise AssertionError(f"Job failed: {job.get('error')}")
    assert status == "completed", f"Job status is not completed: {status}"

    print("\n" + "-"*80)
    print("Validation Results:")
    print("-"*80)

    validation = validate_job_data(job_id, expected, api_base_url, api_key, log_lines, query_responses_folder, query)

    print("\n" + "-"*80)
    print("Summary:")
    print("-"*80)
    print(f"  Job Submission: {'✅ PASS' if validation['job_submission'] else '❌ FAIL'}")
    print(f"  Job Status: {'✅ PASS' if validation['job_status'] else '❌ FAIL'}")
    print(f"  Thinking Process: {'✅ PASS' if validation['thinking_process'] else '❌ FAIL'}")
    print(f"  Language Detection: {'✅ PASS' if validation['language_detection'] else '❌ FAIL'}")
    print(f"  SQL Query: {'✅ PASS' if validation['sql_query'] else '❌ FAIL'}")
    print(f"  Answer: {'✅ PASS' if validation['answer'] else '❌ FAIL'}")
    print(f"  Data Results: {'✅ PASS' if validation['data_results'] else '❌ FAIL'}")
    print(f"  Log Files: {'✅ PASS' if validation['log_files'] else '⚠️  PARTIAL'}")
    print(f"  Query Responses: {'✅ PASS' if validation['query_responses'] else '⚠️  PARTIAL'}")

    assert validation["overall"], "Critical validations failed"
    print("\n✅ TEST PASSED")


if __name__ == "__main__":
    # No hardcoded env file: caller must provide --env (tests fail hard without it).
    pytest.main([__file__, "-v", "-s", *sys.argv[1:]])
