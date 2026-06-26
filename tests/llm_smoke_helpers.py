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
Shared helpers for LLM smoke tests (RULES-aligned).

Key principles:
- No hardcoded URLs/ports/keys/models/timeouts.
- All config values must come from --env via test_config.
- Prompts/questions must not contain real table/column names from context.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, Iterable, List, Set, Tuple

import pytest
import requests


def _require_config(test_config, key: str) -> Any:
    value = test_config.get(key)
    if value is None:
        pytest.fail(f"CRITICAL ERROR: {key} is not configured")
    if isinstance(value, str) and not value.strip():
        pytest.fail(f"CRITICAL ERROR: {key} is empty")
    return value


def _parse_bool(value: Any, key: str) -> bool:
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("true", "1", "yes"):
            return True
        if v in ("false", "0", "no"):
            return False
    pytest.fail(f"CRITICAL ERROR: {key} must be a boolean-like value")


def _parse_float(value: Any, key: str) -> float:
    try:
        return float(value)
    except Exception:
        pytest.fail(f"CRITICAL ERROR: {key} must be a number")


def _parse_int(value: Any, key: str) -> int:
    try:
        return int(value)
    except Exception:
        pytest.fail(f"CRITICAL ERROR: {key} must be an integer")


def _parse_list(value: Any, key: str) -> List[str]:
    if isinstance(value, list):
        return [str(v) for v in value if str(v).strip()]
    if isinstance(value, tuple):
        return [str(v) for v in value if str(v).strip()]
    if isinstance(value, str):
        raw = value.strip()
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = None
        if isinstance(parsed, list):
            out = [str(v) for v in parsed if str(v).strip()]
            if not out:
                pytest.fail(f"CRITICAL ERROR: {key} must contain at least one item")
            return out
    pytest.fail(f"CRITICAL ERROR: {key} must be a JSON list string or list")


def require_config_value(test_config, key: str) -> Any:
    return _require_config(test_config, key)


def parse_bool_value(value: Any, key: str) -> bool:
    return _parse_bool(value, key)


def parse_float_value(value: Any, key: str) -> float:
    return _parse_float(value, key)


def parse_int_value(value: Any, key: str) -> int:
    return _parse_int(value, key)


def parse_list_value(value: Any, key: str) -> List[str]:
    return _parse_list(value, key)


def _get_context_terms(api_base_url: str, api_key: str, *, timeout: float) -> Set[str]:
    headers = {"X-API-Key": str(api_key)}
    resp = requests.get(f"{str(api_base_url).rstrip('/')}/context/full", headers=headers, timeout=timeout)
    assert resp.status_code == 200, resp.text[:200]
    payload = resp.json() or {}
    tables = payload.get("tables", [])
    if isinstance(tables, dict):
        tables = list(tables.values())

    terms: Set[str] = set()
    if isinstance(tables, list):
        for t in tables:
            if not isinstance(t, dict):
                continue
            name = str(t.get("name") or "").strip()
            if name:
                terms.add(name)
            schema = t.get("schema") or {}
            cols = schema.get("columns") if isinstance(schema, dict) else None
            if isinstance(cols, dict):
                for col_name in cols.keys():
                    if col_name:
                        terms.add(str(col_name))
    return terms


def _assert_prompt_has_no_context_terms(
    prompt: str,
    context_terms: Iterable[str],
    *,
    min_term_length: int,
) -> None:
    haystack = str(prompt or "")
    if not haystack:
        pytest.fail("CRITICAL ERROR: prompt/question is empty")

    for term in context_terms:
        t = str(term or "").strip()
        if not t or len(t) < min_term_length:
            continue
        pattern = r"\b" + re.escape(t) + r"\b"
        if re.search(pattern, haystack, flags=re.IGNORECASE):
            pytest.fail(f"CRITICAL ERROR: prompt contains real table/column term: {t}")


def get_context_terms(api_base_url: str, api_key: str, *, timeout: float) -> Set[str]:
    return _get_context_terms(api_base_url, api_key, timeout=timeout)


def assert_prompt_is_generic(prompt: str, *, context_terms: Iterable[str], min_term_length: int) -> None:
    _assert_prompt_has_no_context_terms(prompt, context_terms, min_term_length=min_term_length)


def _submit_query(
    api_base_url: str,
    api_key: str,
    question: str,
    *,
    timeout: float,
) -> str:
    headers = {"X-API-Key": str(api_key), "Content-Type": "application/json"}
    resp = requests.post(
        f"{str(api_base_url).rstrip('/')}/query",
        headers=headers,
        json={"question": question, "use_history": False},
        timeout=timeout,
    )
    assert resp.status_code in (200, 201), resp.text[:200]
    body = resp.json() or {}
    job_id = body.get("job_id")
    assert isinstance(job_id, str) and job_id.startswith("JOB-"), body
    return job_id


