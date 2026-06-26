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
Shared validation functions for AT1.* tests
"""

import requests
import json
import re
from pathlib import Path
from typing import Dict, Any


def validate_job_data_common(api_base: str, api_key: str, job_id: str, expected: Dict[str, Any], 
                              project_root: Path, query_responses_folder: Path, log_lines: int,
                              sql_validator=None) -> Dict[str, Any]:
    """
    Common comprehensive job data validation function
    
    Args:
        api_base: API base URL
        api_key: API key
        job_id: Job ID to validate
        expected: Expected outcome specification
        project_root: Project root path
        query_responses_folder: Query responses folder path
        log_lines: Number of log lines to fetch
        sql_validator: Optional function to validate SQL (takes sql string, returns bool, message)
        
    Returns:
        Dictionary with validation results
    """
    validation_results = {
        'job_submission': False, 'job_status': False, 'thinking_process': False,
        'sql_query': False, 'answer': False, 'data_results': False,
        'log_files': False, 'query_responses': False, 'overall': False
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
            if sql_validator:
                is_valid, message = sql_validator(sql)
                if is_valid:
                    validation_results['sql_query'] = True
                    print(f"  ✅ SQL query: PASS ({message})")
                else:
                    print(f"  ⚠️  SQL query: {message}")
            else:
                validation_results['sql_query'] = True
                print(f"  ✅ SQL query: PASS (present and valid)")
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
            row_count_match = True
            if expected_rows is not None:
                if isinstance(expected_rows, tuple):
                    row_count_match = expected_rows[0] <= len(data) <= (expected_rows[1] if expected_rows[1] else len(data))
                else:
                    row_count_match = len(data) == expected_rows
            
            expected_columns = expected.get('columns', None)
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
            log_resp = requests.get(f"{api_base}/logs?lines={log_lines}", headers={"X-API-Key": api_key}, timeout=10)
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

    except Exception as e:
        print(f"  ❌ Validation error: {e}")
        import traceback
        traceback.print_exc()

    return validation_results


def validate_tool_calling(thinking: str) -> Dict[str, Any]:
    """Validate that tool calls were made during query execution.

    Checks the thinking/response envelope for evidence of actual Phase 2
    tool execution (structured_context_search and/or field_details), not
    just phase keyword mentions.

    Args:
        thinking: The thinking field from a completed job response.

    Returns:
        Dict with tool_calling validation results.
    """
    result: Dict[str, Any] = {
        "has_phase2_section": False,
        "structured_context_search_called": False,
        "field_details_called": False,
        "field_details_tables": [],
        "tool_results_count": 0,
        "tool_calling_valid": False,
    }

    if not thinking:
        print("  Tool calling: FAIL (no thinking field)")
        return result

    # Check for the actual Phase 2 section header (not just keyword "phase 2")
    result["has_phase2_section"] = "PHASE 2 - TOOL EXECUTION" in thinking

    # Check for structured_context_search evidence
    result["structured_context_search_called"] = "structured_context_search" in thinking

    # Check for field_details evidence
    result["field_details_called"] = "field_details" in thinking

    # Try to extract and count tool results from the Phase 2 section
    phase2_start = thinking.find("PHASE 2 - TOOL EXECUTION")
    phase3_start = thinking.find("PHASE 3")
    if phase2_start >= 0 and phase3_start > phase2_start:
        phase2_text = thinking[phase2_start:phase3_start]
        # Count field_details calls (re.DOTALL needed — JSON is multi-line)
        fd_tables = re.findall(
            r'"function":\s*"field_details"[\s\S]*?"table_name":\s*"([^"]+)"',
            phase2_text,
        )
        result["field_details_tables"] = fd_tables

        # Try to parse the tool results JSON array
        arr_start = phase2_text.find("[")
        if arr_start >= 0:
            depth = 0
            for i, ch in enumerate(phase2_text[arr_start:]):
                if ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth == 0:
                        try:
                            tools = json.loads(phase2_text[arr_start:arr_start + i + 1])
                            result["tool_results_count"] = len(tools)
                        except json.JSONDecodeError:
                            pass
                        break

    # Tool calling is valid if structured_context_search OR search_keywords was
    # called, AND at least one field_details was injected
    result["tool_calling_valid"] = (
        result["has_phase2_section"]
        and (result["structured_context_search_called"] or "search_keywords" in thinking)
        and result["field_details_called"]
    )

    status = "PASS" if result["tool_calling_valid"] else "FAIL"
    print(
        f"  Tool calling: {status} "
        f"(phase2={result['has_phase2_section']}, "
        f"search={result['structured_context_search_called']}, "
        f"field_details={len(result['field_details_tables'])} tables, "
        f"total_tools={result['tool_results_count']})"
    )

    return result
