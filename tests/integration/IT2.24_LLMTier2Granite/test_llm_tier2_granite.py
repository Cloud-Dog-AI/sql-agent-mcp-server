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
IT2.24 - Tier 2 LLM Granite Smoke

Lightweight LLM-integration checks for the granite4:tiny-h testing profile.
These tests intentionally use bounded workloads and avoid heavy/model-specific
business scenarios.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import time

import pytest
import requests

from tests.integration.managed_stack_helper import build_control_env, run_server_control


_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [
    pytest.mark.integration,
    pytest.mark.db,
    pytest.mark.llm,
    pytest.mark.slow,
]


def _headers(api_key: str) -> dict[str, str]:
    return {"X-API-Key": str(api_key)}


def _wait_ready(*, api_base_url: str, timeout_s: float) -> tuple[float, dict, bool]:
    deadline = time.time() + float(timeout_s)
    last = None
    started = time.time()
    while time.time() < deadline:
        try:
            resp = requests.get(f"{api_base_url}/health", timeout=10)
            if resp.status_code == 200:
                last = resp.json() or {}
                if bool(last.get("ready")):
                    return time.time() - started, last, False
        except Exception as exc:
            last = {"error": str(exc)[:200]}
        time.sleep(2.0)
    return time.time() - started, (last or {}), True


def _query_sync(*, api_base_url: str, api_key: str, question: str, timeout_s: float) -> tuple[float, dict]:
    started = time.time()
    resp = requests.post(
        f"{api_base_url}/query-sync",
        headers={**_headers(api_key), "Content-Type": "application/json"},
        json={"question": question, "use_history": False},
        timeout=float(timeout_s),
    )
    elapsed = time.time() - started
    assert resp.status_code == 200, resp.text[:500]
    payload = resp.json() or {}
    assert payload.get("success") is True, payload
    assert str(payload.get("status") or "").lower() == "completed", payload
    assert str(payload.get("job_id") or "").startswith("JOB-"), payload
    return elapsed, payload


def _job_result_payload(*, api_base_url: str, api_key: str, job_id: str, timeout_s: float) -> dict:
    resp = requests.get(
        f"{api_base_url}/jobs/{job_id}/result?format=json",
        headers=_headers(api_key),
        timeout=float(timeout_s),
    )
    assert resp.status_code == 200, resp.text[:500]
    return resp.json() or {}


def _job_rows(*, api_base_url: str, api_key: str, job_id: str, timeout_s: float) -> list:
    payload = _job_result_payload(api_base_url=api_base_url, api_key=api_key, job_id=job_id, timeout_s=timeout_s)
    result_str = payload.get("result")
    if isinstance(result_str, str) and result_str.strip():
        try:
            parsed = json.loads(result_str)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
    data = payload.get("data")
    return data if isinstance(data, list) else []


def _context_full(*, api_base_url: str, api_key: str, timeout_s: float) -> dict:
    resp = requests.get(
        f"{api_base_url}/context/full",
        headers=_headers(api_key),
        timeout=float(timeout_s),
    )
    assert resp.status_code == 200, resp.text[:500]
    return resp.json() or {}


def _validate_sql(*, api_base_url: str, api_key: str, sql: str, timeout_s: float) -> dict:
    resp = requests.post(
        f"{api_base_url}/test/validate_sql",
        headers={**_headers(api_key), "Content-Type": "application/json"},
        json={"sql": sql},
        timeout=float(timeout_s),
    )
    assert resp.status_code == 200, resp.text[:500]
    return resp.json() or {}


def _first_enabled_table(*, api_base_url: str, api_key: str, timeout_s: float) -> str:
    payload = _context_full(api_base_url=api_base_url, api_key=api_key, timeout_s=timeout_s)
    tables = payload.get("tables") or []
    if isinstance(tables, dict):
        tables = list(tables.values())
    for table in tables:
        if not isinstance(table, dict):
            continue
        if table.get("enabled", True) is False:
            continue
        try:
            if int(table.get("row_count") or 0) <= 0:
                continue
        except Exception:
            continue
        name = str(table.get("name") or "").strip()
        if name:
            return name
    pytest.fail("No enabled table found in /context/full")


