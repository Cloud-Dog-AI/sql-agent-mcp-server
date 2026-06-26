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
Description: AT1.4fr - Top 5 Highest Obesity Rates (French)
Tests query "Montrez-moi les 5 pays avec les taux d'obésité les plus élevés" with comprehensive quality validation.

Related Requirements: UC1.4, FR1.34
Related Tasks: T1.0
Related Architecture: CC2.1, CC4.1
Related Tests: AT1.4fr

Recent Changes (max 10):
- [hash]: Created French version of AT1.4a test for obesity rates query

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

import pytest
import asyncio
from tests.application.AT_SHARED_RESULT_SUMMARY import print_job_result_summary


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
        api_timeout = int(expected.get("api_timeout"))
        status_resp = requests.get(f"{api_base}/jobs/{job_id}", headers={"X-API-Key": api_key}, timeout=api_timeout)
        if status_resp.status_code != 200:
            return validation_results
        
        job_data = status_resp.json() or {}
        validation_results['job_submission'] = True
        validation_results['job_status'] = job_data.get("status") == "completed"
        
        # Validate thinking process
        thinking = job_data.get("thinking", "") or (job_data.get("result") or {}).get("thinking", "")
        if thinking and len(str(thinking)) > 50:
            validation_results["thinking_process"] = True
        
        # Validate SQL query shape: ORDER BY DESC + LIMIT 5 + obesity hint
        sql = job_data.get("sql_query", "") or job_data.get("sql", "")
        if sql and len(str(sql)) > 10:
            sql_str = str(sql)
            sql_upper = sql_str.upper()
            has_order_by = "ORDER BY" in sql_upper
            has_desc = "DESC" in sql_upper
            has_limit_5 = bool(re.search(r"\bLIMIT\s+5\b", sql_str, re.IGNORECASE))
            has_obes_hint = "obes" in sql_str.lower()
            if has_order_by and has_desc and has_limit_5 and has_obes_hint:
                validation_results["sql_query"] = True
        
        # Validate answer
        answer = job_data.get("answer", "") or (job_data.get("result") or {}).get("answer", "")
        if answer and len(str(answer)) > 10:
            validation_results["answer"] = True
        
        # Validate data results (prefer formatted rows with names)
        expected_rows = expected.get("rows")
        expected_columns = expected.get("columns")

        rows = _parse_formatted_rows(api_base, api_key, job_id, timeout_seconds=api_timeout)
        if not rows and isinstance(job_data.get("data"), list):
            rows = job_data.get("data") or []

        if isinstance(expected_rows, int):
            assert len(rows) == expected_rows, f"Expected {expected_rows} rows, got {len(rows)}"

        if rows and isinstance(rows[0], dict):
            country_key, value_key = _extract_country_and_value(rows)
            assert country_key and value_key, f"Could not infer country/value keys from row keys: {list(rows[0].keys())}"
            values = []
            countries = []
            for r in rows:
                c = str((r.get(country_key) or "")).strip()
                v = _coerce_float(r.get(value_key))
                assert c, f"Missing country value in row: {r}"
                assert v is not None, f"Missing numeric obesity value for key '{value_key}' in row: {r}"
                assert 0.0 <= v <= 100.0, f"Obesity percentage out of range: {v}"
                countries.append(c)
                values.append(v)
            assert len(set(countries)) == len(countries), "Duplicate country rows returned"
            assert values == sorted(values, reverse=True), f"Expected DESC ordering, got: {values}"
            if isinstance(expected_columns, int):
                assert len(rows[0].keys()) == expected_columns, f"Expected {expected_columns} columns, got {len(rows[0].keys())}"
            validation_results["data_results"] = True
        elif rows and isinstance(rows[0], (list, tuple)):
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
                assert 0.0 <= v <= 100.0, f"Obesity percentage out of range: {v}"
                values.append(v)
            assert values == sorted(values, reverse=True), f"Expected DESC ordering, got: {values}"
            validation_results["data_results"] = True
        
        # Overall validation
        validation_results['overall'] = all([
            validation_results['job_status'],
            validation_results['thinking_process'],
            validation_results['sql_query'],
            validation_results['answer'],
            validation_results['data_results']
        ])

        # End-of-test summary (question + rows/fields + key info)
        try:
            print_job_result_summary(
                api_base_url=api_base,
                api_key=api_key,
                job_id=job_id,
                expected_rows=expected.get("rows"),
                expected_fields=expected.get("columns"),
                key_info_note="French query; top 5 obesity rates (DESC)",
            )
        except Exception:
            pass
        
        return validation_results
        
    except Exception as e:
        print(f"Validation error: {e}")
        return validation_results
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-090")


@pytest.mark.asyncio
async def test_at1_4fr_top_5_highest_obesity_french(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test AT1.4fr: Top 5 Highest Obesity Rates (French)"""

    # French natural-language query (API will generate SQL)
    query = (
        "Montrez-moi les 5 pays avec les taux d'obésité les plus élevés. "
        "Pour la découverte, utilisez aussi le mot-clé anglais 'obesity'. "
        "Excluez les lignes où le pays est manquant et filtrez les valeurs hors plage (0 à 100)."
    )

    print(f"\nQuery: {query}")
    print("Expected Outcome:")
    print("  - 5 rows, 2 columns (country, obesity percentage)")
    print("  - Ordered DESC (highest first)")
    print("  - Only valid percentages (0–100) and non-empty country values")
    
    expected = {'rows': 5, 'columns': 2, 'api_timeout': int(test_timeout)}
    
    print("\nSubmitting query...")
    result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=int(test_timeout))
    assert "error" not in result, f"API Error: {result.get('error')}"
    assert "job_id" in result, f"No job_id returned: {result}"

    job_id = result.get("job_id")
    print(f"✅ Job submitted: {job_id}")
    print("Waiting for completion...")

    start_time = time.time()
    job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
    elapsed = time.time() - start_time
    print(f"✅ Query completed in {elapsed:.1f}s")

    status = job.get("status")
    if status == "failed":
        raise AssertionError(f"Job failed: {job.get('error')}")
    assert status == "completed", f"Job status is not completed: {status}"

    validation = validate_job_data(job_id, expected, api_base_url, api_key, log_lines, query_responses_folder)
    assert validation["overall"], "Validation failed"
    print("\n✅ TEST PASSED")


if __name__ == "__main__":
    # No hardcoded env file: caller must provide --env (tests fail hard without it).
    pytest.main([__file__, "-v", "-s", *sys.argv[1:]])
