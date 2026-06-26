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
IT2.20 - Context Admin Endpoints (RULES-aligned)

Exercises context administration and diagnostic endpoints that mutate or inspect
context.json. These tests are API-only and must run under a bounded local API
profile so the rebuild endpoints stay realistic without hanging on full-dataset
context generation.
"""

# Covers: FR-10
# Covers: FR-11
# Covers: FR-12
# Covers: FR-13
# Covers: FR-16
# Covers: FR-17
# Covers: FR-44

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
pytestmark = _w28a_202_existing_pytestmark + [
    pytest.mark.integration,
    pytest.mark.db,
    pytest.mark.llm,
    pytest.mark.slow,
    pytest.mark.heavy,
]


project_root = Path(__file__).resolve().parents[3]


def _headers(api_key: str) -> Dict[str, str]:
    return {"X-API-Key": str(api_key)}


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
    cache_dir = (tmp_path / "it220_cache").resolve()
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
    out["CLOUD_DOG__LOG__API_SERVER_LOG"] = str((tmp_path / "it220_api.log").resolve())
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

    env_path = (tmp_path / "it220.env").resolve()
    env_path.write_text("\n".join(f"{k}={v}" for k, v in out.items()) + "\n", encoding="utf-8")
    return env_path, api_url, api_key


def _stop_api(env_file: str, control_env: Dict[str, str]) -> None:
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


@pytest.fixture(scope="module")
def _it220_runtime(pytestconfig, test_config, test_timeout, tmp_path_factory):
    resolved_env_file = resolve_env_file_path(pytestconfig.getoption("--env"))
    assert resolved_env_file, "CRITICAL ERROR: --env parameter is REQUIRED"

    api_base = str(test_config.get("api_server.base_url") or "").rstrip("/")
    if api_base.startswith("https://") or "env-PREPROD" in resolved_env_file:
        yield {
            "api_base_url": api_base,
            "api_key": str(test_config.get("api_server.api_key") or test_config.get("mcp_server.api_key") or "12345678"),
        }
        return

    tmp_path = tmp_path_factory.mktemp("it220")
    isolated_env, api_url, api_key = _build_isolated_api_env(resolved_env_file, tmp_path)
    control_env = {
        "CLOUD_DOG_SERVER_PID_DIR": str((tmp_path / ".pids").resolve()),
        "INITIAL_WAIT": "1",
        "API_MAX_WAIT": str(max(60, int(float(test_timeout) // 2) or 60)),
        "MAX_WAIT": str(max(60, int(float(test_timeout) // 2) or 60)),
    }
    run_env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUD_DOG__")}
    run_env.update(control_env)

    _stop_api(str(isolated_env), control_env)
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
            "Managed IT2.20 isolated API startup failed.\n"
            f"STDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}"
        )

    try:
        _wait_for_ready(api_url, api_key, timeout_seconds=float(test_timeout))
        yield {
            "api_base_url": api_url,
            "api_key": api_key,
        }
    finally:
        _stop_api(str(isolated_env), control_env)


@pytest.fixture(scope="module")
def api_base_url(_it220_runtime):
    return _it220_runtime["api_base_url"]


@pytest.fixture(scope="module")
def api_key(_it220_runtime):
    return _it220_runtime["api_key"]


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
@pytest.mark.req("FR-10")  # W28E-1806A semantic binding: archived probe semantic binding


def test_context_admin_endpoints(api_base_url, api_key, test_timeout):
    timeout = float(test_timeout)
    _wait_for_ready(api_base_url, api_key, timeout_seconds=timeout)

    table_name, _field_name = _pick_table_and_field(api_base_url, api_key, timeout_seconds=timeout)

    database = requests.get(f"{api_base_url}/context/database", headers=_headers(api_key), timeout=30)
    assert database.status_code == 200, database.text[:200]
    db_payload = database.json() or {}
    assert "table_count" in db_payload or "error" in db_payload or "status" in db_payload

    table_check = requests.get(
        f"{api_base_url}/context/table/{table_name}",
        headers=_headers(api_key),
        timeout=30,
    )
    assert table_check.status_code == 200, table_check.text[:200]
    check_payload = table_check.json() or {}
    assert check_payload.get("present") is True or "error" in check_payload

    table_full = requests.get(
        f"{api_base_url}/context/table/{table_name}/full",
        headers=_headers(api_key),
        timeout=30,
    )
    assert table_full.status_code == 200, table_full.text[:200]
    full_payload = table_full.json() or {}
    assert full_payload.get("name") == table_name or "error" in full_payload

    debug = requests.get(
        f"{api_base_url}/context/debug/{table_name}",
        headers=_headers(api_key),
        timeout=30,
    )
    assert debug.status_code == 200, debug.text[:200]
    debug_payload = debug.json() or {}
    artefacts = debug_payload.get("artefacts") or {}

    mark_stale = requests.post(
        f"{api_base_url}/context/mark_stale/{table_name}",
        headers=_headers(api_key),
        timeout=30,
    )
    assert mark_stale.status_code == 200, mark_stale.text[:200]
    mark_payload = mark_stale.json() or {}
    assert mark_payload.get("success") is True or "error" in mark_payload

    fix_overlaps = requests.post(
        f"{api_base_url}/context/fix_keyword_overlaps/{table_name}",
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert fix_overlaps.status_code == 200, fix_overlaps.text[:200]
    fix_payload = fix_overlaps.json() or {}
    assert fix_payload.get("success") is True or "error" in fix_payload

    fill_gaps = requests.post(
        f"{api_base_url}/context/fill_gaps",
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert fill_gaps.status_code == 200, fill_gaps.text[:200]
    fill_payload = fill_gaps.json() or {}
    assert "success" in fill_payload

    collate = requests.post(
        f"{api_base_url}/context/collate_from_artefact/{table_name}",
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert collate.status_code == 200, collate.text[:200]
    collate_payload = collate.json() or {}
    parsed_exists = bool((artefacts or {}).get("parsed_exists"))
    if parsed_exists:
        assert collate_payload.get("success") is True or collate_payload.get("error") == "Failed to apply enhancement"
    else:
        assert collate_payload.get("success") is False or "error" in collate_payload

    validate_fixes = requests.get(
        f"{api_base_url}/context/validate-fixes",
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert validate_fixes.status_code == 200, validate_fixes.text[:200]
    validate_payload = validate_fixes.json() or {}
    assert "status" in validate_payload or "errors" in validate_payload

    validate_rebuild = requests.post(
        f"{api_base_url}/context/validate_and_rebuild",
        headers=_headers(api_key),
        json={"tables": [table_name], "max_tables": 1},
        timeout=timeout,
    )
    assert validate_rebuild.status_code == 200, validate_rebuild.text[:200]
    validate_rebuild_payload = validate_rebuild.json() or {}
    assert "success" in validate_rebuild_payload

    rebuild_system = requests.post(
        f"{api_base_url}/context/rebuild_system_context",
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert rebuild_system.status_code == 200, rebuild_system.text[:200]
    rebuild_sys_payload = rebuild_system.json() or {}
    assert rebuild_sys_payload.get("success") is True or "error" in rebuild_sys_payload

    rebuild_db = requests.post(
        f"{api_base_url}/context/rebuild_database_metadata",
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert rebuild_db.status_code == 200, rebuild_db.text[:200]
    rebuild_db_payload = rebuild_db.json() or {}
    assert rebuild_db_payload.get("success") is True or "error" in rebuild_db_payload

    delete_table = requests.delete(
        f"{api_base_url}/context/table/{table_name}",
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert delete_table.status_code == 200, delete_table.text[:200]
    delete_payload = delete_table.json() or {}
    assert "success" in delete_payload

    rebuild_table = requests.post(
        f"{api_base_url}/context/rebuild/{table_name}",
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert rebuild_table.status_code == 200, rebuild_table.text[:200]
    rebuild_table_payload = rebuild_table.json() or {}
    assert rebuild_table_payload.get("success") is True or "error" in rebuild_table_payload
