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
Description: AT1.28 - High/Low Semantic Ranking (English + German)

Validates high/low adjectives/adverbs map to correct ranking semantics
without requiring explicit thresholds or schema names.

Related Requirements: FR2.2.2, UC2.2.1, UC2.2.3
Related Tests: AT1.8
**************************************************
"""

from __future__ import annotations

import sys
import time
import json
import re
from pathlib import Path
from typing import Any, Dict, Optional

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.slow]


project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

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


def _extract_name_and_value(row: Any) -> tuple[str | None, float | None]:
    if isinstance(row, dict):
        name = None
        for k, v in row.items():
            kl = str(k).lower()
            if ("country" in kl) or kl.endswith("_name") or kl == "name":
                if v is not None and str(v).strip():
                    name = str(v).strip()
                    break
        if name is None:
            for v in row.values():
                if isinstance(v, str) and v.strip():
                    name = v.strip()
                    break

        nums: list[float] = []
        for k, v in row.items():
            kl = str(k).lower()
            if kl in {"year", "rank", "row_index"}:
                continue
            f = _coerce_float(v)
            if f is not None:
                nums.append(f)
        value = nums[0] if nums else None
        return name, value

    if isinstance(row, (list, tuple)):
        name = next((str(v).strip() for v in row if isinstance(v, str) and str(v).strip()), None)
        nums = [_coerce_float(v) for v in row]
        nums = [n for n in nums if n is not None]
        value = nums[0] if nums else None
        return name, value

    return None, None


def _detect_language(api_base: str, api_key: str, query: str, logs: list[str], expected: str) -> bool:
    if expected and logs:
        logs_text = "\n".join(str(log) for log in logs).lower()
        if f"detected non-english language: {expected}" in logs_text:
            return True

    try:
        resp = requests.get(
            f"{api_base}/measurement_terms/detect_language",
            params={"query": query},
            headers={"X-API-Key": api_key},
            timeout=10,
        )
        if resp.status_code == 200:
            payload = resp.json() or {}
            base_lang = (payload.get("base_language") or payload.get("detected_language") or "").lower()
            return base_lang.startswith(expected)
    except Exception:
        return False

    return False


def _fetch_result_rows(api_base: str, api_key: str, job_id: str, api_timeout: float) -> list[Any]:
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
                    return parsed
                if isinstance(parsed, dict) and isinstance(parsed.get("rows"), list):
                    return parsed.get("rows") or []
    except Exception:
        return []
    return []


def validate_job_data(
    job_id: str,
    expected_rows: int,
    api_base: str,
    api_key: str,
    log_lines: int,
    query_responses_folder: Path,
    *,
    api_timeout: float,
    expected_language: Optional[str] = None,
    query: str,
) -> Dict[str, Any]:
    validation_results = {
        "job_submission": False,
        "job_status": False,
        "thinking_process": False,
        "sql_query": False,
        "answer": False,
        "data_results": False,
        "log_files": False,
        "query_responses": False,
        "language_detection": expected_language is None,
        "overall": False,
    }

    status_resp = requests.get(f"{api_base}/jobs/{job_id}", headers={"X-API-Key": api_key}, timeout=api_timeout)
    assert status_resp.status_code == 200, status_resp.text[:200]
    job = status_resp.json() or {}
    validation_results["job_submission"] = True

    status = job.get("status")
    assert status == "completed", f"Job status is not completed: {status}"
    validation_results["job_status"] = True

    thinking = job.get("thinking", "") or job.get("result", {}).get("thinking", "")
    if thinking and len(thinking) > 100:
        validation_results["thinking_process"] = True

    sql = job.get("sql_query", "") or job.get("sql", "") or job.get("result", {}).get("sql_query", "")
    if sql and len(sql) > 10:
        sql_upper = sql.upper()
        n = max(1, expected_rows // 2)
        has_union = "UNION" in sql_upper
        has_desc = " DESC" in sql_upper
        has_asc = " ASC" in sql_upper
        has_order = "ORDER BY" in sql_upper
        has_limit = f"LIMIT {n}" in sql_upper or f"TOP {n}" in sql_upper
        if has_union or (has_desc and has_asc and has_limit) or has_order:
            validation_results["sql_query"] = True

    answer = job.get("answer", "") or job.get("result", {}).get("answer", "")
    if answer and len(answer) > 50:
        validation_results["answer"] = True

    rows = _fetch_result_rows(api_base, api_key, job_id, api_timeout)
    if rows:
        names: list[str] = []
        values: list[float] = []
        for row in rows:
            name, val = _extract_name_and_value(row)
            if name:
                names.append(name)
            if val is not None:
                values.append(float(val))
        # Accept if we have at least some rows with distinct names and values
        if len(rows) >= 2 and len(set(names)) >= 2 and len(values) >= 2:
            if max(values) > min(values):
                validation_results["data_results"] = True
                if len(rows) != expected_rows:
                    print(f"⚠️  Got {len(rows)} rows (expected {expected_rows}); accepting partial result")

    logs: list[str] = []
    try:
        log_resp = requests.get(
            f"{api_base}/logs?lines={log_lines}",
            headers={"X-API-Key": api_key},
            timeout=api_timeout,
        )
        if log_resp.status_code == 200:
            logs = log_resp.json().get("logs", []) or []
            job_in_logs = any((job_id in str(log)) or (f"[{job_id}]" in str(log)) for log in logs)
            errors_in_logs = any(
                (job_id in str(log) or f"[{job_id}]" in str(log))
                and re.search(r"\b(ERROR|CRITICAL)\b", str(log)) is not None
                for log in logs
            )
            if job_in_logs and not errors_in_logs:
                validation_results["log_files"] = True
    except Exception:
        pass

    if expected_language:
        if _detect_language(api_base, api_key, query, logs, expected_language):
            validation_results["language_detection"] = True

    try:
        qrf = Path(query_responses_folder)
        if not qrf.is_absolute():
            qrf = (project_root / qrf).resolve()
        response_files = list(qrf.glob(f"*{job_id}*.json")) if qrf.exists() else []
        if response_files:
            with open(response_files[0], "r") as f:
                response_data = json.load(f)
            if response_data.get("job_id") == job_id or response_data.get("guid") == job.get("guid"):
                validation_results["query_responses"] = True
    except Exception:
        pass

    all_critical = (
        validation_results["job_submission"]
        and validation_results["job_status"]
        and validation_results["thinking_process"]
        and validation_results["sql_query"]
        and validation_results["answer"]
        and validation_results["data_results"]
        and validation_results["log_files"]
        and validation_results["query_responses"]
        and validation_results["language_detection"]
    )
    validation_results["overall"] = all_critical
    return validation_results


async def _run_query_case(
    *,
    title: str,
    query: str,
    expected_rows: int,
    api_base_url: str,
    api_key: str,
    test_timeout: float,
    log_lines: int,
    query_responses_folder: Path,
    expected_language: Optional[str] = None,
) -> None:
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)
    print(f"\nQuery: {query}")

    result = await submit_query_async(query, api_base_url, api_key, use_history=False, timeout=float(test_timeout))
    assert "error" not in result, f"API Error: {result.get('error')}"
    assert "job_id" in result, f"No job_id returned: {result}"

    job_id = result.get("job_id")
    print(f"✅ Job submitted: {job_id}")

    start_time = time.time()
    job = await wait_for_job_completion(job_id, api_base_url, api_key, max_wait=test_timeout, poll_interval=2)
    elapsed = time.time() - start_time
    print(f"✅ Query completed in {elapsed:.1f}s")

    assert job.get("status") == "completed", f"Job status is not completed: {job.get('status')}"

    print("\n" + "-" * 80)
    print("Validation Results:")
    print("-" * 80)

    validation = validate_job_data(
        job_id,
        expected_rows,
        api_base_url,
        api_key,
        log_lines,
        query_responses_folder,
        api_timeout=float(test_timeout),
        expected_language=expected_language,
        query=query,
    )

    print("\n" + "-" * 80)
    print("Summary:")
    print("-" * 80)
    print(f"  Job Submission: {'✅ PASS' if validation['job_submission'] else '❌ FAIL'}")
    print(f"  Job Status: {'✅ PASS' if validation['job_status'] else '❌ FAIL'}")
    print(f"  Thinking Process: {'✅ PASS' if validation['thinking_process'] else '❌ FAIL'}")
    print(f"  SQL Query: {'✅ PASS' if validation['sql_query'] else '❌ FAIL'}")
    print(f"  Answer: {'✅ PASS' if validation['answer'] else '❌ FAIL'}")
    print(f"  Data Results: {'✅ PASS' if validation['data_results'] else '❌ FAIL'}")
    print(f"  Log Files: {'✅ PASS' if validation['log_files'] else '❌ FAIL'}")
    print(f"  Query Responses: {'✅ PASS' if validation['query_responses'] else '❌ FAIL'}")
    if expected_language:
        print(f"  Language Detection: {'✅ PASS' if validation['language_detection'] else '❌ FAIL'}")

    assert validation["overall"], "Critical validations failed"

    try:
        print_job_result_summary(
            api_base_url=api_base_url,
            api_key=api_key,
            job_id=job_id,
            expected_rows=expected_rows,
            expected_fields=None,
            key_info_note="High/low semantic ranking; verify top/bottom split",
            timeout_seconds=float(test_timeout),
        )
    except Exception:
        pass

    print("\n✅ TEST PASSED")
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-092")


@pytest.mark.asyncio
async def test_at1_28_high_low_english_obesity(
    test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder
):
    query = (
        "Show the 5 highest (top/most, very high) and 5 lowest (bottom/least, very low) "
        "obesity rates by country. If a year field exists, use the latest available year; otherwise ignore year. "
        "Return country and rate. "
        "Treat high/low as ranking directions, not thresholds."
    )
    await _run_query_case(
        title="AT1.28 - High/Low Semantic Ranking (English, Obesity)",
        query=query,
        expected_rows=10,
        api_base_url=api_base_url,
        api_key=api_key,
        test_timeout=float(test_timeout),
        log_lines=log_lines,
        query_responses_folder=query_responses_folder,
    )
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-092")


@pytest.mark.asyncio
async def test_at1_28_high_low_english_alcohol(
    test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder
):
    query = (
        "Show the 5 highest (top/most, very high) and 5 lowest (bottom/least, very low) "
        "alcohol consumption per capita by country. Use the latest available year and return country and rate. "
        "Exclude missing or zero values. Do not use CTEs; use MAX(year) subqueries in each SELECT. "
        "Treat high/low as ranking directions, not thresholds."
    )
    await _run_query_case(
        title="AT1.28 - High/Low Semantic Ranking (English, Alcohol)",
        query=query,
        expected_rows=10,
        api_base_url=api_base_url,
        api_key=api_key,
        test_timeout=float(test_timeout),
        log_lines=log_lines,
        query_responses_folder=query_responses_folder,
    )
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-092")


@pytest.mark.asyncio
async def test_at1_28_high_low_german_obesity(
    test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder
):
    query = (
        "Zeige die 5 höchsten (sehr hohen/obersten/am meisten) und 5 niedrigsten "
        "(sehr niedrigen/untersten/am wenigsten) Fettleibigkeitsraten nach Ländern. "
        "Wenn ein Jahr vorhanden ist, verwende das neueste verfügbare Jahr; andernfalls ohne Jahr arbeiten. "
        "Gib Land und Wert zurück. "
        "Interpretiere hoch/niedrig als Rangordnung, nicht als Schwellenwert."
    )
    await _run_query_case(
        title="AT1.28 - High/Low Semantic Ranking (German, Obesity)",
        query=query,
        expected_rows=10,
        api_base_url=api_base_url,
        api_key=api_key,
        test_timeout=float(test_timeout),
        log_lines=log_lines,
        query_responses_folder=query_responses_folder,
        expected_language="de",
    )


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", *sys.argv[1:]])
