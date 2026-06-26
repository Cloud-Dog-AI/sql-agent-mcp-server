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
Shared result-summary helper for Application Tests (AT*).

RULES.md alignment:
- No hardcoded URLs, ports, API keys, or env files.
- API-only: uses /jobs/{id} and /jobs/{id}/result?format=json.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional
import json
import requests


@dataclass
class JobResultSummary:
    job_id: str
    question: str
    status: str
    sql_query: str
    row_count: int
    field_count: int
    field_names: List[str]
    sample_rows: List[Any]


def _default_timeout_seconds() -> float:
    """
    Derive a default timeout from loaded configuration.

    RULES.md: avoid hardcoded timeouts; use config loaded via --env.
    """
    try:
        from src.config import get_config

        cfg = get_config()
        timeout = cfg.get("llm.query_timeout")
        if timeout is None:
            timeout = cfg.get("context.enhancement.llm_timeout")
        if timeout is None:
            raise ValueError("llm.query_timeout is not configured")
        return float(timeout)
    except Exception as e:
        raise ValueError(f"Unable to determine default timeout from config: {e}")


def _fetch_job(
    api_base_url: str,
    api_key: str,
    job_id: str,
    *,
    timeout_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    effective_timeout = float(timeout_seconds) if timeout_seconds is not None else _default_timeout_seconds()
    response = requests.get(
        f"{api_base_url}/jobs/{job_id}",
        headers={"X-API-Key": api_key},
        timeout=effective_timeout,
    )
    response.raise_for_status()
    return response.json() or {}


def _fetch_formatted_rows(
    api_base_url: str,
    api_key: str,
    job_id: str,
    *,
    timeout_seconds: Optional[float] = None,
) -> Optional[List[Any]]:
    """
    Returns list of dict rows when formatting succeeds; otherwise None.

    Note: /jobs/{id}/result?format=json returns {"result": "<json string>"}.
    """
    effective_timeout = float(timeout_seconds) if timeout_seconds is not None else _default_timeout_seconds()
    response = requests.get(
        f"{api_base_url}/jobs/{job_id}/result?format=json",
        headers={"X-API-Key": api_key},
        timeout=effective_timeout,
    )
    if response.status_code != 200:
        return None
    payload = response.json() or {}
    result_str = payload.get("result")
    if not isinstance(result_str, str):
        return None
    try:
        parsed = json.loads(result_str)
    except Exception:
        return None
    return parsed if isinstance(parsed, list) else None


def build_job_result_summary(
    api_base_url: str,
    api_key: str,
    job_id: str,
    sample_limit: int = 3,
    timeout_seconds: Optional[float] = None,
) -> JobResultSummary:
    job = _fetch_job(api_base_url, api_key, job_id, timeout_seconds=timeout_seconds)
    question = str(job.get("question") or "")
    status = str(job.get("status") or "")
    sql_query = str(job.get("sql_query") or "")

    rows = _fetch_formatted_rows(api_base_url, api_key, job_id, timeout_seconds=timeout_seconds)
    if rows is None:
        rows = job.get("data") if isinstance(job.get("data"), list) else []

    row_count = len(rows) if isinstance(rows, list) else 0
    field_names: List[str] = []
    field_count = 0
    sample_rows: List[Any] = []

    if isinstance(rows, list) and rows:
        first = rows[0]
        if isinstance(first, dict):
            field_names = [str(key) for key in first.keys()]
            field_count = len(field_names)
        elif isinstance(first, (list, tuple)):
            field_count = len(first)
        else:
            field_count = 1
        sample_rows = rows[: max(0, int(sample_limit))]

    return JobResultSummary(
        job_id=job_id,
        question=question,
        status=status,
        sql_query=sql_query,
        row_count=row_count,
        field_count=field_count,
        field_names=field_names,
        sample_rows=sample_rows,
    )


def print_job_result_summary(
    api_base_url: str,
    api_key: str,
    job_id: str,
    expected_rows: Optional[Any] = None,
    expected_fields: Optional[Any] = None,
    key_info_note: Optional[str] = None,
    timeout_seconds: Optional[float] = None,
) -> JobResultSummary:
    summary = build_job_result_summary(api_base_url, api_key, job_id, timeout_seconds=timeout_seconds)

    print("\n" + "-" * 80)
    print("Result Summary")
    print("-" * 80)
    print(f"Question: {summary.question}")
    print(f"Job ID: {summary.job_id}")
    print(f"Status: {summary.status}")
    if summary.sql_query:
        print(f"SQL: {summary.sql_query}")
    else:
        print("SQL: <missing>")

    expected_rows_suffix = f" (expected: {expected_rows})" if expected_rows is not None else ""
    expected_fields_suffix = f" (expected: {expected_fields})" if expected_fields is not None else ""
    print(f"Rows: {summary.row_count}{expected_rows_suffix}")
    print(f"Fields: {summary.field_count}{expected_fields_suffix}")
    if summary.field_names:
        print(f"Field names: {', '.join(summary.field_names)}")

    if key_info_note:
        print(f"Key info: {key_info_note}")

    if summary.sample_rows:
        print("Sample rows:")
        for index, row in enumerate(summary.sample_rows, start=1):
            print(f"  {index}. {row}")

    return summary
