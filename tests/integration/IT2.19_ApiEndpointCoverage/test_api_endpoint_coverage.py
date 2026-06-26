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
IT2.19 - API Endpoint Coverage (RULES-aligned)

Validates key operational, search, metadata, and diagnostic endpoints that must
be exercised via the API surface (no direct DB access).

All configuration is provided via --env (tests/conftest.py enforces this).
"""

from __future__ import annotations

from typing import Dict, Tuple
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time

import pytest
import requests
from src.utils.env_loader import resolve_env_files
from tests.conftest import resolve_env_file_path

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]


project_root = Path(__file__).resolve().parents[3]


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _parse_env_file(path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in raw:
            continue
        k, _, v = raw.partition("=")
        out[k.strip()] = v.strip()
    return out


def _resolve_env_relative_path(base_env: Path, raw_value: str) -> Path | None:
    value = str(raw_value or "").strip().strip('"').strip("'")
    if not value:
        return None

    candidate = Path(value)
    candidates = []
    if candidate.is_absolute():
        candidates.append(candidate)
    else:
        candidates.extend([
            base_env.parent / candidate,
            project_root / candidate,
            candidate,
        ])

    for path in candidates:
        if path.exists():
            return path.resolve()
    return None


def _load_effective_env(env_file: str) -> tuple[Path, Dict[str, str]]:
    base_path = Path(env_file).resolve()
    merged: Dict[str, str] = {}
    for candidate in resolve_env_files([str(base_path)]):
        candidate_path = Path(candidate).resolve()
        if candidate_path.exists():
            merged.update(_parse_env_file(candidate_path))
    return base_path, merged


def _cache_context_is_complete(cache_dir: Path) -> bool:
    context_json = cache_dir / "context.json"
    if not context_json.exists():
        return False
    try:
        data = json.loads(context_json.read_text(encoding="utf-8"))
    except Exception:
        return False

    if bool(data.get("build_in_progress")) or bool(data.get("skeleton_only")):
        return False

    table_count = int(data.get("table_count") or 0)
    tables = data.get("tables") or []
    if isinstance(tables, dict):
        tables = list(tables.values())
    return table_count > 0 and isinstance(tables, list) and len(tables) > 0


def _discover_seed_cache_dir(base_env_path: Path, env_kv: Dict[str, str]) -> Path | None:
    cache_candidates: list[str] = []

    def _add_cache_values(values: Dict[str, str]) -> None:
        for key in ("CLOUD_DOG__CONTEXT__CACHE_DIR", "CLOUD_DOG__APP__CACHEFOLDER"):
            raw = str(values.get(key) or "").strip()
            if raw and raw not in cache_candidates:
                cache_candidates.append(raw)

    _add_cache_values(env_kv)

    for env_key in (
        "CLOUD_DOG__TEST__SUBSET_ENV_FILE",
        "CLOUD_DOG__TEST__CANDIDATE_ENV_FILE",
        "CLOUD_DOG__TEST__BASELINE_ENV_FILE",
        "CLOUD_DOG__TEST__BASELINE_SUBSET_ENV_FILE",
    ):
        resolved_env = _resolve_env_relative_path(base_env_path, str(env_kv.get(env_key) or ""))
        if not resolved_env or not resolved_env.exists():
            continue
        try:
            _add_cache_values(_parse_env_file(resolved_env))
        except Exception:
            continue

    for fallback in ("working/cache_it216_qwen3_subset_local", "working/system-managed-cache", "cache"):
        if fallback not in cache_candidates:
            cache_candidates.append(fallback)

    for raw_cache in cache_candidates:
        resolved_cache = _resolve_env_relative_path(base_env_path, raw_cache)
        if not resolved_cache:
            continue
        if _cache_context_is_complete(resolved_cache):
            return resolved_cache
    return None


def _build_isolated_api_env(base_env_file: str, tmp_path: Path) -> tuple[Path, str, str]:
    base_path, kv = _load_effective_env(base_env_file)

    api_key = str(
        kv.get("CLOUD_DOG__API_SERVER__API_KEY")
        or kv.get("CLOUD_DOG__MCP_SERVER__API_KEY")
        or "12345678"
    )
    port = _find_free_port()
    api_url = f"http://localhost:{port}"
    cache_dir = (tmp_path / "it219_cache").resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)

    out = dict(kv)
    for key in (
        "LOCAL_DOCKER_SOURCE_ENV",
        "LOCAL_DOCKER_COMPOSE_FILE",
        "REQUESTS_CA_BUNDLE",
        "SSL_CERT_FILE",
        "CURL_CA_BUNDLE",
        "CLOUD_DOG__TLS__CA_BUNDLE",
    ):
        out.pop(key, None)

    out["CLOUD_DOG__APP__SERVER_NAME"] = "localhost"
    out["CLOUD_DOG__API_SERVER__ENABLED"] = "true"
    out["CLOUD_DOG__API_SERVER__HOST"] = "0.0.0.0"
    out["CLOUD_DOG__API_SERVER__PORT"] = str(port)
    out["CLOUD_DOG__API_SERVER__URL"] = api_url
    out["CLOUD_DOG__API_SERVER__API_KEY"] = api_key
    out["CLOUD_DOG__WEB_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__MCP_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__A2A_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__LOG__API_SERVER_LOG"] = str((tmp_path / "it219_api.log").resolve())
    out["CLOUD_DOG__APP__CACHEFOLDER"] = str(cache_dir)
    out["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str(cache_dir)
    out["CLOUD_DOG__CONTEXT__FILE"] = str((cache_dir / "context.json").resolve())
    out["CLOUD_DOG__CONTEXT__SYSTEM_CONTEXT_FILE"] = str((cache_dir / "system_context.md").resolve())
    out["CLOUD_DOG__CONTEXT__AUTO_REFRESH"] = "false"
    out["CLOUD_DOG__CONTEXT__SKIP_ON_STARTUP"] = "false"
    out["CLOUD_DOG__CONTEXT__FORCE_REGENERATE"] = "false"
    out["CLOUD_DOG__SKIP_FIELD_ANALYSIS"] = "true"
    out["CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED"] = "false"
    out["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "false"
    out["CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED"] = "false"
    out["CLOUD_DOG__LANGUAGES__PREBUILD"] = ""
    out["CLOUD_DOG__LANGUAGES__ENFORCE_BUILT"] = "false"
    out["CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT"] = "10"
    out["CLOUD_DOG__DB__INCLUDE_TABLES"] = (
        "access_logs,annual_per_capita_consumption_of_sugar_and_sweeteners,annual_vacation_days,"
        "aon_medical_trend_rates_2024_25,api_key_groups,api_keys,average_sleep_duration,"
        "cancer_incidence,corruption_perceptions_index,countries"
    )
    out["CLOUD_DOG__LLM__NUM_PREDICT"] = "2048"
    out["CLOUD_DOG__LLM__QUERY_TIMEOUT"] = "180"
    out["CLOUD_DOG__CONTEXT__ENHANCEMENT__NUM_PREDICT"] = "2048"
    out["CLOUD_DOG__CONTEXT__ENHANCEMENT__RETRY_MAX_NUM_PREDICT"] = "4096"
    out["CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_TIMEOUT"] = "180"
    out["CLOUD_DOG__CONTEXT__ENHANCEMENT__TARGET_SIZE_TOKENS"] = "8192"

    seed_cache = _discover_seed_cache_dir(base_path, kv)
    if seed_cache:
        shutil.copytree(seed_cache, cache_dir, dirs_exist_ok=True)
        context_path = cache_dir / "context.json"
        if context_path.exists():
            try:
                seeded = json.loads(context_path.read_text(encoding="utf-8"))
                seeded.pop("config_fingerprint", None)
                seeded.pop("config_fingerprint_keys", None)
                seeded.pop("validation_failed", None)
                seeded.pop("restart_from_stage", None)
                seeded["build_in_progress"] = False
                seeded["skeleton_only"] = False
                context_path.write_text(json.dumps(seeded, indent=2), encoding="utf-8")
            except Exception:
                pass
        for checkpoint in cache_dir.glob("context_*.json"):
            try:
                checkpoint.unlink()
            except Exception:
                pass

    env_path = tmp_path / "it219.env"
    env_path.write_text("\n".join(f"{k}={v}" for k, v in out.items()) + "\n", encoding="utf-8")
    return env_path, api_url, api_key


def _stop_api(project_root: Path, env_file: str, control_env: Dict[str, str]) -> None:
    run_env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUD_DOG__")}
    run_env.update(control_env)
    subprocess.run(
        ["./server_control.sh", "--env", env_file, "force-stop", "api"],
        cwd=project_root,
        env=run_env,
        capture_output=True,
        text=True,
        check=False,
    )



def _headers(api_key: str) -> Dict[str, str]:
    return {"X-API-Key": str(api_key)}


@pytest.fixture(scope="module")
def _it219_runtime(pytestconfig, test_config, test_timeout, tmp_path_factory):
    resolved_env_file = resolve_env_file_path(pytestconfig.getoption("--env"))
    assert resolved_env_file, "CRITICAL ERROR: --env parameter is REQUIRED"

    api_base = str(test_config.get("api_server.base_url") or "").rstrip("/")
    if api_base.startswith("https://") or "env-PREPROD" in resolved_env_file:
        return {
            "api_base_url": api_base,
            "api_key": str(test_config.get("api_server.api_key") or test_config.get("mcp_server.api_key") or "12345678"),
        }

    tmp_path = tmp_path_factory.mktemp("it219")
    isolated_env, api_url, api_key = _build_isolated_api_env(resolved_env_file, tmp_path)
    control_env = {
        "CLOUD_DOG_SERVER_PID_DIR": str((tmp_path / ".pids").resolve()),
        "INITIAL_WAIT": "1",
        "API_MAX_WAIT": str(max(60, int(float(test_timeout) // 2) or 60)),
        "MAX_WAIT": str(max(60, int(float(test_timeout) // 2) or 60)),
    }
    run_env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUD_DOG__")}
    run_env.update(control_env)

    _stop_api(project_root, str(isolated_env), control_env)
    started = subprocess.run(
        ["./server_control.sh", "--env", str(isolated_env), "restart", "api"],
        cwd=project_root,
        capture_output=True,
        text=True,
        env=run_env,
        check=False,
    )
    if started.returncode != 0:
        pytest.fail(
            "Managed IT2.19 isolated API startup failed.\n"
            f"STDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}"
        )

    try:
        _wait_for_ready(api_url, api_key, timeout_seconds=float(test_timeout))
        yield {
            "api_base_url": api_url,
            "api_key": api_key,
        }
    finally:
        _stop_api(project_root, str(isolated_env), control_env)


@pytest.fixture(scope="module")
def api_base_url(_it219_runtime):
    return _it219_runtime["api_base_url"]


@pytest.fixture(scope="module")
def api_key(_it219_runtime):
    return _it219_runtime["api_key"]


def _wait_for_ready(api_base_url: str, api_key: str, *, timeout_seconds: float) -> None:
    deadline = time.time() + float(timeout_seconds)
    last = None
    while time.time() < deadline:
        try:
            resp = requests.get(f"{api_base_url}/health", timeout=10)
            if resp.status_code == 200:
                payload = resp.json() or {}
                last = payload
                if payload.get("ready") is True:
                    return
            else:
                last = {"status": resp.status_code, "body": (resp.text or "")[:200]}
        except Exception as exc:
            last = {"error": str(exc)[:200]}
        time.sleep(1.0)
    pytest.fail(f"API not ready within timeout (last={last})")


def _submit_query_when_ready(
    api_base_url: str,
    api_key: str,
    payload: Dict[str, object],
    *,
    timeout_seconds: float,
) -> requests.Response:
    deadline = time.time() + float(timeout_seconds)
    last = None
    while time.time() < deadline:
        try:
            resp = requests.post(
                f"{api_base_url}/query",
                headers=_headers(api_key),
                json=payload,
                timeout=min(60.0, float(timeout_seconds)),
            )
            if resp.status_code == 200:
                return resp
            last = {"status": resp.status_code, "body": (resp.text or "")[:300]}
            if resp.status_code == 503:
                time.sleep(1.0)
                continue
            pytest.fail(f"Unexpected /query response while waiting for readiness: {last}")
        except Exception as exc:
            last = {"error": str(exc)[:300]}
            time.sleep(1.0)

    pytest.fail(f"/query did not become ready within timeout (last={last})")


def _rerun_existing_job(api_base_url: str, api_key: str, *, timeout_seconds: float) -> str:
    history = requests.get(
        f"{api_base_url}/history",
        headers=_headers(api_key),
        params={"limit": 50},
        timeout=min(60.0, float(timeout_seconds)),
    )
    assert history.status_code == 200, history.text[:200]
    payload = history.json() or {}
    assert payload.get("success") is True, payload
    jobs = payload.get("history") or []
    source_job_id = None
    for job in jobs:
        if not isinstance(job, dict):
            continue
        candidate = str(job.get("job_id") or "").strip()
        question = str(job.get("question") or "").strip()
        if candidate.startswith("JOB-") and question:
            source_job_id = candidate
            break
    assert source_job_id, f"No rerunnable job found in history payload: {payload}"

    rerun = requests.post(
        f"{api_base_url}/jobs/{source_job_id}/rerun",
        headers=_headers(api_key),
        timeout=min(60.0, float(timeout_seconds)),
    )
    assert rerun.status_code == 200, rerun.text[:200]
    rerun_payload = rerun.json() or {}
    assert rerun_payload.get("success") is True, rerun_payload
    new_job_id = str(rerun_payload.get("new_job_id") or "").strip()
    assert new_job_id.startswith("JOB-"), f"Invalid rerun job id: {rerun_payload}"
    return new_job_id


def _pick_table_and_field(api_base_url: str, api_key: str, *, timeout_seconds: float) -> Tuple[str, str]:
    resp = requests.get(f"{api_base_url}/context/full", headers=_headers(api_key), timeout=timeout_seconds)
    assert resp.status_code == 200, resp.text[:200]
    payload = resp.json() or {}
    tables = payload.get("tables") or []
    if isinstance(tables, dict):
        tables = list(tables.values())
    for table in tables:
        if not isinstance(table, dict):
            continue
        if table.get("enabled", True) is False:
            continue
        name = str(table.get("name") or "").strip()
        schema = table.get("schema") or {}
        columns = schema.get("columns") or {}
        if name and isinstance(columns, dict) and columns:
            field = next(iter(columns.keys()))
            return name, field
    pytest.fail("No enabled table with schema columns found via /context/full")
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_operational_endpoints(api_base_url, api_key, test_timeout):
    timeout = float(test_timeout)
    _wait_for_ready(api_base_url, api_key, timeout_seconds=timeout)

    health = requests.get(f"{api_base_url}/health", timeout=10)
    assert health.status_code == 200, health.text[:200]

    health_ctx = requests.get(f"{api_base_url}/health/context", headers=_headers(api_key), timeout=30)
    assert health_ctx.status_code == 200, health_ctx.text[:200]
    assert isinstance(health_ctx.json() or {}, dict)

    status = requests.get(f"{api_base_url}/status", headers=_headers(api_key), timeout=30)
    assert status.status_code == 200, status.text[:200]
    assert isinstance(status.json() or {}, dict)

    activity = requests.get(f"{api_base_url}/activity", headers=_headers(api_key), timeout=30)
    assert activity.status_code == 200, activity.text[:200]
    assert isinstance(activity.json() or {}, dict)

    history = requests.get(f"{api_base_url}/history?limit=5", headers=_headers(api_key), timeout=30)
    assert history.status_code == 200, history.text[:200]
    history_payload = history.json() or {}
    assert "success" in history_payload

    sync = requests.post(f"{api_base_url}/jobs/sync", headers=_headers(api_key), timeout=30)
    assert sync.status_code == 200, sync.text[:200]
    sync_payload = sync.json() or {}
    assert "success" in sync_payload

    auto_injection = requests.get(f"{api_base_url}/api/auto_injection_stats", headers=_headers(api_key), timeout=30)
    assert auto_injection.status_code == 200, auto_injection.text[:200]
    auto_payload = auto_injection.json() or {}
    assert "success" in auto_payload

    zero_cfg = requests.get(f"{api_base_url}/config/zero_as_missing", headers=_headers(api_key), timeout=30)
    assert zero_cfg.status_code == 200, zero_cfg.text[:200]
    zero_payload = zero_cfg.json() or {}
    assert "min_confidence" in zero_payload or "error" in zero_payload
    if "min_confidence" in zero_payload:
        zero_post = requests.post(
            f"{api_base_url}/config/zero_as_missing",
            headers=_headers(api_key),
            json={"min_confidence": zero_payload.get("min_confidence")},
            timeout=30,
        )
        assert zero_post.status_code == 200, zero_post.text[:200]
        zero_post_payload = zero_post.json() or {}
        assert zero_post_payload.get("success") is True or "error" in zero_post_payload

    tables = requests.get(f"{api_base_url}/tables", headers=_headers(api_key), timeout=30)
    assert tables.status_code == 200, tables.text[:200]
    tables_payload = tables.json() or {}
    assert tables_payload.get("success") is True or "error" in tables_payload
    table_list = tables_payload.get("tables") or []
    if table_list:
        table_name = table_list[0].get("name") if isinstance(table_list[0], dict) else None
        if table_name:
            delete_rows = requests.delete(
                f"{api_base_url}/tables/{table_name}/records",
                headers=_headers(api_key),
                params={"where_clause": "1=0"},
                timeout=30,
            )
            assert delete_rows.status_code == 200, delete_rows.text[:200]
            delete_payload = delete_rows.json() or {}
            assert delete_payload.get("success") is True or "error" in delete_payload
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_search_and_metadata_endpoints(api_base_url, api_key, test_timeout):
    timeout = float(test_timeout)
    _wait_for_ready(api_base_url, api_key, timeout_seconds=timeout)

    search_cfg = requests.get(f"{api_base_url}/search/config", headers=_headers(api_key), timeout=30)
    assert search_cfg.status_code == 200, search_cfg.text[:200]
    cfg_payload = search_cfg.json() or {}
    assert "language" in cfg_payload

    stem = requests.get(
        f"{api_base_url}/search/stem",
        headers=_headers(api_key),
        params={"text": "happiness scores", "language": "en"},
        timeout=30,
    )
    assert stem.status_code == 200, stem.text[:200]
    stem_payload = stem.json() or {}
    assert "stems" in stem_payload

    search_tables = requests.post(
        f"{api_base_url}/search/tables",
        headers=_headers(api_key),
        json={"query": "happiness", "use_stemming": True, "use_llm_fallback": False},
        timeout=30,
    )
    assert search_tables.status_code == 200, search_tables.text[:200]
    tables_payload = search_tables.json() or {}
    assert "tables_found" in tables_payload or "error" in tables_payload

    test_search = requests.post(
        f"{api_base_url}/test/search",
        headers=_headers(api_key),
        json={"query": "happiness", "use_stemming": True, "use_llm_fallback": False, "top_k": 5},
        timeout=30,
    )
    assert test_search.status_code == 200, test_search.text[:200]
    test_search_payload = test_search.json() or {}
    assert "results" in test_search_payload or "error" in test_search_payload

    table_name, field_name = _pick_table_and_field(api_base_url, api_key, timeout_seconds=timeout)
    sql = f"SELECT `{field_name}` FROM `{table_name}` LIMIT 1"
    validate_sql = requests.post(
        f"{api_base_url}/test/validate_sql",
        headers=_headers(api_key),
        json={"sql": sql},
        timeout=timeout,
    )
    assert validate_sql.status_code == 200, validate_sql.text[:200]
    validate_payload = validate_sql.json() or {}
    assert "is_valid" in validate_payload or "error" in validate_payload

    metadata = requests.get(f"{api_base_url}/metadata/validate", headers=_headers(api_key), timeout=timeout)
    assert metadata.status_code == 200, metadata.text[:200]
    metadata_payload = metadata.json() or {}
    assert "status" in metadata_payload or "issues_found" in metadata_payload

    column_selection = requests.post(
        f"{api_base_url}/test/column_selection",
        headers=_headers(api_key),
        json={
            "question": f"Return a single metric for {table_name} with a limit of 1.",
            "expected_column": field_name,
            "table_name": table_name,
            "use_history": False,
        },
        timeout=timeout,
    )
    assert column_selection.status_code == 200, column_selection.text[:200]
    column_payload = column_selection.json() or {}
    assert column_payload.get("success") is True or "error" in column_payload
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_measurement_terms_endpoints(api_base_url, api_key, test_timeout):
    timeout = float(test_timeout)
    _wait_for_ready(api_base_url, api_key, timeout_seconds=timeout)

    detect = requests.get(
        f"{api_base_url}/measurement_terms/detect_language",
        headers=_headers(api_key),
        params={"query": "Bonjour, compare la santé et le bonheur"},
        timeout=30,
    )
    assert detect.status_code == 200, detect.text[:200]
    detect_payload = detect.json() or {}
    assert "language" in detect_payload or "detected_language" in detect_payload or "error" in detect_payload

    get_terms = requests.get(
        f"{api_base_url}/measurement_terms/get",
        headers=_headers(api_key),
        params={"language": "en"},
        timeout=30,
    )
    assert get_terms.status_code == 200, get_terms.text[:200]
    get_payload = get_terms.json() or {}
    assert "terms" in get_payload or "languages" in get_payload

    generate = requests.post(
        f"{api_base_url}/measurement_terms/generate",
        headers=_headers(api_key),
        json={"language": "en"},
        timeout=timeout,
    )
    assert generate.status_code == 200, generate.text[:200]
    gen_payload = generate.json() or {}
    assert gen_payload.get("status") in ("already_exists", "generated") or "error" in gen_payload
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_job_cancel_and_stop_endpoints(api_base_url, api_key, test_timeout):
    timeout = float(test_timeout)
    _wait_for_ready(api_base_url, api_key, timeout_seconds=timeout)

    job_id = _rerun_existing_job(api_base_url, api_key, timeout_seconds=min(timeout, 120.0))

    stop = requests.post(f"{api_base_url}/stop", headers=_headers(api_key), params={"job_id": job_id}, timeout=30)
    assert stop.status_code == 200, stop.text[:200]
    stop_payload = stop.json() or {}
    assert "success" in stop_payload

    cancel = requests.post(f"{api_base_url}/jobs/{job_id}/cancel", headers=_headers(api_key), timeout=30)
    assert cancel.status_code == 200, cancel.text[:200]
    cancel_payload = cancel.json() or {}
    assert cancel_payload.get("status") in ("success", "warning")
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_field_gap_and_analysis_endpoints(api_base_url, api_key, test_timeout):
    timeout = float(test_timeout)
    _wait_for_ready(api_base_url, api_key, timeout_seconds=min(timeout, 120.0))

    table_name, field_name = _pick_table_and_field(api_base_url, api_key, timeout_seconds=timeout)

    gaps = requests.get(
        f"{api_base_url}/field/{table_name}/{field_name}/gaps",
        headers=_headers(api_key),
        timeout=30,
    )
    assert gaps.status_code == 200, gaps.text[:200]
    gaps_payload = gaps.json() or {}
    assert "has_gaps" in gaps_payload or "error" in gaps_payload

    # Round-trip with current value to avoid changing semantics.
    has_gaps = str(gaps_payload.get("has_gaps") or "none").lower()
    if has_gaps not in ("null", "zero", "both", "none"):
        has_gaps = "none"
    gaps_set = requests.post(
        f"{api_base_url}/field/{table_name}/{field_name}/gaps",
        headers=_headers(api_key),
        json={"has_gaps": has_gaps},
        timeout=30,
    )
    assert gaps_set.status_code == 200, gaps_set.text[:200]
    gaps_set_payload = gaps_set.json() or {}
    assert gaps_set_payload.get("success") is True or "error" in gaps_set_payload

    analysis = requests.get(
        f"{api_base_url}/field/{table_name}/{field_name}/analysis",
        headers=_headers(api_key),
        timeout=30,
    )
    assert analysis.status_code == 200, analysis.text[:200]
    analysis_payload = analysis.json() or {}
    assert "zero_as_missing" in analysis_payload or "error" in analysis_payload
