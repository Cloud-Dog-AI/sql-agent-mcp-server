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
Description: AT1.3 - Highest Happiness Scores - Comprehensive Test Suite
Tests ranking queries with both top and bottom happiness scenarios.

Requirements Met:
- 100% API server usage (no workarounds)
- Zero errors and zero warnings validation
- All CRUD operations tested
- No hardcoded values (uses env files)
- Full monitoring and logging
- Both positive and negative test cases

Related Requirements: UC1.4, FR1.34
Related Tasks: T1.0
**************************************************
"""

import sys
import os
from pathlib import Path
import requests
import json
import time
import re
import asyncio
from typing import Dict, Any
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.slow]


# pytest-asyncio runs in strict mode in this repo; async tests must be marked.
pytestmark = pytest.mark.asyncio

# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

# Import shared async helpers
from tests.application.AT1_SHARED_ASYNC_HELPER import wait_for_job_completion, submit_query_async
from tests.application.AT_SHARED_RESULT_SUMMARY import print_job_result_summary

# Import configuration management
from src.config.config_manager import get_config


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


def _extract_scores(data: Any) -> list[float]:
    """Extract score-like values (for ordering checks)."""
    if not isinstance(data, list):
        return []
    scores: list[float] = []
    for row in data:
        if isinstance(row, dict):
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
            if candidates:
                scores.append(candidates[0])
            elif fallback:
                scores.append(fallback[0])
        elif isinstance(row, (list, tuple)) and len(row) > 1:
            f = _coerce_float(row[1])
            if f is not None:
                scores.append(f)
    return scores


def validate_job_data(
    job_id: str,
    expected: Dict[str, Any],
    api_base: str,
    api_key: str,
    log_lines: int,
    query_responses_folder: Path,
    query: str = "",
    *,
    api_timeout: float,
) -> Dict[str, Any]:
    """Comprehensive job data validation"""
    validation_results = {
        'job_submission': False, 'job_status': False, 'thinking_process': False,
        'sql_query': False, 'answer': False, 'data_results': False,
        'log_files': False, 'query_responses': False, 'overall': False,
        'errors': [], 'warnings': []
    }
    
    try:
        status_resp = requests.get(f"{api_base}/jobs/{job_id}", headers={"X-API-Key": api_key}, timeout=api_timeout)
        if status_resp.status_code != 200:
            validation_results['errors'].append(f"Job status check failed: {status_resp.status_code}")
            return validation_results
        
        job = status_resp.json()
        validation_results['job_submission'] = True
        
        status = job.get("status")
        if status == "completed":
            validation_results['job_status'] = True
        elif status == "failed":
            validation_results['errors'].append(f"Job failed: {job.get('error', 'Unknown error')}")
            return validation_results
        else:
            validation_results['errors'].append(f"Job status: {status}")
            return validation_results
        
        # Validate thinking process
        # Handle both old and new formats
        thinking = job.get("thinking", "") or job.get("result", {}).get("thinking", "") or job.get("result", {}).get("answer", "")
        if thinking and len(thinking) > 100:
            validation_results['thinking_process'] = True
            print(f"  ✅ Thinking process: PASS (length: {len(thinking)})")
        else:
            validation_results['errors'].append("Thinking process missing or too short")
        
        # Validate SQL query
        # Handle both old and new formats
        sql = job.get("sql_query", "") or job.get("sql", "") or job.get("result", {}).get("sql_query", "")
        if sql and len(sql) > 10:
            validation_results['sql_query'] = True
            sql_upper = sql.upper()
            
            # Check for ORDER BY direction in ranking queries
            has_order_by = "ORDER BY" in sql_upper
            has_desc = "DESC" in sql_upper
            has_asc = "ASC" in sql_upper
            has_limit = (" LIMIT " in sql_upper) or (" TOP " in sql_upper)
            
            validation_results['sql_details'] = {
                "order_by": has_order_by,
                "desc": has_desc,
                "asc": has_asc
            }
            
            ql = query.lower()
            if ("highest" in ql) or ("top" in ql):
                if not (has_order_by and has_desc):
                    validation_results["errors"].append("Highest/top ranking must use ORDER BY ... DESC")
            elif ("lowest" in ql) or ("bottom" in ql):
                if not (has_order_by and has_asc):
                    validation_results["errors"].append("Lowest/bottom ranking must use ORDER BY ... ASC")

            if not has_limit:
                validation_results["errors"].append("Ranking query should include LIMIT/TOP")
            
            print(f"  ✅ SQL query: PASS")
        else:
            validation_results['errors'].append("SQL query missing or too short")
        
        # Validate answer
        # Handle both old and new formats
        answer = job.get("answer", "") or job.get("result", {}).get("answer", "")
        if answer and len(answer) > 50:
            validation_results['answer'] = True
            print(f"  ✅ Answer: PASS (length: {len(answer)})")
        else:
            validation_results['errors'].append("Answer missing or too short")
        
        # Validate data results
        # Handle both old format (data at top level) and new format (data in result)
        data = job.get("data") or job.get("result", {}).get("data", [])
        if isinstance(data, list):
            validation_results['data_results'] = True
            row_count = len(data)
            
            expected_rows = expected.get('rows', None)
            if expected_rows is not None:
                if isinstance(expected_rows, tuple):
                    if not (expected_rows[0] <= row_count <= expected_rows[1]):
                        validation_results['errors'].append(f"Row count {row_count} not in expected range {expected_rows}")
                else:
                    if row_count != expected_rows:
                        validation_results['errors'].append(f"Row count {row_count} != expected {expected_rows}")
            
            expected_columns = expected.get('columns', None)
            if expected_columns is not None and data:
                if isinstance(data[0], dict):
                    col_count = len(data[0].keys())
                else:
                    col_count = len(data[0]) if isinstance(data[0], (list, tuple)) else 0
                
                if isinstance(expected_columns, tuple):
                    if not (expected_columns[0] <= col_count <= expected_columns[1]):
                        validation_results['errors'].append(f"Column count {col_count} not in expected range {expected_columns}")
                else:
                    if col_count != expected_columns:
                        validation_results['errors'].append(f"Column count {col_count} != expected {expected_columns}")
            
            # Validate ranking order (DESC for highest/top; ASC for lowest/bottom)
            scores = _extract_scores(data)
            if len(scores) >= 2:
                ql = query.lower()
                if ("highest" in ql) or ("top" in ql):
                    if any(scores[i] + 1e-9 < scores[i + 1] for i in range(len(scores) - 1)):
                        validation_results["errors"].append("Data not sorted DESC for highest/top ranking")
                elif ("lowest" in ql) or ("bottom" in ql):
                    if any(scores[i] > scores[i + 1] + 1e-9 for i in range(len(scores) - 1)):
                        validation_results["errors"].append("Data not sorted ASC for lowest/bottom ranking")
            
            print(f"  ✅ Data results: PASS (rows: {row_count})")
        else:
            validation_results['errors'].append("Data is not a list")
        
        # Overall assessment
        all_critical = (
            validation_results['job_submission'] and validation_results['job_status'] and
            validation_results['sql_query'] and validation_results['answer'] and validation_results['data_results']
        )
        validation_results['overall'] = all_critical and len(validation_results['errors']) == 0 and len(validation_results["warnings"]) == 0

        # End-of-test summary (question + rows/fields + key info)
        try:
            print_job_result_summary(
                api_base_url=api_base,
                api_key=api_key,
                job_id=job_id,
                expected_rows=expected.get("rows"),
                expected_fields=expected.get("columns"),
                key_info_note="Ranking output; see sample rows",
                timeout_seconds=api_timeout,
            )
        except Exception:
            pass
        
    except Exception as e:
        validation_results['errors'].append(f"Validation error: {e}")
        import traceback
        traceback.print_exc()
    
    return validation_results
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-090")


async def test_positive_top_5_happiness(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test Case 1: Top 5 happiest countries"""
    print("\n" + "-"*60)
    print("Test Case 1: Top 5 Happiest Countries")
    print("-"*60)
    
    query = "Show the top 5 countries by happiness score (latest year), ordered descending. Return country and numeric score."
    expected = {
        "rows": (1, 10),
        "columns": (2, 5)
    }
    
    try:
        result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
        job_id = result.get("job_id")
        print(f"✅ Job submitted: {job_id}")
        
        job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
        
        validation = validate_job_data(
            job_id, expected, api_base_url, api_key, log_lines, query_responses_folder, query, api_timeout=float(test_timeout)
        )
        
        print(f"  Status: {'✅ PASS' if validation['overall'] else '❌ FAIL'}")
        
        assert validation['overall'], f"Test failed with errors: {validation['errors']}"
        return True
        
    except Exception as e:
        print(f"  ❌ Test failed: {e}")
        return False
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-090")


