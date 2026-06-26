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
Description: AT1.26 - Spanish discovery with robust fallback (structured → legacy)

Purpose:
- Submit a Spanish query with diacritics and ensure the system can still discover tables and produce SQL + data.
- Enforces strict pass/fail validation for:
  - job completion
  - thinking + SQL presence
  - formatted results
  - log presence + no ERROR/CRITICAL for the job
  - query response artefact existence + ID match

Rules compliance:
- 100% real system (API server + DB + LLM)
- Zero hardcoded URLs/ports/API keys/timeouts (all via --env fixtures)
- No hardcoded table names: expected table inferred dynamically from /context/full i18n blocks + schema hints.
**************************************************
"""

import sys
import json
import re
import time
from pathlib import Path
from typing import Dict, List, Optional

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from tests.application.AT1_SHARED_ASYNC_HELPER import submit_query_async, wait_for_job_completion


def _wait_for_ready(api_base_url: str, api_key: str, *, timeout_seconds: int, poll_interval: float = 2.0) -> None:
    import time

    deadline = time.time() + float(timeout_seconds)
    last = None
    while time.time() < deadline:
        try:
            resp = requests.get(
                f"{api_base_url}/health",
                headers={"X-API-Key": api_key},
                timeout=min(30, int(max(5, poll_interval * 5))),
            )
            if resp.status_code == 200:
                body = resp.json() or {}
                last = body
                if body.get("ready"):
                    return
        except Exception:
            pass
        time.sleep(poll_interval)
    raise AssertionError(f"API not ready within {timeout_seconds}s. Last health payload: {last}")


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[^\W_]+", text or "", flags=re.UNICODE) if t.strip()}


def _rank_i18n_tables_for_query(context: dict, language: str, query: str) -> List[tuple[str, float]]:
    q_tokens = _tokens(query)
    candidates: List[tuple[str, set[str]]] = []

    for t in (context.get("tables") or []):
        if not isinstance(t, dict) or not t.get("enabled", True):
            continue
        name = t.get("name")
        if not name:
            continue

        i18n = t.get("i18n") or {}
        block = i18n.get(language) if isinstance(i18n, dict) else None
        if not isinstance(block, dict):
            continue

        pool_parts: List[str] = []
        if isinstance(block.get("description"), str):
            pool_parts.append(block.get("description") or "")
        if isinstance(block.get("keywords"), list):
            pool_parts.extend([x for x in block.get("keywords", []) if isinstance(x, str)])
        if isinstance(block.get("trigger_words"), list):
            pool_parts.extend([x for x in block.get("trigger_words", []) if isinstance(x, str)])

        pool_tokens = _tokens(" ".join(pool_parts))
        candidates.append((str(name), pool_tokens))

    if not candidates:
        return []

    df: Dict[str, int] = {}
    for _name, toks in candidates:
        for tok in toks:
            df[tok] = df.get(tok, 0) + 1

    ranked: List[tuple[str, float]] = []
    for name, toks in candidates:
        inter = q_tokens.intersection(toks)
        score = 0.0
        for tok in inter:
            denom = df.get(tok, 1)
            score += 1.0 / float(max(1, denom))
        ranked.append((name, score))

    ranked.sort(key=lambda x: x[1], reverse=True)
    return ranked


def _choose_expected_table(context: dict, language: str, query: str) -> Optional[str]:
    ranked = _rank_i18n_tables_for_query(context, language=language, query=query)
    if not ranked:
        ranked = []

    wants_corruption = any(tok.startswith("corrup") for tok in _tokens(query))
    if not wants_corruption:
        return ranked[0][0]

    cols_map: Dict[str, List[str]] = {}
    for t in (context.get("tables") or []):
        if not isinstance(t, dict):
            continue
        name = t.get("name")
        if not name:
            continue
        cols = t.get("columns") or (t.get("schema") or {}).get("columns") or {}
        if isinstance(cols, dict):
            cols_map[str(name)] = [str(c) for c in cols.keys()]

    def _corruption_priority(table_name: str) -> int | None:
        name_l = table_name.lower()
        cols = [c.lower() for c in cols_map.get(table_name, [])]
        direct_cols = {
            "corruption_perception_index",
            "corruption_score",
            "cpi",
            "cpi_score",
        }
        if "corruption" in name_l or any(c in direct_cols for c in cols):
            return 0
        if any("corruption" in c for c in cols):
            return 1
        return None

    # Prefer direct corruption/CPI tables over broader democracy/governance tables.
    for priority in (0, 1):
        for name, _score in ranked:
            if _corruption_priority(name) == priority:
                return name

    # If i18n blocks are absent, fall back to schema-only inference.
    for priority in (0, 1):
        for name in cols_map.keys():
            if _corruption_priority(name) == priority:
                return name

    return ranked[0][0] if ranked else None
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_spanish_discovery_fallback_produces_sql_and_data(test_config, api_base_url, api_key, test_timeout, log_lines, query_responses_folder):
    print("\n" + "=" * 80)
    print("AT1.26 - Spanish Discovery Fallback (Structured → Legacy)")
    print("=" * 80)

    api_timeout = int(test_config.get("api_server.request_timeout") or test_timeout)

    # Spanish query with diacritics (no schema identifiers)
    question = "¿Cuáles son los 10 países más corruptos?"
    language = "es"
    print(f"\nQuery: {question}")
    print(f"Language: {language}")

    _wait_for_ready(api_base_url, api_key, timeout_seconds=int(test_timeout), poll_interval=2.0)

    # Infer expected table dynamically from /context/full (no hardcoded table names)
    ctx = requests.get(
        f"{api_base_url}/context/full",
        headers={"X-API-Key": api_key},
        timeout=api_timeout,
    ).json() or {}

    expected_table = _choose_expected_table(ctx, language=language, query="corrupción")

    if not expected_table:
        # i18n blocks may not be built yet — validate support, trigger build,
        # then poll /context/full until Spanish blocks are visible.
        status_resp = requests.get(
            f"{api_base_url}/context/i18n/status",
            headers={"X-API-Key": api_key},
            timeout=api_timeout,
        )
        assert status_resp.status_code == 200, f"i18n status failed: {status_resp.status_code}"
        status_payload = status_resp.json() or {}
        supported = set(status_payload.get("supported") or [])
        assert language in supported, (
            f"Language '{language}' is not in languages.supported; supported={sorted(supported)}"
        )

        build_resp = requests.post(
            f"{api_base_url}/context/i18n/build",
            headers={"X-API-Key": api_key, "Content-Type": "application/json"},
            json={"language": language},
            timeout=max(api_timeout, int(test_timeout) * 3),
        )
        assert build_resp.status_code == 200, f"i18n build failed: {build_resp.status_code}"
        build_payload = build_resp.json() or {}
        assert build_payload.get("success") is True, f"Spanish i18n build failed: {build_payload}"

        deadline = time.time() + min(60, max(10, int(test_timeout) // 6))
        while time.time() < deadline and not expected_table:
            ctx = requests.get(
                f"{api_base_url}/context/full",
                headers={"X-API-Key": api_key},
                timeout=api_timeout,
            ).json() or {}
            expected_table = _choose_expected_table(ctx, language=language, query="corrupción")
            if expected_table:
                break
            time.sleep(2)

    assert expected_table, "Could not infer expected table from context i18n blocks"
    print(f"Expected table (i18n-derived): {expected_table}")

    submission = await submit_query_async(
        question=question,
        api_base_url=api_base_url,
        api_key=api_key,
        use_history=False,
        timeout=api_timeout,
    )
    assert "job_id" in submission, f"Query submission failed: {submission}"

    job_id = submission["job_id"]
    print(f"✅ Job submitted: {job_id}")

    job = await wait_for_job_completion(
        job_id=job_id,
        api_base_url=api_base_url,
        api_key=api_key,
        max_wait=int(test_timeout),
        poll_interval=2,
    )
    assert job.get("status") == "completed", f"Job did not complete: status={job.get('status')}, error={job.get('error')}"

    thinking = job.get("thinking") or job.get("result", {}).get("thinking") or ""
    assert isinstance(thinking, str) and len(thinking) > 100, "Missing/short thinking process"

    sql = job.get("sql_query") or job.get("sql") or ""
    assert isinstance(sql, str) and len(sql) > 10, "Missing SQL in job response"
    assert expected_table.lower() in sql.lower(), f"Expected SQL to reference table '{expected_table}', got: {sql[:400]}"

    # "más corruptos" should imply CPI ordering ASC if table is CPI-like
    sql_l = sql.lower()
    if "corruption_perception" in sql_l:
        assert "order by" in sql_l and " asc" in sql_l, f"Expected ORDER BY ASC for most-corrupt query, got: {sql[:400]}"

    # Validate formatted results endpoint returns rows
    formatted = requests.get(
        f"{api_base_url}/jobs/{job_id}/result?format=json",
        headers={"X-API-Key": api_key},
        timeout=api_timeout,
    )
    assert formatted.status_code == 200, f"Failed to fetch formatted result: {formatted.status_code}"
    payload = formatted.json() or {}
    result_str = payload.get("result")
    assert isinstance(result_str, str) and result_str.strip(), "Missing formatted result payload"
    parsed = json.loads(result_str)
    if isinstance(parsed, dict) and isinstance(parsed.get("rows"), list):
        rows = parsed.get("rows") or []
    elif isinstance(parsed, list):
        rows = parsed
    else:
        rows = []
    assert isinstance(rows, list) and len(rows) > 0, "Expected at least 1 formatted result row"

    data = job.get("data")
    assert isinstance(data, list) and len(data) > 0, "Expected at least 1 row in job.data"
    print(f"✅ Data returned: {len(rows)} formatted row(s), {len(data)} job.data row(s)")

    # Strict log validation: job must appear, and no ERROR/CRITICAL for this job
    def _fetch_logs(n: int) -> list[str]:
        resp = requests.get(
            f"{api_base_url}/logs?lines={int(n)}&type=api",
            headers={"X-API-Key": api_key},
            timeout=api_timeout,
        )
        assert resp.status_code == 200, f"Logs endpoint returned {resp.status_code}"
        return (resp.json() or {}).get("logs", []) or []

    # Logs can lag job completion; poll until the job id appears.
    logs = []
    job_in_logs = False
    deadline = time.time() + max(20, int(test_timeout) // 3)
    while time.time() < deadline and not job_in_logs:
        primary_logs = _fetch_logs(log_lines)
        expanded_logs = _fetch_logs(int(log_lines) * int(log_lines))
        logs = expanded_logs if len(expanded_logs) >= len(primary_logs) else primary_logs
        job_in_logs = any((job_id in str(log)) or (f"[{job_id}]" in str(log)) for log in logs)
        if not job_in_logs:
            time.sleep(2)
    assert job_in_logs, "Job not found in recent logs"

    errors_in_logs = any(
        (job_id in str(log) or f"[{job_id}]" in str(log))
        and re.search(r"\b(ERROR|CRITICAL)\b", str(log)) is not None
        for log in logs
    )
    assert not errors_in_logs, "ERROR/CRITICAL entries present for this job"

    # Query response artefact validation (required)
    qrf = Path(query_responses_folder)
    if not qrf.is_absolute():
        qrf = (project_root / qrf).resolve()
    assert qrf.exists(), f"Query responses folder does not exist: {qrf}"
    response_files = list(qrf.glob(f"*{job_id}*.json"))
    assert response_files, f"Query response file not found for job {job_id}"
    with open(response_files[0], "r") as f:
        response_data = json.load(f)
    assert (
        response_data.get("job_id") == job_id or response_data.get("guid") == job.get("guid")
    ), "Query response file content mismatch"

    print("✅ Log + artefact validation: PASS")
    print("\n✅ TEST PASSED")


if __name__ == "__main__":
    # No hardcoded env file: caller must provide --env (tests fail hard without it).
    pytest.main([__file__, "-v", "-s", *sys.argv[1:]])