def _wait_ready(
    api_base_url: str,
    api_key: str,
    *,
    timeout_s: float,
    poll_interval_s: float,
    request_timeout_s: float,
) -> None:
    headers = {"X-API-Key": str(api_key)}
    deadline = time.time() + float(timeout_s)
    last = None
    while time.time() < deadline:
        try:
            resp = requests.get(
                f"{str(api_base_url).rstrip('/')}/health",
                headers=headers,
                timeout=request_timeout_s,
            )
            last = (resp.status_code, (resp.text or "")[:200])
            if resp.status_code != 200:
                time.sleep(float(poll_interval_s))
                continue
            body = resp.json() or {}
            if body.get("ready") is True:
                return
        except Exception as exc:
            last = ("EXC", str(exc)[:200])
        time.sleep(float(poll_interval_s))
    pytest.fail(f"CRITICAL ERROR: API not ready within timeout (last={last})")


def _wait_job_completed(
    api_base_url: str,
    api_key: str,
    job_id: str,
    *,
    timeout_s: float,
    poll_interval_s: float,
    request_timeout_s: float,
) -> Dict[str, Any]:
    headers = {"X-API-Key": str(api_key)}
    deadline = time.time() + float(timeout_s)
    last_status = None
    while time.time() < deadline:
        resp = requests.get(
            f"{str(api_base_url).rstrip('/')}/jobs/{job_id}",
            headers=headers,
            timeout=request_timeout_s,
        )
        assert resp.status_code == 200, resp.text[:200]
        job = resp.json() or {}
        status = str(job.get("status") or "").lower()
        last_status = status
        if status in ("completed", "failed", "stopped", "cancelled"):
            return job
        time.sleep(float(poll_interval_s))
    pytest.fail(f"CRITICAL ERROR: job did not complete within timeout (last_status={last_status})")


def _validate_job_payload(
    job: Dict[str, Any],
    *,
    min_thinking_length: int,
    min_answer_length: int,
    min_rows: int,
    max_rows: int | None,
    warn_if_rows_lt: int | None,
    require_sql: bool,
    require_tool_evidence: bool,
    tool_evidence_phrases: List[str],
) -> None:
    status = str(job.get("status") or "").lower()
    assert status == "completed", job

    thinking = str(job.get("thinking") or "")
    assert len(thinking) >= int(min_thinking_length)

    if require_tool_evidence:
        evidence = any(p in thinking for p in tool_evidence_phrases)
        assert evidence is True

    answer = str(job.get("answer") or "")
    assert len(answer) >= int(min_answer_length)

    sql = str(job.get("sql_query") or job.get("sql") or "")
    if require_sql:
        assert len(sql.strip()) > 0

    data = job.get("data")
    if isinstance(data, list):
        count = len(data)
        assert count >= int(min_rows)
        if max_rows is not None:
            assert count <= int(max_rows)
        if warn_if_rows_lt is not None and count < int(warn_if_rows_lt):
            print(f"  ⚠️  Rows returned: {count} (below expected {warn_if_rows_lt})")
    else:
        pytest.fail("CRITICAL ERROR: job data is not a list")


def run_smoke_questions(
    api_base_url: str,
    api_key: str,
    test_config,
    *,
    config_prefix: str,
) -> None:
    questions = _parse_list(_require_config(test_config, f"{config_prefix}.questions"), f"{config_prefix}.questions")
    _run_smoke_questions_with_values(
        api_base_url,
        api_key,
        test_config,
        config_prefix=config_prefix,
        questions=questions,
    )


def run_smoke_questions_with_values(
    api_base_url: str,
    api_key: str,
    test_config,
    *,
    config_prefix: str,
    questions: List[str],
) -> None:
    _run_smoke_questions_with_values(
        api_base_url,
        api_key,
        test_config,
        config_prefix=config_prefix,
        questions=questions,
    )


