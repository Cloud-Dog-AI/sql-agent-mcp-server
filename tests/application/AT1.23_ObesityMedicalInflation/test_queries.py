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
Description: AT1.23 - Obesity and Medical Inflation Correlation
Tests multi-table query with temporal join to prevent Cartesian products.
Validates FR2.2.3 (Temporal Join Warnings), UC2.2.2 (Temporal Join Queries)

Related Requirements: FR2.2.3, UC2.2.2
Related Tasks: T2.9
Related Architecture: CC4.1
Related Tests: AT1.23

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

# Import shared async helpers
from tests.application.AT1_SHARED_ASYNC_HELPER import wait_for_job_completion, submit_query_async

import pytest
from tests.application.AT_SHARED_RESULT_SUMMARY import print_job_result_summary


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
            return validation_results
        
        # Validate SQL query:
        # - Must JOIN on iso_code (no cartesian products)
        # - Must constrain the medical-inflation source to a single year (latest), because who_obesity has no year
        # - Must NOT join on row_index
        sql = job.get("sql_query", "") or job.get("sql", "") or job.get("result", {}).get("sql_query", "")
        
        if sql and len(sql) > 10:
            sql_upper = sql.upper()
            has_join = "JOIN" in sql_upper
            has_on_or_using = (" ON " in sql_upper) or (" USING " in sql_upper)
            uses_row_index = "ROW_INDEX" in sql_upper
            has_iso_join_key = "ISO_CODE" in sql_upper

            # Year constraint: accept MAX(year) pattern or explicit ORDER BY year DESC LIMIT 1 patterns.
            med = (expected.get("meta") or {})
            medical_table = str(med.get("medical_table") or "").upper()
            has_max_year = "MAX(YEAR)" in sql_upper
            has_year_constrained = has_max_year or bool(re.search(r'ORDER\\s+BY\\s+\\w*\\.?YEAR\\s+DESC\\s+LIMIT\\s+1', sql_upper))
            if medical_table:
                has_year_constrained = has_year_constrained and (medical_table in sql_upper)
            
            if has_join and has_on_or_using and has_iso_join_key and has_year_constrained and not uses_row_index:
                validation_results['sql_query'] = True
                print(f"  ✅ SQL query: PASS (iso_code join + latest-year constrained medical inflation source)")
            else:
                print("  ❌ SQL query: FAIL (missing iso_code join and/or latest-year constraint, or uses row_index)")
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
        
        # Validate data results - check for duplicates (Cartesian product indicator)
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

        countries: list[str] = []
        for row in rows:
            if isinstance(row, dict):
                ck = next((k for k in row.keys() if "country" in str(k).lower()), None)
                countries.append(str(row.get(ck) or "").strip() if ck else "")
            elif isinstance(row, (list, tuple)) and len(row) > 0:
                countries.append(str(row[0]).strip())
        countries = [c for c in countries if c]
        if countries:
            duplicates = len(countries) - len(set(countries))
            if duplicates != 0:
                print(f"  ❌ Data results: FAIL ({duplicates} duplicate country labels detected)")
                return validation_results

        validation_results['data_results'] = True
        print(f"  ✅ Data results: PASS (rows: {len(rows)})")
        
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
                logs = _fetch_logs(int(log_lines) * int(log_lines))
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
                print(f"  ✅ Query responses: PASS (file found and validated)")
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

        try:
            print_job_result_summary(
                api_base_url=api_base,
                api_key=api_key,
                job_id=job_id,
                expected_rows=expected.get("rows"),
                expected_fields=expected.get("columns"),
                key_info_note="Multi-table correlation output; see fields and sample rows",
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
async def test_obesity_medical_inflation(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test multi-table query with temporal join prevents Cartesian products"""
    print("\n" + "="*80)
    print("AT1.23 - Obesity and Medical Inflation Correlation")
    print("="*80)
    
    # Discover required tables/columns from in-memory context (API-only; no hardcoding).
    ctx = requests.get(
        f"{api_base_url}/context/full",
        headers={"X-API-Key": api_key},
        timeout=float(test_timeout),
    ).json() or {}
    tables = ctx.get("tables") or []

    medical_table = None
    medical_metric_col = None
    medical_country_col = None
    for t in tables:
        if not isinstance(t, dict):
            continue
        name = str(t.get("name") or "")
        cols = t.get("columns") or (t.get("schema") or {}).get("columns") or {}
        if not isinstance(cols, dict):
            continue
        col_names = [str(c) for c in cols.keys()]
        col_lower = {c.lower(): c for c in col_names}
        text = (name + " " + " ".join(col_names) + " " + str(t.get("description") or "")).lower()

        # Prefer an explicit medical trend/inflation table (fast, unambiguous).
        if ("medical" in text) and ("trend" in text or "inflation" in text):
            if ("iso_code" in col_lower) and ("year" in col_lower):
                if "country_name" in col_lower:
                    medical_country_col = col_lower["country_name"]
                # Prefer net medical trend, otherwise gross.
                for pref in ("net_medical_trend", "gross_medical_trend", "general_inflation_rate"):
                    if pref in col_lower:
                        medical_table = name
                        medical_metric_col = col_lower[pref]
                        break
        if medical_table:
            break

    assert medical_table and medical_metric_col, "No medical inflation/trend source found in /context/full"

    obesity_table = None
    obesity_metric_col = None
    obesity_country_col = None
    for t in tables:
        if not isinstance(t, dict):
            continue
        name = str(t.get("name") or "")
        cols = t.get("columns") or (t.get("schema") or {}).get("columns") or {}
        if not isinstance(cols, dict):
            continue
        col_names = [str(c) for c in cols.keys()]
        col_lower = {c.lower(): c for c in col_names}
        text = (name + " " + " ".join(col_names) + " " + str(t.get("description") or "")).lower()

        if "obes" in text and ("iso_code" in col_lower):
            if "country_name" in col_lower:
                obesity_country_col = col_lower["country_name"]

            # Prefer a BMI>30 percent metric, otherwise fall back to any obesity-like rate.
            preferred = [
                "percent_of_population_that_are_obese_bmi_gt_30_for_both",
                "percent_of_population_that_are_obese_bmi_gt_30",
                "obesity_rate",
            ]
            for pref in preferred:
                if pref in col_lower:
                    obesity_table = name
                    obesity_metric_col = col_lower[pref]
                    break
            if not obesity_metric_col:
                for c in col_names:
                    lc = c.lower()
                    if ("obes" in lc) and ("percent" in lc or "rate" in lc) and ("bmi" in lc or "30" in lc):
                        obesity_table = name
                        obesity_metric_col = c
                        break
        if obesity_table and obesity_metric_col:
            break

    assert obesity_table and obesity_metric_col, "No obesity source found in /context/full"

    country_select = None
    if obesity_country_col:
        country_select = f"{obesity_table}.{obesity_country_col}"
    elif medical_country_col:
        country_select = f"{medical_table}.{medical_country_col}"
    else:
        country_select = f"{medical_table}.iso_code"

    query = (
        f"Using WHO obesity rates (BMI>30) in {obesity_table} and Aon medical trend/inflation rates in {medical_table}, "
        f"identify the latest year in {medical_table} (MAX(year)) and filter to that year. "
        f"Join {obesity_table} to {medical_table} on iso_code (do NOT join on row_index). "
        f"Return {country_select} as country_name, {obesity_table}.{obesity_metric_col} as obesity_rate, "
        f"{medical_table}.{medical_metric_col} as medical_inflation_or_trend. "
        f"Order by obesity_rate DESC and medical_inflation_or_trend DESC and limit 10. "
        f"Use table names {obesity_table} and {medical_table}."
    )
    
    print(f"\nQuery: {query}")
    print("Expected Outcome:")
    print("  - JOIN uses iso_code and avoids cartesian products")
    print("  - Medical inflation/trend source is constrained to its latest year (MAX(year))")
    print("  - Results should not be duplicated")
    print("  - Each country should appear once per time period")
    print("  - SQL must NOT join on row_index")
    
    expected = {
        'rows': (1, None),
        'columns': None,
        'meta': {'medical_table': medical_table, 'obesity_table': obesity_table},
    }
    
    print("\nSubmitting query...")
    try:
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
        print(f"  Log Files: {'✅ PASS' if validation['log_files'] else '❌ FAIL'}")
        print(f"  Query Responses: {'✅ PASS' if validation['query_responses'] else '❌ FAIL'}")
        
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
    # No hardcoded env file: caller must provide --env (tests fail hard without it).
    pytest.main([__file__, "-v", "-s", *sys.argv[1:]])