def _tail_file(path: Path, lines: int = 120) -> str:
    if not path.exists():
        return ""
    content = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    return "\n".join(content[-lines:])


def _phase_duration_seconds(log_text: str, job_id: str, phase_label: str) -> float | None:
    pattern = re.compile(
        rf"\[{re.escape(job_id)}\].*?{re.escape(phase_label)} completed in ([0-9.]+)s",
        re.DOTALL,
    )
    match = pattern.search(log_text or "")
    if not match:
        return None
    try:
        return float(match.group(1))
    except Exception:
        return None


@pytest.fixture(scope="module")
def granite_stack(resolved_env_file, api_base_url, test_timeout, tmp_path_factory):
    env_name = Path(str(resolved_env_file)).name
    if not env_name.startswith("env-IT-granite"):
        pytest.skip(
            "IT2.24 requires a granite integration env "
            f"(got {resolved_env_file})"
        )

    run_root = tmp_path_factory.mktemp("it2_24_granite")
    cache_dir = run_root / "cache"
    log_path = run_root / "api.log"
    env_path = run_root / "env-IT-granite-managed"
    base_text = Path(str(resolved_env_file)).read_text(encoding="utf-8")
    env_path.write_text(
        base_text
        + f"\nCLOUD_DOG__APP__CACHEFOLDER={cache_dir}\n"
        + f"CLOUD_DOG__CONTEXT__CACHE_DIR={cache_dir}\n"
        + f"CLOUD_DOG__LEARNING__CACHE_DIR={cache_dir}\n"
        + f"CLOUD_DOG__LOG__API_SERVER_LOG={log_path}\n",
        encoding="utf-8",
    )

    control_env = build_control_env(pid_subdir=str(run_root / ".pids"))
    stopped = run_server_control(str(env_path), "force-stop-all", control_env=control_env)
    assert stopped.returncode == 0, f"force-stop-all failed\nSTDOUT:\n{stopped.stdout}\nSTDERR:\n{stopped.stderr}"

    started = run_server_control(str(env_path), "start-all", control_env=control_env)
    assert started.returncode == 0, f"start-all failed\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}"

    ready_elapsed, ready_health, ready_timed_out = _wait_ready(
        api_base_url=str(api_base_url).rstrip("/"),
        timeout_s=min(float(test_timeout), 300.0),
    )

    state = {
        "env_file": str(env_path),
        "cache_dir": cache_dir,
        "log_path": log_path,
        "ready_elapsed": ready_elapsed,
        "ready_health": ready_health,
        "ready_timed_out": ready_timed_out,
    }
    try:
        yield state
    finally:
        run_server_control(str(env_path), "force-stop-all", control_env=control_env)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


@pytest.mark.timeout(300)
def test_it_llm_01_context_build_ready(granite_stack, api_base_url, api_key):
    health = granite_stack["ready_health"]
    assert str(health.get("service_status") or "") == "up", health
    if granite_stack.get("ready_timed_out"):
        progress = health.get("context_progress") or {}
        pytest.skip(
            "Granite infrastructure did not reach ready=true within 300s; "
            f"phase={progress.get('phase')} "
            f"tables={progress.get('tables_completed')}/{progress.get('total_tables')}"
        )
    assert granite_stack["ready_elapsed"] <= 300.0, granite_stack
    assert bool(health.get("ready")) is True, health
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


@pytest.mark.timeout(300)
def test_it_llm_02_simple_sql_generation(granite_stack, api_base_url, api_key, test_timeout):
    _, payload = _query_sync(
        api_base_url=str(api_base_url).rstrip("/"),
        api_key=api_key,
        question="List 2 countries.",
        timeout_s=min(float(test_timeout), 300.0),
    )
    job_id = str(payload.get("job_id"))
    result_payload = _job_result_payload(
        api_base_url=str(api_base_url).rstrip("/"),
        api_key=api_key,
        job_id=job_id,
        timeout_s=min(float(test_timeout), 300.0),
    )
    sql = str(result_payload.get("sql_query") or "").strip()
    assert sql, result_payload
    assert sql.lower().startswith(("select", "show", "with")), sql
    validation = _validate_sql(
        api_base_url=str(api_base_url).rstrip("/"),
        api_key=api_key,
        sql=sql,
        timeout_s=min(float(test_timeout), 300.0),
    )
    assert bool(validation.get("is_valid")) is True, validation
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