def _run_smoke_questions_with_values(
    api_base_url: str,
    api_key: str,
    test_config,
    *,
    config_prefix: str,
    questions: List[str],
) -> None:
    min_thinking_length = _parse_int(_require_config(test_config, f"{config_prefix}.min_thinking_length"), f"{config_prefix}.min_thinking_length")
    min_answer_length = _parse_int(_require_config(test_config, f"{config_prefix}.min_answer_length"), f"{config_prefix}.min_answer_length")
    min_rows = _parse_int(_require_config(test_config, f"{config_prefix}.min_rows"), f"{config_prefix}.min_rows")
    require_sql = _parse_bool(_require_config(test_config, f"{config_prefix}.require_sql"), f"{config_prefix}.require_sql")
    require_tool = _parse_bool(_require_config(test_config, f"{config_prefix}.require_tool_evidence"), f"{config_prefix}.require_tool_evidence")
    tool_phrases = _parse_list(_require_config(test_config, f"{config_prefix}.tool_evidence_phrases"), f"{config_prefix}.tool_evidence_phrases")
    prompt_term_min_length = _parse_int(_require_config(test_config, f"{config_prefix}.prompt_term_min_length"), f"{config_prefix}.prompt_term_min_length")
    request_timeout = _parse_float(_require_config(test_config, f"{config_prefix}.request_timeout"), f"{config_prefix}.request_timeout")
    job_timeout = _parse_float(_require_config(test_config, f"{config_prefix}.job_timeout"), f"{config_prefix}.job_timeout")
    poll_interval = _parse_float(_require_config(test_config, f"{config_prefix}.poll_interval"), f"{config_prefix}.poll_interval")
    context_timeout = _parse_float(_require_config(test_config, f"{config_prefix}.context_timeout"), f"{config_prefix}.context_timeout")
    ready_timeout = _parse_float(_require_config(test_config, f"{config_prefix}.ready_timeout"), f"{config_prefix}.ready_timeout")
    ready_poll_interval = _parse_float(
        _require_config(test_config, f"{config_prefix}.ready_poll_interval"),
        f"{config_prefix}.ready_poll_interval",
    )
    ready_request_timeout = _parse_float(
        _require_config(test_config, f"{config_prefix}.ready_request_timeout"),
        f"{config_prefix}.ready_request_timeout",
    )

    max_rows = None
    warn_if_rows_lt = None
    raw_max = test_config.get(f"{config_prefix}.max_rows")
    raw_warn = test_config.get(f"{config_prefix}.warn_if_rows_lt")
    if raw_max is not None:
        max_rows = _parse_int(raw_max, f"{config_prefix}.max_rows")
    if raw_warn is not None:
        warn_if_rows_lt = _parse_int(raw_warn, f"{config_prefix}.warn_if_rows_lt")

    query_attempts = 1
    raw_query_attempts = test_config.get(f"{config_prefix}.query_attempts")
    if raw_query_attempts is not None:
        query_attempts = max(1, _parse_int(raw_query_attempts, f"{config_prefix}.query_attempts"))

    _wait_ready(
        api_base_url,
        api_key,
        timeout_s=ready_timeout,
        poll_interval_s=ready_poll_interval,
        request_timeout_s=ready_request_timeout,
    )

    context_terms = _get_context_terms(api_base_url, api_key, timeout=context_timeout)

    for q in questions:
        _assert_prompt_has_no_context_terms(q, context_terms, min_term_length=prompt_term_min_length)

        last_error: Exception | None = None
        for attempt in range(1, int(query_attempts) + 1):
            try:
                job_id = _submit_query(api_base_url, api_key, q, timeout=request_timeout)
                job = _wait_job_completed(
                    api_base_url,
                    api_key,
                    job_id,
                    timeout_s=job_timeout,
                    poll_interval_s=poll_interval,
                    request_timeout_s=request_timeout,
                )
                _validate_job_payload(
                    job,
                    min_thinking_length=min_thinking_length,
                    min_answer_length=min_answer_length,
                    min_rows=min_rows,
                    max_rows=max_rows,
                    warn_if_rows_lt=warn_if_rows_lt,
                    require_sql=require_sql,
                    require_tool_evidence=require_tool,
                    tool_evidence_phrases=tool_phrases,
                )
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                if attempt < int(query_attempts):
                    print(f"  ⚠️  LLM smoke attempt {attempt}/{query_attempts} failed; retrying")
                    time.sleep(float(poll_interval))

        if last_error is not None:
            raise last_error


def assert_context_table_count_matches(
    api_base_url: str,
    api_key: str,
    test_config,
    *,
    config_key: str,
    context_timeout_key: str,
) -> None:
    expected_counts = _parse_list(_require_config(test_config, config_key), config_key)
    timeout = _parse_float(_require_config(test_config, context_timeout_key), context_timeout_key)
    headers = {"X-API-Key": str(api_key)}

    # If runtime config constrains table discovery (for managed subset profiles),
    # allow that value as an expected count alongside the profile baseline.
    try:
        cfg_resp = requests.get(f"{str(api_base_url).rstrip('/')}/config", headers=headers, timeout=timeout)
        if cfg_resp.status_code == 200:
            cfg_body = cfg_resp.json() or {}

            include_limit = cfg_body.get("db.include_tables_limit")
            if include_limit is None and isinstance(cfg_body.get("db"), dict):
                include_limit = cfg_body.get("db", {}).get("include_tables_limit")
            include_limit_int = int(include_limit or 0)

            include_count = 0
            include_tables = cfg_body.get("db.include_tables")
            if include_tables is None and isinstance(cfg_body.get("db"), dict):
                include_tables = cfg_body.get("db", {}).get("include_tables")
            if isinstance(include_tables, list):
                include_count = len([v for v in include_tables if str(v).strip()])
            elif isinstance(include_tables, str):
                include_count = len([v.strip() for v in include_tables.split(",") if v.strip()])

            runtime_expected = []
            if include_limit_int > 0:
                runtime_expected.append(str(include_limit_int))
            if include_count > 0:
                runtime_expected.append(str(include_count))

            for value in runtime_expected:
                if value not in [str(v) for v in expected_counts]:
                    expected_counts = [*expected_counts, value]
    except Exception:
        pass

    resp = requests.get(f"{str(api_base_url).rstrip('/')}/context/full", headers=headers, timeout=timeout)
    assert resp.status_code == 200, resp.text[:200]
    payload = resp.json() or {}
    table_count = int(payload.get("table_count") or 0)
    if str(table_count) not in [str(v) for v in expected_counts]:
        pytest.fail(f"CRITICAL ERROR: table_count={table_count} not in expected set {expected_counts}")
