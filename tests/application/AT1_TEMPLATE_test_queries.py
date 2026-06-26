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
Description: AT1.X Test Template - Comprehensive Quality Validation
Tests [test description] with full API-only validation including thinking, debug info, logs, and query responses.

Related Requirements: [FR/UC numbers]
Related Tasks: [T numbers]
Related Architecture: [CC numbers]
Related Tests: AT1.X

Recent Changes (max 10):
- [hash]: Initial implementation with comprehensive quality validation

**************************************************
"""

import sys
import os
from pathlib import Path
import requests
import json
import time
import re
from typing import Dict, Any, Optional, List

# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from src.config import get_config
from tests.application.AT_SHARED_RESULT_SUMMARY import print_job_result_summary


def load_runtime_config():
    """
    Load configuration for this template.

    RULES.md:
    - Do NOT hardcode URLs/keys.
    - Caller must run tests with `--env <file>` so `tests/conftest.py` initialises config.
    """
    cfg = get_config()
    api_base = cfg.get("api_server.url")
    api_key = cfg.get("api_server.api_key")
    if not api_base or not api_key:
        raise ValueError("CRITICAL: api_server.url and api_server.api_key must be configured (run with --env <file>)")
    return {
        "api_base": str(api_base).rstrip("/"),
        "api_key": str(api_key),
        "timeout": int(cfg.get("llm.query_timeout", 600) or 600),
        "log_lines": int(cfg.get("test.log_lines", 100) or 100),
        "query_responses_folder": Path(str(cfg.get("query.responses_folder", "./query_responses"))),
    }


def validate_job_data(job_id: str, expected: Dict[str, Any]) -> Dict[str, Any]:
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
            f"{API_BASE}/jobs/{job_id}",
            headers={"X-API-Key": API_KEY},
            timeout=30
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
        thinking = job.get("thinking", "")
        if thinking and len(thinking) > 100:
            # Check for multi-phase reasoning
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
            # Try to extract from answer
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
            validation_results['sql_query'] = True
            print(f"  ✅ SQL query: PASS (length: {len(sql)})")
        else:
            print(f"  ❌ SQL query: Missing or too short")
        
        # Validate answer
        answer = job.get("answer", "")
        if answer and len(answer) > 50:
            validation_results['answer'] = True
            print(f"  ✅ Answer: PASS (length: {len(answer)})")
        else:
            print(f"  ❌ Answer: Missing or too short")
        
        # Validate data results
        data = job.get("data", [])
        if isinstance(data, list):
            expected_rows = expected.get('rows', None)
            expected_columns = expected.get('columns', None)
            
            row_count_match = True
            if expected_rows is not None:
                if isinstance(expected_rows, tuple):
                    row_count_match = expected_rows[0] <= len(data) <= expected_rows[1]
                else:
                    row_count_match = len(data) == expected_rows
            
            column_count_match = True
            if expected_columns is not None and data:
                col_count = len(data[0]) if isinstance(data[0], (list, dict)) else len(data[0].keys()) if isinstance(data[0], dict) else 0
                column_count_match = col_count == expected_columns
            
            if row_count_match and column_count_match:
                validation_results['data_results'] = True
                print(f"  ✅ Data results: PASS (rows: {len(data)}, expected: {expected_rows})")
            else:
                print(f"  ❌ Data results: FAIL (rows: {len(data)}, expected: {expected_rows})")
        else:
            print(f"  ⚠️  Data results: Not a list")
        
        # Validate log files
        try:
            log_resp = requests.get(
                f"{API_BASE}/logs?lines={LOG_LINES}",
                headers={"X-API-Key": API_KEY},
                timeout=10
            )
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
            query_responses_path = project_root / QUERY_RESPONSES_FOLDER
            if query_responses_path.exists():
                # Find response file for this job
                response_files = list(query_responses_path.glob(f"*{job_id}*.json"))
                if response_files:
                    with open(response_files[0], 'r') as f:
                        response_data = json.load(f)
                    
                    # Validate file content matches job data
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
            validation_results['job_submission'] and
            validation_results['job_status'] and
            validation_results['sql_query'] and
            validation_results['answer'] and
            validation_results['data_results']
        )
        
        validation_results['overall'] = all_critical

        # End-of-test summary (question + rows/fields + key info)
        try:
            cfg = load_runtime_config()
            print_job_result_summary(
                api_base_url=str(cfg["api_base"]),
                api_key=str(cfg["api_key"]),
                job_id=job_id,
                expected_rows=expected.get("rows"),
                expected_fields=expected.get("columns"),
                key_info_note="Template summary format (question, rows, fields, sample rows)",
            )
        except Exception:
            pass
        
    except Exception as e:
        print(f"  ❌ Validation error: {e}")
        import traceback
        traceback.print_exc()
    
    return validation_results


def template_example_not_a_test():
    """
    TEMPLATE ONLY (not collected by pytest).

    Copy this file and create a real `test_*.py` with:
    - NO hardcoded values
    - `--env` required (enforced by tests/conftest.py)
    - API-only integration (no direct DB/LLM calls in tests)
    """
    cfg = load_runtime_config()
    _ = cfg  # placeholder to show usage
    raise NotImplementedError("This is a template. Copy and implement a real test file.")


if __name__ == "__main__":
    # For direct execution of the template, run via pytest and pass through CLI args.
    import pytest
    raise SystemExit(pytest.main([__file__, "-v", "-s"] + sys.argv[1:]))
