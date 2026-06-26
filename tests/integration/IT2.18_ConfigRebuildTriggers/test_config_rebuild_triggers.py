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
IT2.18 - Config Rebuild Triggers (RULES-aligned)

Validates:
- Restart with unchanged config does NOT trigger a rebuild (cache reuse).
- Change in rebuild-critical settings DOES trigger a rebuild.

Notes:
- Uses 10-table limit profile via --env.
- Uses server_control.sh for restarts (RULES.md).
"""

# Covers: FR-37

from __future__ import annotations

import json
from datetime import datetime, timezone
import shutil
import subprocess
import time
import socket
from pathlib import Path
from typing import Dict, Any, Tuple

import pytest
import requests
import os

from tests.conftest import resolve_env_file_path
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.docker, pytest.mark.db, pytest.mark.llm, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]


project_root = Path(__file__).resolve().parents[3]


def _resolve_env_file_option(raw_env: object) -> str:
    """Resolve pytest --env option to a concrete env file path."""
    return resolve_env_file_path(raw_env)


def _headers(api_key: str) -> Dict[str, str]:
    return {"X-API-Key": str(api_key)}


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


def _discover_seed_cache_dir(base_env_path: Path, base_kv: Dict[str, str]) -> Path | None:
    cache_candidates: list[str] = []

    def _add_cache_values(values: Dict[str, str]) -> None:
        for key in ("CLOUD_DOG__CONTEXT__CACHE_DIR", "CLOUD_DOG__APP__CACHEFOLDER"):
            raw = str(values.get(key) or "").strip()
            if raw and raw not in cache_candidates:
                cache_candidates.append(raw)

    _add_cache_values(base_kv)

    # If the active env points to subset/baseline profiles, include those cache locations too.
    for env_key in (
        "CLOUD_DOG__TEST__SUBSET_ENV_FILE",
        "CLOUD_DOG__TEST__BASELINE_ENV_FILE",
        "CLOUD_DOG__TEST__BASELINE_SUBSET_ENV_FILE",
    ):
        raw_env = str(base_kv.get(env_key) or "").strip()
        if not raw_env:
            continue
        resolved_env = _resolve_env_relative_path(base_env_path, raw_env)
        if not resolved_env or not resolved_env.exists():
            continue
        try:
            _add_cache_values(_parse_env_file(resolved_env))
        except Exception:
            continue

    # Final fallback candidates for local runs.
    for fallback in ("cache", "working/system-managed-cache"):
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
    base_path = Path(base_env_file)
    kv = _parse_env_file(base_path)

    api_key = str(
        kv.get("CLOUD_DOG__API_SERVER__API_KEY")
        or kv.get("CLOUD_DOG__MCP_SERVER__API_KEY")
        or "12345678"
    )

    port = _find_free_port()
    api_url = f"http://localhost:{port}"
    out = dict(kv)
    # Strip container-only TLS path vars from inherited profile; they break local LLM HTTPS calls.
    for tls_key in ("REQUESTS_CA_BUNDLE", "SSL_CERT_FILE", "CURL_CA_BUNDLE", "CLOUD_DOG__TLS__CA_BUNDLE"):
        out.pop(tls_key, None)

    out["CLOUD_DOG__APP__SERVER_NAME"] = "localhost"
    out["CLOUD_DOG__API_SERVER__ENABLED"] = "true"
    out["CLOUD_DOG__API_SERVER__HOST"] = "0.0.0.0"
    out["CLOUD_DOG__API_SERVER__PORT"] = str(port)
    out["CLOUD_DOG__API_SERVER__URL"] = api_url
    out["CLOUD_DOG__API_SERVER__API_KEY"] = api_key
    out["CLOUD_DOG__WEB_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__MCP_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__A2A_SERVER__ENABLED"] = "false"
    # IT2.18 validates rebuild triggers, not i18n generation; skip prebuild for deterministic timing.
    out["CLOUD_DOG__LANGUAGES__PREBUILD"] = ""
    out["CLOUD_DOG__LANGUAGES__ENFORCE_BUILT"] = "false"
    out["CLOUD_DOG__LOG__API_SERVER_LOG"] = str((tmp_path / "it218_api.log").resolve())
    out["CLOUD_DOG__LLM__NUM_PREDICT"] = "2048"
    out["CLOUD_DOG__LLM__QUERY_TIMEOUT"] = "180"
    out["CLOUD_DOG__CONTEXT__ENHANCEMENT__NUM_PREDICT"] = "2048"
    out["CLOUD_DOG__CONTEXT__ENHANCEMENT__RETRY_MAX_NUM_PREDICT"] = "4096"
    out["CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_TIMEOUT"] = "180"
    out["CLOUD_DOG__CONTEXT__ENHANCEMENT__TARGET_SIZE_TOKENS"] = "8192"

    # Keep IT2.18 fail-fast and deterministic on isolated runtime when base profile is uncapped.
    include_limit_raw = str(out.get("CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT") or "0").strip()
    try:
        include_limit = int(include_limit_raw)
    except Exception:
        include_limit = 0
    if include_limit <= 0:
        out["CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT"] = "10"
    if not str(out.get("CLOUD_DOG__DB__INCLUDE_TABLES") or "").strip():
        out["CLOUD_DOG__DB__INCLUDE_TABLES"] = (
            "countries,gallup_world_happiness_index,corruption_perceptions_index,press_freedom_index,"
            "wb_gini_index_of_inequality,annual_vacation_days,average_sleep_duration,cancer_incidence,"
            "environmental_vulnerability_notre_dame,fragile_state_index"
        )

    cache_dir = (tmp_path / "it218_cache").resolve()
    seed_cache = _discover_seed_cache_dir(base_path, kv)
    if seed_cache:
        try:
            shutil.copytree(seed_cache, cache_dir, dirs_exist_ok=True)

            # Normalize copied cache metadata for this isolated test run:
            # - Remove persisted config fingerprint so baseline start records current env as baseline.
            # - Drop incremental checkpoints that may represent partial/in-progress stages.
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
                except Exception as normalize_err:
                    print(f"[IT2.18] WARN: failed to normalize seeded context metadata: {normalize_err}")

            for checkpoint in cache_dir.glob("context_*.json"):
                try:
                    checkpoint.unlink()
                except Exception:
                    pass

            print(f"[IT2.18] Seeded isolated cache from {seed_cache}")
        except Exception as exc:
            print(f"[IT2.18] WARN: failed to seed cache from {seed_cache}: {exc}")

    out["CLOUD_DOG__APP__CACHEFOLDER"] = str(cache_dir)
    out["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str(cache_dir)
    # IT2.18 validates restart/rebuild semantics against a bounded but complete context.
    # The older shallow startup profile no longer satisfies the current completeness gate and
    # causes unchanged-config restarts to rebuild or stall before the actual trigger contract
    # is exercised.
    out["CLOUD_DOG__SKIP_FIELD_ANALYSIS"] = "true"
    out["CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED"] = "false"
    out["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "true"
    out["CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED"] = "true"
    out["CLOUD_DOG__CONTEXT__AUTO_REFRESH"] = "true"

    env_path = tmp_path / "it218.env"
    lines = [f"{k}={v}" for k, v in out.items()]
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_path, api_url, api_key


def _run_server_control(
    env_file: str,
    action: str,
    component: str = "api",
    *,
    env_overrides: Dict[str, str] | None = None,
    remove_keys: list[str] | None = None,
) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUD_DOG__")}
    for key in remove_keys or []:
        env.pop(key, None)
    if env_overrides:
        env.update(env_overrides)
    def _invoke(cmd_action: str):
        return subprocess.run(
            ["./server_control.sh", "--env", env_file, cmd_action, component],
            capture_output=True,
            text=True,
            cwd=project_root,
            env=env,
        )

    result = _invoke(action)
    print(result.stdout)
    if result.returncode != 0:
        print(result.stderr)
        merged = f"{result.stdout}\n{result.stderr}".lower()
        recoverable_markers = [
            "use 'force-stop",
            "port 8083 is occupied",
            "pid invalid but port 8083 occupied",
            "process died",
            "address already in use",
            "bind on address",
        ]
        if any(marker in merged for marker in recoverable_markers):
            force = _invoke("force-stop")
            print(force.stdout)
            if force.returncode != 0:
                print(force.stderr)
                pytest.fail(
                    f"server_control.sh recovery force-stop failed: component={component} env={env_file}"
                )
            retry = _invoke(action)
            print(retry.stdout)
            if retry.returncode == 0:
                return
            print(retry.stderr)
            pytest.fail(
                f"server_control.sh failed after force-stop recovery: action={action} component={component} env={env_file}"
            )
        pytest.fail(f"server_control.sh failed: action={action} component={component} env={env_file}")


def _wait_for_ready(api_base_url: str, api_key: str, timeout_seconds: float) -> Dict[str, Any]:
    deadline = time.time() + float(timeout_seconds)
    last = None
    while time.time() < deadline:
        try:
            r = requests.get(f"{api_base_url}/health", headers=_headers(api_key), timeout=10)
            if r.status_code == 200:
                last = r.json() or {}
                if last.get("ready") and str(last.get("status") or "").lower() == "healthy":
                    return last
        except Exception:
            pass
        time.sleep(3)
    pytest.fail(f"API not ready within {timeout_seconds}s. Last /health payload: {last}")


def _wait_for_ready_state(
    api_base_url: str,
    api_key: str,
    timeout_seconds: float,
    poll_interval_seconds: float = 3.0,
) -> Tuple[bool, Dict[str, Any] | None, float]:
    deadline = time.time() + float(timeout_seconds)
    start = time.time()
    last = None
    while time.time() < deadline:
        try:
            r = requests.get(f"{api_base_url}/health", headers=_headers(api_key), timeout=10)
            if r.status_code == 200:
                last = r.json() or {}
                if last.get("ready") and str(last.get("status") or "").lower() == "healthy":
                    return True, last, (time.time() - start)
        except Exception:
            pass
        time.sleep(float(poll_interval_seconds))
    return False, last, (time.time() - start)


def _detect_rebuild(api_base_url: str, api_key: str, timeout_seconds: float) -> bool:
    """
    Returns True if a rebuild is detected within timeout_seconds.
    """
    deadline = time.time() + float(timeout_seconds)
    while time.time() < deadline:
        try:
            r = requests.get(
                f"{api_base_url}/context/build_status",
                headers=_headers(api_key),
                timeout=10,
            )
            if r.status_code == 200:
                data = r.json() or {}
                progress = data.get("context_progress") or {}
                phase = progress.get("phase")
                total = int(progress.get("total_tables") or 0)
                if phase and phase != "ready" and total > 0:
                    return True
        except Exception:
            pass
        time.sleep(3)
    return False


def _logs_contain(api_base_url: str, api_key: str, needle: str, lines: int = 200) -> bool:
    r = requests.get(
        f"{api_base_url}/logs?type=api&lines={int(lines)}",
        headers=_headers(api_key),
        timeout=10,
    )
    if r.status_code != 200:
        return False
    data = r.json() or {}
    logs = data.get("logs") or []
    return any(needle in line for line in logs)


def _write_waiting_artifact(
    *,
    api_base_url: str,
    api_key: str,
    timeout_seconds: float,
    elapsed_seconds: float,
    last_health: Dict[str, Any] | None,
) -> Path:
    out_dir = project_root / "test_results"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"IT2.18_rebuild_waiting_{ts}.json"

    build_status: Dict[str, Any] | None = None
    validate_status: Dict[str, Any] | None = None
    try:
        b = requests.get(f"{api_base_url}/context/build_status", headers=_headers(api_key), timeout=15)
        if b.status_code == 200:
            build_status = b.json() or {}
    except Exception:
        pass
    try:
        v = requests.get(f"{api_base_url}/context/validate", headers=_headers(api_key), timeout=30)
        if v.status_code == 200:
            validate_status = v.json() or {}
    except Exception:
        pass

    payload = {
        "event": "REBUILD_WAITING",
        "api_base_url": api_base_url,
        "timeout_seconds": float(timeout_seconds),
        "elapsed_seconds": float(elapsed_seconds),
        "last_health": last_health,
        "build_status": build_status,
        "validate_status": validate_status,
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_path


def _it218_ready_timeout_seconds(test_timeout: float, test_config) -> float:
    raw = (
        os.getenv("CLOUD_DOG__TEST__IT218_READY_TIMEOUT_SECONDS")
        or test_config.get("test.it2_18.ready_timeout")
        or min(float(test_timeout), 900.0)
    )
    return max(30.0, float(raw))


def _wait_for_clean_validation(
    api_base_url: str,
    api_key: str,
    timeout_seconds: float,
    poll_interval_seconds: float = 5.0,
) -> Tuple[bool, Dict[str, Any] | None, float]:
    """Wait until /context/validate reports PASSED with zero errors/warnings."""
    deadline = time.time() + float(timeout_seconds)
    start = time.time()
    last = None

    while time.time() < deadline:
        try:
            r = requests.get(
                f"{api_base_url}/context/validate",
                headers=_headers(api_key),
                timeout=30,
            )
            if r.status_code == 200:
                data = r.json() or {}
                last = data
                status = str(data.get("status", "")).upper()
                errors = int(data.get("counts", {}).get("errors", 0) or 0)
                warnings = int(data.get("counts", {}).get("warnings", 0) or 0)
                if status == "PASSED" and errors == 0 and warnings == 0:
                    return True, data, (time.time() - start)
        except Exception:
            pass

        time.sleep(float(poll_interval_seconds))

    return False, last, (time.time() - start)


def _context_signature(api_base_url: str, api_key: str) -> Dict[str, Any]:
    r = requests.get(
        f"{api_base_url}/context/full",
        headers=_headers(api_key),
        timeout=30,
    )
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    return {
        "schema_hash": data.get("schema_hash"),
        "config_fingerprint": data.get("config_fingerprint"),
        "table_count": len(data.get("tables") or []),
    }


def _write_modified_env(base_env: Path, tmp_path: Path, key: str, new_value: str) -> Path:
    lines = base_env.read_text(encoding="utf-8").splitlines()
    updated = False
    out = []
    for line in lines:
        if line.strip().startswith(f"{key}="):
            out.append(f"{key}={new_value}")
            updated = True
        else:
            out.append(line)
    if not updated:
        out.append(f"{key}={new_value}")
    dest = tmp_path / "env-rebuild-trigger"
    dest.write_text("\n".join(out) + "\n", encoding="utf-8")
    return dest
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-37")  # W28E-1806A semantic binding: configuration rebuild trigger coverage


def test_restart_same_env_reuses_context_without_rebuild(
    api_base_url,
    api_key,
    test_timeout,
    test_config,
    request,
    tmp_path,
):
    """
    Contract requested for restart hygiene:
    - Restart API with unchanged config.
    - Confirm no context rebuild is triggered.
    - Confirm context validation remains PASSED.
    - Confirm context signature (schema/config/table count) is unchanged.
    """
    env_file = _resolve_env_file_option(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("CRITICAL ERROR: --env parameter is REQUIRED.")
    env_path = Path(env_file)
    if not env_path.exists():
        pytest.fail(f"CRITICAL ERROR: env file not found: {env_path}")

    include_limit = int(test_config.get("db.include_tables_limit") or 0)
    if include_limit <= 0:
        print("[IT2.18] INFO: Running without subset include_tables_limit; proceeding on active profile")

    isolated_env, local_api_url, local_api_key = _build_isolated_api_env(str(env_path), tmp_path)
    control_env = {
        "CLOUD_DOG_SERVER_PID_DIR": str((tmp_path / ".pids").resolve()),
        "INITIAL_WAIT": "1",
        "API_MAX_WAIT": "60",
        "MAX_WAIT": "60",
    }

    ready_timeout = _it218_ready_timeout_seconds(float(test_timeout), test_config)
    validation_timeout = float(
        os.getenv("CLOUD_DOG__TEST__IT218_VALIDATION_TIMEOUT_SECONDS")
        or test_config.get("test.it2_18.validation_timeout")
        or min(float(test_timeout), 900.0)
    )

    try:
        _run_server_control(str(isolated_env), "restart", "api", env_overrides=control_env)
        _wait_for_ready(local_api_url, local_api_key, timeout_seconds=ready_timeout)

        # Ensure baseline context is clean before testing unchanged-config restart semantics.
        baseline_passed, _baseline_validation, baseline_elapsed = _wait_for_clean_validation(
            local_api_url,
            local_api_key,
            timeout_seconds=max(30.0, validation_timeout),
        )
        if not baseline_passed:
            artifact = _write_waiting_artifact(
                api_base_url=local_api_url,
                api_key=local_api_key,
                timeout_seconds=max(30.0, validation_timeout),
                elapsed_seconds=float(baseline_elapsed),
                last_health=None,
            )
            pytest.fail(
                "REBUILD_WAITING: baseline restart did not reach clean validation within "
                f"{max(30.0, validation_timeout)}s. Artifact: {artifact}. "
                "Run optional long-watch test to confirm eventual success."
            )

        before_sig = _context_signature(local_api_url, local_api_key)

        _run_server_control(str(isolated_env), "restart", "api", env_overrides=control_env)

        no_rebuild = not _detect_rebuild(local_api_url, local_api_key, timeout_seconds=60)
        assert no_rebuild, "Unexpected rebuild detected for unchanged config restart"

        _wait_for_ready(local_api_url, local_api_key, timeout_seconds=ready_timeout)
        after_sig = _context_signature(local_api_url, local_api_key)
        assert after_sig == before_sig, f"Context signature changed unexpectedly: before={before_sig}, after={after_sig}"

        passed, _last_validation, elapsed = _wait_for_clean_validation(
            local_api_url,
            local_api_key,
            timeout_seconds=max(30.0, validation_timeout),
        )
        if not passed:
            artifact = _write_waiting_artifact(
                api_base_url=local_api_url,
                api_key=local_api_key,
                timeout_seconds=max(30.0, validation_timeout),
                elapsed_seconds=float(elapsed),
                last_health=None,
            )
            pytest.fail(
                "REBUILD_WAITING: unchanged-config restart did not reach clean validation within "
                f"{max(30.0, validation_timeout)}s. Artifact: {artifact}. "
                "Run optional long-watch test to confirm eventual success."
            )
    finally:
        _run_server_control(str(isolated_env), "force-stop", "api", env_overrides=control_env)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-37")  # W28E-1806A semantic binding: configuration rebuild trigger coverage


def test_config_change_triggers_rebuild(
    api_base_url,
    api_key,
    test_timeout,
    test_config,
    request,
    tmp_path,
):
    env_file = _resolve_env_file_option(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("CRITICAL ERROR: --env parameter is REQUIRED.")
    env_path = Path(env_file)
    if not env_path.exists():
        pytest.fail(f"CRITICAL ERROR: env file not found: {env_path}")

    # Enforce 10-table limit for initial run
    include_limit = int(test_config.get("db.include_tables_limit") or 0)
    if include_limit <= 0:
        print("[IT2.18] INFO: Running without subset include_tables_limit; proceeding on active profile")

    isolated_env, local_api_url, local_api_key = _build_isolated_api_env(str(env_path), tmp_path)
    control_env = {
        "CLOUD_DOG_SERVER_PID_DIR": str((tmp_path / ".pids").resolve()),
        "INITIAL_WAIT": "1",
        "API_MAX_WAIT": "60",
        "MAX_WAIT": "60",
    }

    ready_timeout = _it218_ready_timeout_seconds(float(test_timeout), test_config)
    validation_timeout = float(
        os.getenv("CLOUD_DOG__TEST__IT218_VALIDATION_TIMEOUT_SECONDS")
        or test_config.get("test.it2_18.validation_timeout")
        or min(float(test_timeout), 900.0)
    )

    # 1) Restart with base env and wait ready (baseline)
    # Ensure test process env does not override env-file values
    env_key = "CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_MIN_KEYWORDS_COUNT"
    _run_server_control(str(isolated_env), "restart", "api", env_overrides=control_env, remove_keys=[env_key])
    _wait_for_ready(local_api_url, local_api_key, timeout_seconds=ready_timeout)
    baseline_passed, _baseline_validation, baseline_elapsed = _wait_for_clean_validation(
        local_api_url,
        local_api_key,
        timeout_seconds=max(30.0, validation_timeout),
    )
    if not baseline_passed:
        artifact = _write_waiting_artifact(
            api_base_url=local_api_url,
            api_key=local_api_key,
            timeout_seconds=max(30.0, validation_timeout),
            elapsed_seconds=float(baseline_elapsed),
            last_health=None,
        )
        pytest.fail(
            "REBUILD_WAITING: baseline restart did not reach clean validation within "
            f"{max(30.0, validation_timeout)}s. Artifact: {artifact}. "
            "Run optional long-watch test to confirm eventual success."
        )

    # 2) Restart with SAME env and confirm no rebuild
    _run_server_control(str(isolated_env), "restart", "api", env_overrides=control_env, remove_keys=[env_key])
    no_rebuild = not _detect_rebuild(local_api_url, local_api_key, timeout_seconds=45)
    assert no_rebuild, "Unexpected rebuild detected for unchanged config"
    _wait_for_ready(local_api_url, local_api_key, timeout_seconds=ready_timeout)
    same_passed, _same_validation, same_elapsed = _wait_for_clean_validation(
        local_api_url,
        local_api_key,
        timeout_seconds=max(30.0, validation_timeout),
    )
    if not same_passed:
        artifact = _write_waiting_artifact(
            api_base_url=local_api_url,
            api_key=local_api_key,
            timeout_seconds=max(30.0, validation_timeout),
            elapsed_seconds=float(same_elapsed),
            last_health=None,
        )
        pytest.fail(
            "REBUILD_WAITING: unchanged-config restart did not reach clean validation within "
            f"{max(30.0, validation_timeout)}s. Artifact: {artifact}. "
            "Run optional long-watch test to confirm eventual success."
        )

    # 3) Change a rebuild-critical setting and confirm rebuild
    base_val = test_config.get("context.enhancement.llm_min_keywords_count") or 0
    new_val = str(int(base_val) + 1) if str(base_val).isdigit() else "8"
    modified_env = _write_modified_env(isolated_env, tmp_path, env_key, new_val)

    # Force OS env override to ensure change is applied (highest priority)
    run_env_overrides = dict(control_env)
    run_env_overrides[env_key] = new_val
    _run_server_control(
        str(modified_env),
        "restart",
        "api",
        env_overrides=run_env_overrides,
        remove_keys=[env_key],
    )
    rebuild_detected = _detect_rebuild(local_api_url, local_api_key, timeout_seconds=60)
    assert rebuild_detected, "Expected rebuild after config change, but none detected"

    # Optional telemetry check: log text can vary by runtime/version, so keep this non-fatal.
    if not _logs_contain(local_api_url, local_api_key, "Config fingerprint mismatch"):
        print("[IT2.18] INFO: Rebuild detected without explicit 'Config fingerprint mismatch' log entry")

    # Wait for rebuild completion with fail-waiting semantics.
    # Keep this bounded for normal IT sweeps; long-watch remains optional.
    rebuild_ready_timeout = float(
        os.getenv("CLOUD_DOG__TEST__IT218_REBUILD_READY_TIMEOUT_SECONDS")
        or test_config.get("test.it2_18.rebuild_ready_timeout")
        or min(float(test_timeout), 900.0)
    )
    ready, last_health, elapsed = _wait_for_ready_state(
        local_api_url,
        local_api_key,
        timeout_seconds=max(30.0, rebuild_ready_timeout),
    )
    if not ready:
        artifact = _write_waiting_artifact(
            api_base_url=local_api_url,
            api_key=local_api_key,
            timeout_seconds=max(30.0, rebuild_ready_timeout),
            elapsed_seconds=float(elapsed),
            last_health=last_health,
        )
        pytest.fail(
            "REBUILD_WAITING: rebuild was triggered but readiness did not complete within "
            f"{max(30.0, rebuild_ready_timeout)}s. Artifact: {artifact}. "
            "Run optional long-watch test to confirm eventual success."
        )

    # Validate context is clean after rebuild (allow asynchronous completion window).
    passed, _last_validation, elapsed_validation = _wait_for_clean_validation(
        local_api_url,
        local_api_key,
        timeout_seconds=max(30.0, rebuild_ready_timeout),
    )
    if not passed:
        artifact = _write_waiting_artifact(
            api_base_url=local_api_url,
            api_key=local_api_key,
            timeout_seconds=max(30.0, rebuild_ready_timeout),
            elapsed_seconds=float(elapsed_validation),
            last_health=last_health,
        )
        pytest.fail(
            "REBUILD_WAITING: rebuild completed readiness but clean validation did not complete within "
            f"{max(30.0, rebuild_ready_timeout)}s. Artifact: {artifact}. "
            "Run optional long-watch test to confirm eventual success."
        )

    _run_server_control(str(modified_env), "force-stop", "api", env_overrides=control_env)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-37")  # W28E-1806A semantic binding: configuration rebuild trigger coverage


def test_config_change_eventual_success_watch(
    api_base_url,
    api_key,
    test_timeout,
    request,
):
    """
    Optional long-watch retest for environments where rebuild completion can take hours.
    Disabled by default and only runs when explicitly enabled:

    CLOUD_DOG__TEST__IT218_WATCH_ENABLED=true
    Optional tuning:
    - CLOUD_DOG__TEST__IT218_WATCH_TIMEOUT_SECONDS (default: max(test_timeout, 14400))
    - CLOUD_DOG__TEST__IT218_WATCH_POLL_SECONDS (default: 30)
    """
    enabled = str(os.getenv("CLOUD_DOG__TEST__IT218_WATCH_ENABLED", "false")).strip().lower() in ("1", "true", "yes", "on")
    if not enabled:
        pytest.skip("Optional long-watch disabled; set CLOUD_DOG__TEST__IT218_WATCH_ENABLED=true to enable.")

    env_file = _resolve_env_file_option(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("CRITICAL ERROR: --env parameter is REQUIRED.")

    watch_timeout = float(os.getenv("CLOUD_DOG__TEST__IT218_WATCH_TIMEOUT_SECONDS", str(max(float(test_timeout), 14400.0))))
    poll_seconds = float(os.getenv("CLOUD_DOG__TEST__IT218_WATCH_POLL_SECONDS", "30"))
    start = time.time()
    deadline = start + watch_timeout
    last_health = None
    while time.time() < deadline:
        now_elapsed = int(time.time() - start)
        try:
            h = requests.get(f"{api_base_url}/health", headers=_headers(api_key), timeout=15)
            if h.status_code == 200:
                last_health = h.json() or {}
                status = str(last_health.get("status") or "")
                ready = bool(last_health.get("ready"))
                msg = str(last_health.get("message") or "")
                print(f"[IT2.18 WATCH] t={now_elapsed}s status={status} ready={ready} message={msg}")
                if ready and status.lower() == "healthy":
                    val = requests.get(f"{api_base_url}/context/validate", headers=_headers(api_key), timeout=60)
                    assert val.status_code == 200, val.text[:200]
                    result = val.json() or {}
                    v_status = str(result.get("status", "")).upper()
                    errors = int(result.get("counts", {}).get("errors", 0) or 0)
                    warnings = int(result.get("counts", {}).get("warnings", 0) or 0)
                    assert v_status == "PASSED", f"Validation not PASSED after long watch: {v_status}"
                    assert errors == 0 and warnings == 0, f"Validation errors={errors} warnings={warnings}"
                    return
        except Exception as exc:
            print(f"[IT2.18 WATCH] t={now_elapsed}s probe error: {exc}")
        time.sleep(poll_seconds)

    artifact = _write_waiting_artifact(
        api_base_url=api_base_url,
        api_key=api_key,
        timeout_seconds=float(watch_timeout),
        elapsed_seconds=float(time.time() - start),
        last_health=last_health,
    )
    pytest.fail(
        "IT2.18 long-watch timeout reached without healthy+ready completion. "
        f"Artifact: {artifact}"
    )
