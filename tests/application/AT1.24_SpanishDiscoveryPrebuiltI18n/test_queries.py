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
Description: AT1.24 - Multi-language discovery using prebuilt i18n (Spanish)

Purpose:
- Submit a Spanish query and ensure the system can discover the correct table via prebuilt i18n blocks.
- Validate job completes successfully and returns data.

Rules compliance:
- 100% real system (API server + DB + LLM)
- Zero hardcoded URLs/ports/API keys (all via --env)
- No hardcoded table names: expected table is inferred dynamically from /context/full i18n blocks.
**************************************************
"""

import sys
from pathlib import Path
import json
import re
import os
import socket
import subprocess
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.llm, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from tests.application.AT1_SHARED_ASYNC_HELPER import submit_query_async, wait_for_job_completion


def _tokens(text: str) -> set[str]:
    # Unicode-aware tokenisation, excluding underscores
    return {t.lower() for t in re.findall(r"[^\W_]+", text or "", flags=re.UNICODE) if t.strip()}


def _rank_i18n_tables_for_query(context: dict, language: str, query: str) -> List[tuple[str, float]]:
    """
    Rank tables by matching query tokens against table.i18n[lang].

    Uses an IDF-like weighting to avoid common Spanish tokens ("países", "niveles", etc.)
    dominating the score and producing unstable matches.
    """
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
        candidates.append((name, pool_tokens))

    if not candidates:
        return []

    # Document frequency across tables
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
    """
    Choose the expected table:
    - Prefer i18n-based ranking when available.
    - If the query is about corruption, prefer corruption-like tables/columns.
    - Fall back to schema/name heuristics when i18n blocks are sparse.
    """
    wants_corruption = any(tok.startswith("corrup") for tok in _tokens(query))
    ranked = _rank_i18n_tables_for_query(context, language=language, query=query)

    cols_map: Dict[str, List[str]] = {}
    enabled_names: List[str] = []
    for t in (context.get("tables") or []):
        if not isinstance(t, dict) or not t.get("enabled", True):
            continue
        name = str(t.get("name") or "").strip()
        if not name:
            continue
        enabled_names.append(name)
        cols = t.get("columns") or (t.get("schema") or {}).get("columns") or {}
        if isinstance(cols, dict):
            cols_map[name] = [str(c) for c in cols.keys()]

    def _corruption_priority(table_name: str) -> int | None:
        name_l = str(table_name).lower()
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

    if ranked:
        if not wants_corruption:
            return ranked[0][0]

        # Prefer direct corruption/CPI tables over broader governance tables.
        for priority in (0, 1):
            for name, _score in ranked:
                if _corruption_priority(name) == priority:
                    return name

        return ranked[0][0]

    # i18n may be missing/sparse for this language; use stable schema fallback.
    if wants_corruption:
        for priority in (0, 1):
            for name in enabled_names:
                if _corruption_priority(name) == priority:
                    return name

    return enabled_names[0] if enabled_names else None


def _wait_for_ready(api_base_url: str, api_key: str, *, timeout_seconds: int, poll_interval: float = 2.0) -> None:
    """Block until /health reports ready or timeout elapses."""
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


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _parse_env_file(path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in raw:
            continue
        k, _, v = raw.partition("=")
        out[k.strip()] = v.strip()
    return out


def _build_isolated_api_env(base_env_file: str, tmp_path: Path) -> Tuple[Path, str, str]:
    base_path = Path(base_env_file)
    kv = _parse_env_file(base_path)

    api_key = str(
        kv.get("CLOUD_DOG__API_SERVER__API_KEY")
        or kv.get("CLOUD_DOG__MCP_SERVER__API_KEY")
        or "12345678"
    )
    port = _find_free_port()
    api_url = f"http://localhost:{port}"
    isolated_cache_dir = (tmp_path / "at124-cache").resolve()
    isolated_cache_dir.mkdir(parents=True, exist_ok=True)

    out = dict(kv)
    out["CLOUD_DOG__APP__SERVER_NAME"] = "localhost"
    out["CLOUD_DOG__API_SERVER__ENABLED"] = "true"
    out["CLOUD_DOG__API_SERVER__HOST"] = "0.0.0.0"
    out["CLOUD_DOG__API_SERVER__PORT"] = str(port)
    out["CLOUD_DOG__API_SERVER__URL"] = api_url
    out["CLOUD_DOG__API_SERVER__API_KEY"] = api_key
    out["CLOUD_DOG__WEB_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__MCP_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__A2A_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__APP__CACHEFOLDER"] = str(isolated_cache_dir)
    out["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str(isolated_cache_dir)
    # The isolated API performs a fresh startup build; keep database metadata
    # generation enabled so current llm_only validation does not deadlock readiness.
    out["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "true"
    out["CLOUD_DOG__LOG__API_SERVER_LOG"] = str((tmp_path / "at124_api.log").resolve())

    env_path = tmp_path / "at124.env"
    env_path.write_text("\n".join(f"{k}={v}" for k, v in out.items()) + "\n", encoding="utf-8")
    return env_path, api_url, api_key


def _run_server_control(env_file: str, action: str, control_env: Dict[str, str]) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUD_DOG__")}
    env.update(control_env)

    def _run(cmd_action: str):
        return subprocess.run(
            ["./server_control.sh", "--env", env_file, cmd_action, "api"],
            cwd=project_root,
            capture_output=True,
            text=True,
            env=env,
        )

    result = _run(action)
    if result.returncode == 0:
        return

    merged = f"{result.stdout}\n{result.stderr}".lower()
    recoverable = ["force-stop", "occupied", "address already in use", "process died"]
    if any(tok in merged for tok in recoverable):
        force = _run("force-stop")
        if force.returncode != 0:
            raise AssertionError(f"server_control force-stop failed: {force.stdout}\n{force.stderr}")
        retry = _run("start" if action == "restart" else action)
        if retry.returncode == 0:
            return
        raise AssertionError(f"server_control retry failed: {retry.stdout}\n{retry.stderr}")

    raise AssertionError(f"server_control failed: {result.stdout}\n{result.stderr}")
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_spanish_query_uses_prebuilt_i18n_discovery(
    test_config,
    api_base_url,
    api_key,
    test_timeout,
    log_lines,
    query_responses_folder,
):
    # Spanish query (no schema identifiers)
    query = "¿Qué países tienen los niveles más altos de corrupción?"
    language = "es"
    print("\n" + "=" * 80)
    print("AT1.24 - Spanish Discovery (Prebuilt i18n)")
    print("=" * 80)
    print(f"\nQuery: {query}")
    print(f"Language: {language}")

    api_timeout = test_config.get("api_server.request_timeout")
    if not api_timeout:
        api_timeout = test_timeout
    api_timeout = int(api_timeout)

    _wait_for_ready(api_base_url, api_key, timeout_seconds=int(test_timeout), poll_interval=2.0)

    # Determine expected table dynamically from /context/full i18n blocks.
    ctx = requests.get(
        f"{api_base_url}/context/full",
        headers={"X-API-Key": api_key},
        timeout=api_timeout,
    ).json()

    expected_table = _choose_expected_table(ctx, language=language, query=query)

    if not expected_table:
        # Ensure Spanish i18n is built for enabled tables, then retry discovery.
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

        # Refetch context after successful i18n build.
        ctx = requests.get(
            f"{api_base_url}/context/full",
            headers={"X-API-Key": api_key},
            timeout=api_timeout,
        ).json()
        expected_table = _choose_expected_table(ctx, language=language, query=query)

    assert expected_table, "Could not infer expected table from context i18n blocks after Spanish build"
    print(f"Expected table (i18n-derived): {expected_table}")

    # Submit query
    submission = await submit_query_async(
        question=query,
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

    sql = job.get("sql_query") or job.get("sql") or ""
    assert isinstance(sql, str) and len(sql) > 10, "Missing SQL in job response"

    # Validate that the SQL references the expected table name (dynamic, derived from i18n + schema hints)
    assert expected_table.lower() in sql.lower(), f"Expected SQL to reference table '{expected_table}' (inferred from i18n), got: {sql[:400]}"

    # For this query phrasing ("niveles más altos de corrupción"), CPI semantics are ambiguous:
    # higher CPI = less corrupt, so "highest corruption" could mean ASC or DESC depending on
    # LLM interpretation. We validate that an ORDER BY clause exists (direction is acceptable either way).
    sql_l = sql.lower()
    if "corruption_perception" in sql_l:
        assert "order by" in sql_l, f"Expected ORDER BY clause for corruption query, got: {sql[:400]}"

    thinking = job.get("thinking") or job.get("result", {}).get("thinking") or ""
    assert isinstance(thinking, str) and len(thinking) > 100, "Missing/short thinking process"

    # Validate formatted results endpoint is present and returns rows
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
    assert isinstance(rows, list) and len(rows) > 0, "Expected at least 1 row in formatted results"

    data = job.get("data")
    assert isinstance(data, list), f"Expected job.data to be a list, got: {type(data)}"
    assert len(data) > 0, "Expected at least 1 row in job.data"
    print(f"✅ Data returned: {len(rows)} formatted row(s), {len(data)} job.data row(s)")

    # Log validation (required): job must appear, and no ERROR/CRITICAL for this job
    def _fetch_logs(n: int) -> list[str]:
        resp = requests.get(
            f"{api_base_url}/logs?lines={int(n)}",
            headers={"X-API-Key": api_key},
            timeout=api_timeout,
        )
        assert resp.status_code == 200, f"Logs endpoint returned {resp.status_code}"
        return (resp.json() or {}).get("logs", []) or []

    logs = _fetch_logs(log_lines)
    job_in_logs = any((job_id in str(log)) or (f"[{job_id}]" in str(log)) for log in logs)
    if not job_in_logs:
        logs = _fetch_logs(int(log_lines) * int(log_lines))
        job_in_logs = any((job_id in str(log)) or (f"[{job_id}]" in str(log)) for log in logs)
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
