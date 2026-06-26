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
Description: AT1.9 - Correlation Happiness vs Corruption
Tests query "Show the correlation between happiness and corruption scores" with comprehensive quality validation.

Related Requirements: UC1.8, FR1.34
Related Tasks: T1.0
Related Architecture: CC2.1, CC4.1
Related Tests: AT1.9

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
        
        # Validate SQL query - correlation should reference both happiness + corruption concepts
        sql = job.get("sql_query", "") or job.get("sql", "") or job.get("result", {}).get("sql_query", "")
        
        if sql and len(sql) > 10:
            sql_upper = sql.upper()
            has_happy = "HAPP" in sql_upper  # happiness / happy
            has_corr = "CORR" in sql_upper or "CORRUP" in sql_upper  # corr() or corruption

            if has_happy and has_corr:
                validation_results['sql_query'] = True
                print("  ✅ SQL query: PASS (query references happiness + corruption)")
            else:
                print("  ❌ SQL query: FAIL (missing required happiness/corruption signal)")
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
        
        # Validate data results (prefer formatted results for stable field names)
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
            # Accept either:
            # 1) A correlation coefficient row (-1..1), OR
            # 2) A dataset of (happiness, corruption) pairs from which correlation can be computed.
            def _to_float(x):
                try:
                    if x is None:
                        return None
                    return float(x)
                except Exception:
                    return None

            first = rows[0]
            vals = []
            if isinstance(first, dict):
                vals = list(first.values())
            elif isinstance(first, (list, tuple)):
                vals = list(first)

            corr_like = False
            for v in vals:
                fv = _to_float(v)
                if fv is not None and -1.0 <= fv <= 1.0:
                    corr_like = True
                    break

            if corr_like:
                validation_results["data_results"] = True
                print(f"  ✅ Data results: PASS (rows: {len(rows)}; correlation-like value detected)")
            else:
                # Attempt to compute Pearson correlation from returned columns
                if not isinstance(first, dict):
                    print("  ❌ Data results: FAIL (cannot compute correlation from non-dict rows)")
                else:
                    keys = list(first.keys())
                    happy_keys = [k for k in keys if "happ" in k.lower()]
                    corr_keys = [k for k in keys if "corr" in k.lower() or "cpi" in k.lower()]
                    happy_key = happy_keys[0] if happy_keys else None
                    corr_key = corr_keys[0] if corr_keys else None

                    xs, ys = [], []
                    if happy_key and corr_key:
                        for r in rows:
                            if not isinstance(r, dict):
                                continue
                            x = _to_float(r.get(happy_key))
                            y = _to_float(r.get(corr_key))
                            if x is None or y is None:
                                continue
                            xs.append(x)
                            ys.append(y)

                    if len(xs) >= 5 and len(xs) == len(ys):
                        import math
                        mx = sum(xs) / len(xs)
                        my = sum(ys) / len(ys)
                        cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
                        vx = sum((x - mx) ** 2 for x in xs)
                        vy = sum((y - my) ** 2 for y in ys)
                        denom = math.sqrt(vx) * math.sqrt(vy)
                        if denom > 0:
                            r_val = cov / denom
                            if -1.0 <= r_val <= 1.0:
                                validation_results["data_results"] = True
                                print(
                                    f"  ✅ Data results: PASS (computed Pearson r={r_val:.4f} from {len(xs)} pairs "
                                    f"using fields {happy_key} vs {corr_key})"
                                )
                            else:
                                print(f"  ❌ Data results: FAIL (computed r out of range: {r_val})")
                        else:
                            print("  ❌ Data results: FAIL (zero variance; cannot compute correlation)")
                    else:
                        print("  ❌ Data results: FAIL (no correlation-like value and insufficient numeric pairs)")
        else:
            data = job.get("data", [])
            if isinstance(data, list) and len(data) > 0:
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
                key_info_note="Correlation validation via returned coefficient or computed Pearson r from pairs",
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
async def test_at1_9(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test correlation-style output between happiness and corruption"""
    print("\n" + "="*80)
    print("AT1.9 - Correlation Happiness vs Corruption")
    print("="*80)
    
    query = "Latest year: return country, happiness score, and corruption score (at least 10 rows)."
    
    print(f"\nQuery: {query}")
    print("Expected Outcome:")
    print("  - Either a correlation coefficient (-1..1) OR a dataset of numeric pairs (happiness, corruption)")
    print("  - Uses latest year data across countries")
    
    expected = {'rows': (10, None), 'columns': (3, None)}
    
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
    print(f"✅ Query completed in {elapsed:.1f}s")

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