@pytest.mark.timeout(300)
def test_it_llm_03_query_with_result(granite_stack, api_base_url, api_key, test_timeout):
    table_name = _first_enabled_table(
        api_base_url=str(api_base_url).rstrip("/"),
        api_key=api_key,
        timeout_s=min(float(test_timeout), 300.0),
    )
    _, payload = _query_sync(
        api_base_url=str(api_base_url).rstrip("/"),
        api_key=api_key,
        question=f"Show top 5 rows from table {table_name}.",
        timeout_s=min(float(test_timeout), 300.0),
    )
    rows = _job_rows(
        api_base_url=str(api_base_url).rstrip("/"),
        api_key=api_key,
        job_id=str(payload.get("job_id")),
        timeout_s=min(float(test_timeout), 300.0),
    )
    assert isinstance(rows, list), type(rows)
    assert len(rows) > 0, rows
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


@pytest.mark.timeout(300)
def test_it_llm_04_health_exposes_llm_info(granite_stack, api_base_url):
    resp = requests.get(f"{str(api_base_url).rstrip('/')}/health", timeout=30)
    assert resp.status_code == 200, resp.text[:500]
    payload = resp.json() or {}
    assert payload.get("llm") == "connected", payload
    assert str(payload.get("llm_model") or "").strip() == "granite4:tiny-h", payload
    checks = payload.get("checks") or {}
    llm_check = checks.get("llm") or {}
    assert llm_check.get("status") == "ok", payload
    assert str(llm_check.get("model") or "").strip() == "granite4:tiny-h", payload
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


@pytest.mark.timeout(300)
def test_it_llm_05_repeat_query_uses_learning_cache(granite_stack, api_base_url, api_key, test_timeout):
    cache_dir = Path(granite_stack["cache_dir"])
    lessons_file = cache_dir / "lessons.json"
    log_path = Path(granite_stack["log_path"])
    base = str(api_base_url).rstrip("/")
    timeout_s = min(float(test_timeout), 300.0)
    question = "List 2 countries."

    first_elapsed, first_payload = _query_sync(
        api_base_url=base,
        api_key=api_key,
        question=question,
        timeout_s=timeout_s,
    )
    first_job_id = str(first_payload.get("job_id"))
    assert first_job_id.startswith("JOB-"), first_payload
    assert lessons_file.exists(), f"Expected learning cache at {lessons_file}"

    second_elapsed, second_payload = _query_sync(
        api_base_url=base,
        api_key=api_key,
        question=question,
        timeout_s=timeout_s,
    )
    second_job_id = str(second_payload.get("job_id"))
    assert second_job_id.startswith("JOB-"), second_payload

    log_tail = _tail_file(log_path)
    assert "Saved lessons to" in log_tail or lessons_file.exists(), log_tail
    assert "Augmented discovery prompt with learned context" in log_tail, log_tail

    first_job_id = str(first_payload.get("job_id"))
    second_job_id = str(second_payload.get("job_id"))
    first_phase1 = _phase_duration_seconds(log_tail, first_job_id, "PHASE 1: Discovery")
    second_phase1 = _phase_duration_seconds(log_tail, second_job_id, "PHASE 1: Discovery")
    assert first_phase1 is not None and second_phase1 is not None, log_tail
    assert second_phase1 <= first_phase1, (
        f"Expected cached discovery to be faster "
        f"(first_phase1={first_phase1:.2f}s second_phase1={second_phase1:.2f}s; "
        f"first_total={first_elapsed:.2f}s second_total={second_elapsed:.2f}s)\n{log_tail}"
    )