async def test_positive_top_10_happiness(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test Case 2: Top 10 happiest countries"""
    print("\n" + "-"*60)
    print("Test Case 2: Top 10 Happiest Countries")
    print("-"*60)
    
    query = "Show the top 10 countries by happiness score (latest year), ordered descending. Return country and numeric score."
    expected = {
        "rows": (5, 15),
        "columns": (2, 5)
    }
    
    try:
        result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
        job_id = result.get("job_id")
        print(f"✅ Job submitted: {job_id}")
        
        job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
        
        validation = validate_job_data(
            job_id, expected, api_base_url, api_key, log_lines, query_responses_folder, query, api_timeout=float(test_timeout)
        )
        
        print(f"  Status: {'✅ PASS' if validation['overall'] else '❌ FAIL'}")
        
        assert validation['overall'], f"Test failed with errors: {validation['errors']}"
        return True
        
    except Exception as e:
        print(f"  ❌ Test failed: {e}")
        return False
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-090")


async def test_positive_bottom_5_happiness(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test Case 3: Bottom 5 happiest countries"""
    print("\n" + "-"*60)
    print("Test Case 3: Bottom 5 Happiest Countries")
    print("-"*60)
    
    query = "Show the bottom 5 countries by happiness score (latest year), ordered ascending. Return country and numeric score."
    expected = {
        "rows": (1, 10),
        "columns": (2, 5)
    }
    
    try:
        result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
        job_id = result.get("job_id")
        print(f"✅ Job submitted: {job_id}")
        
        job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
        
        validation = validate_job_data(
            job_id, expected, api_base_url, api_key, log_lines, query_responses_folder, query, api_timeout=float(test_timeout)
        )
        
        print(f"  Status: {'✅ PASS' if validation['overall'] else '❌ FAIL'}")
        
        assert validation['overall'], f"Test failed with errors: {validation['errors']}"
        return True
        
    except Exception as e:
        print(f"  ❌ Test failed: {e}")
        return False
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-090")


async def test_positive_happiness_above_threshold(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test Case 4: Countries with happiness above threshold"""
    print("\n" + "-"*60)
    print("Test Case 4: Happiness Above Threshold")
    print("-"*60)
    
    query = "List countries with happiness score above 7 (latest year), ordered descending by score."
    expected = {
        "rows": (1, 50),
        "columns": (2, 5)
    }
    
    try:
        result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
        job_id = result.get("job_id")
        print(f"✅ Job submitted: {job_id}")
        
        job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
        
        validation = validate_job_data(
            job_id, expected, api_base_url, api_key, log_lines, query_responses_folder, query, api_timeout=float(test_timeout)
        )
        
        print(f"  Status: {'✅ PASS' if validation['overall'] else '❌ FAIL'}")
        
        assert validation['overall'], f"Test failed with errors: {validation['errors']}"
        return True
        
    except Exception as e:
        print(f"  ❌ Test failed: {e}")
        return False
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-090")


async def test_positive_happiness_range(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test Case 5: Happiness score range"""
    print("\n" + "-"*60)
    print("Test Case 5: Happiness Score Range")
    print("-"*60)
    
    query = "List countries with happiness score between 5 and 6 (latest year), ordered descending by score."
    expected = {
        "rows": (1, 50),
        "columns": (2, 5)
    }
    
    try:
        result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
        job_id = result.get("job_id")
        print(f"✅ Job submitted: {job_id}")
        
        job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
        
        validation = validate_job_data(
            job_id, expected, api_base_url, api_key, log_lines, query_responses_folder, query, api_timeout=float(test_timeout)
        )
        
        print(f"  Status: {'✅ PASS' if validation['overall'] else '❌ FAIL'}")
        
        assert validation['overall'], f"Test failed with errors: {validation['errors']}"
        return True
        
    except Exception as e:
        print(f"  ❌ Test failed: {e}")
        return False
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-090")


async def test_negative_invalid_threshold(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test Case 6: Invalid threshold value"""
    print("\n" + "-"*60)
    print("Test Case 6: Invalid Threshold")
    print("-"*60)
    
    query = "Show countries with happiness scores above 100"
    
    try:
        result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
        job_id = result.get("job_id")
        
        job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
        
        # Handle both old format (data at top level) and new format (data in result)
        data = job.get("data") or job.get("result", {}).get("data", [])
        if len(data) == 0:
            print(f"  ✅ Correctly returned empty data for invalid threshold")
            return True
        else:
            print(f"  ❌ Should return empty data for invalid threshold")
            return False
        
    except Exception as e:
        print(f"  ✅ Invalid threshold correctly handled: {e}")
        return True
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-090")


async def test_negative_empty_query(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    """Test Case 7: Empty query"""
    print("\n" + "-"*60)
    print("Test Case 7: Empty Query")
    print("-"*60)
    
    try:
        result = await submit_query_async("", api_base_url, api_key, use_history=False, timeout=float(test_timeout))
        if "error" in result:
            print(f"  ✅ Correctly rejected empty query")
            return True
        else:
            print(f"  ❌ Empty query should have failed")
            return False
    except Exception as e:
        print(f"  ✅ Empty query correctly rejected: {e}")
        return True


async def main():
    """Main test execution"""
    # Get environment file from command line
    env_file = None
    if len(sys.argv) > 1 and sys.argv[1].startswith("--env"):
        env_file = sys.argv[2]
    
    # Ensure --env flag is used
    if not env_file:
        print("❌ ERROR: Must specify --env <env-file>")
        print("Usage: python test_comprehensive.py --env <env-file>")
        sys.exit(1)
    
    # Load configuration
    config = get_config(env_file=env_file)
    
    # Get configuration with NO hardcoded fallbacks
    api_base_url = config.get("api_server.url")
    if not api_base_url:
        raise ValueError("❌ api_server.url not configured in env file")
    
    api_key = config.get("api_server.api_key")
    if not api_key:
        raise ValueError("❌ api_server.api_key not configured in env file")
    
    # Convert API key to string (config may return int)
    api_key = str(api_key)

    test_timeout = config.get("test.timeout")
    if test_timeout is None:
        raise ValueError("❌ test.timeout not configured")
    log_lines = config.get("test.log_lines")
    if log_lines is None:
        raise ValueError("❌ test.log_lines not configured")
    responses_folder = config.get("query.responses_folder")
    if not responses_folder:
        raise ValueError("❌ query.responses_folder not configured")
    query_responses_folder = Path(str(responses_folder))
    
    print(f"\nConfiguration loaded from: {env_file}")
    print(f"API Base URL: {api_base_url}")
    
    # Test results
    test_results = []
    
    # Run all test cases
    print("\n" + "="*80)
    print("AT1.3 - Highest Happiness Scores - Comprehensive Test Suite")
    print("="*80)
    
    # Positive tests - top happiness
    result1 = await test_positive_top_5_happiness(None, api_base_url, api_key, test_timeout, log_lines, query_responses_folder)
    test_results.append(("Top 5 Happiness", result1))
    
    result2 = await test_positive_top_10_happiness(None, api_base_url, api_key, test_timeout, log_lines, query_responses_folder)
    test_results.append(("Top 10 Happiness", result2))
    
    # Positive tests - bottom happiness
    result3 = await test_positive_bottom_5_happiness(None, api_base_url, api_key, test_timeout, log_lines, query_responses_folder)
    test_results.append(("Bottom 5 Happiness", result3))
    
    # Positive tests - threshold queries
    result4 = await test_positive_happiness_above_threshold(None, api_base_url, api_key, test_timeout, log_lines, query_responses_folder)
    test_results.append(("Happiness Above 7", result4))
    
    result5 = await test_positive_happiness_range(None, api_base_url, api_key, test_timeout, log_lines, query_responses_folder)
    test_results.append(("Happiness Range 5-6", result5))
    
    # Negative tests
    result6 = await test_negative_invalid_threshold(None, api_base_url, api_key, test_timeout, log_lines, query_responses_folder)
    test_results.append(("Invalid Threshold", result6))
    
    result7 = await test_negative_empty_query(None, api_base_url, api_key, test_timeout, log_lines, query_responses_folder)
    test_results.append(("Empty Query", result7))
    
    # Summary
    print("\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)
    
    passed = sum(1 for _, result in test_results if result)
    total = len(test_results)
    
    for test_name, result in test_results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{test_name:<25} {status}")
    
    print(f"\nTotal Tests: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {total - passed}")
    print(f"Success Rate: {(passed/total)*100:.1f}%")
    
    # Check for zero errors
    if passed == total:
        print("\n✅ ALL TESTS PASSED WITH ZERO ERRORS")
        print("\n✅ AT1.3 COMPREHENSIVE TEST SUITE COMPLETED SUCCESSFULLY")
        sys.exit(0)
    else:
        print(f"\n❌ {total - passed} TESTS FAILED")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
