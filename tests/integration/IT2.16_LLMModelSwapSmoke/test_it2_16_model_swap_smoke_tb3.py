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
IT2.16 - LLM Model Swap Smoke (TB3) (RULES-aligned)

Goal:
- Validate that a candidate LLM can:
  1) Build/validate context on a fast subset profile (IT27-style),
  2) Produce equivalent TB3 answers to the qwen3:14b baseline on a small smoke set.

Constraints:
- Use real running servers.
- Use server_control.sh for restarts.
- Config driven via --env (no hardcoded URLs/keys/models/ports/timeouts).
- Use API endpoints only (no direct DB/class access).
"""

# Covers: FR-83

from __future__ import annotations

import json
import os
import subprocess
import time
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
import requests

from src.utils.env_loader import parse_env_file_values, resolve_env_files
from tests.conftest import resolve_env_file_path
from tests.llm_smoke_helpers import (
    assert_prompt_is_generic,
    get_context_terms,
    parse_float_value,
    parse_int_value,
    parse_list_value,
    require_config_value,
)
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]



@dataclass(frozen=True)
class _EnvProfile:
    env_file: str
    api_base_url: str
    api_key: str


def _wait_until(deadline_s: float, interval_s: float):
    start = time.time()
    while True:
        yield time.time() - start
        if time.time() - start >= deadline_s:
            break
        time.sleep(interval_s)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _build_isolated_env_profile(
    base_env_file: str,
    tmp_path: Path,
    name: str,
    *,
    fallback_env_file: Optional[str] = None,
    skip_startup_context_build: bool = False,
) -> _EnvProfile:
    kv = _parse_resolved_env_file(str(base_env_file))
    if fallback_env_file:
        fallback_kv = _parse_resolved_env_file(str(fallback_env_file))
        # Preserve only the inherited settings that the isolated env actually
        # needs from the top-level pytest --env file. Pulling in the full IT
        # profile drags unrelated test/language knobs into the subset runtime
        # and changes the intended smoke profile.
        allowed_exact = {
            "CLOUD_DOG__WEB_SERVER__USERNAME",
            "CLOUD_DOG__WEB_SERVER__PASSWORD",
        }
        allowed_prefixes = (
            "CLOUD_DOG__AGENT__MODEL_OVERRIDES__",
        )
        for key, fallback_value in fallback_kv.items():
            if key not in allowed_exact and not any(key.startswith(prefix) for prefix in allowed_prefixes):
                continue
            if not str(kv.get(key) or "").strip():
                fallback_text = str(fallback_value or "").strip()
                if fallback_text:
                    kv[key] = fallback_text
    api_key = str(kv.get("CLOUD_DOG__API_SERVER__API_KEY") or kv.get("CLOUD_DOG__MCP_SERVER__API_KEY") or "12345678")
    port = _find_free_port()
    api_url = f"http://localhost:{port}"
    cache_dir = (tmp_path / f"{name}_cache").resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    server_db_path = (tmp_path / f"{name}_server.db").resolve()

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
    out["CLOUD_DOG__DB__SERVER_DB"] = str(server_db_path)
    out["CLOUD_DOG__DB__SERVER_DB_URI"] = f"sqlite3://{server_db_path}"

    # Use a per-test cache dir so stale subset build markers from previous runs
    # cannot keep readiness stuck in "starting" indefinitely.
    out["CLOUD_DOG__APP__CACHEFOLDER"] = str(cache_dir)
    out["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str(cache_dir)
    out["CLOUD_DOG__LOG__API_SERVER_LOG"] = str((tmp_path / f"{name}_api.log").resolve())

    # IT2.16 validates complete, clean context builds. Force the isolated
    # runtime profile to enable the enrichment pipeline even if the source
    # env file is a lighter-weight local subset profile.
    out["CLOUD_DOG__SKIP_FIELD_ANALYSIS"] = "false"
    out["CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED"] = "true"
    out["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "true"
    out["CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__ENABLED"] = "true"

    if skip_startup_context_build:
        # The equivalence test explicitly calls /context/update and waits for a
        # clean validation result before issuing queries. Skipping the startup
        # build keeps readiness deterministic and avoids burning minutes on a
        # duplicate rebuild before the test's own validation phase.
        out["CLOUD_DOG__CONTEXT__SKIP_ON_STARTUP"] = "true"
        out["CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED"] = "false"
        out["CLOUD_DOG__CONTEXT__AUTO_REFRESH"] = "false"
    else:
        out["CLOUD_DOG__CONTEXT__SKIP_ON_STARTUP"] = "false"
        out["CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED"] = "true"
        out["CLOUD_DOG__CONTEXT__AUTO_REFRESH"] = "true"

    env_path = (tmp_path / f"{name}.env").resolve()
    env_path.write_text("\n".join(f"{k}={v}" for k, v in out.items()) + "\n", encoding="utf-8")
    return _EnvProfile(env_file=str(env_path), api_base_url=api_url.rstrip("/"), api_key=api_key)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _parse_env_file(env_file: str) -> Dict[str, str]:
    """
    Parse KEY=VALUE lines from an env file WITHOUT consulting os.environ.

    This is required for IT2.16 because the pytest process loads its own --env into
    os.environ, and ConfigManager intentionally will not override OS env vars.
    """
    path = Path(env_file)
    if not path.exists():
        raise AssertionError(f"Env file not found: {env_file}")

    out: Dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = raw.partition("=")
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        # Strip inline comments for unquoted values
        if "#" in value and not ((value.startswith("'") and value.endswith("'")) or (value.startswith('"') and value.endswith('"'))):
            value = value.split("#", 1)[0].strip()
        # Unquote
        if len(value) >= 2 and ((value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'"))):
            value = value[1:-1]
        out[key] = value
    return out


def _parse_resolved_env_file(env_file: str) -> Dict[str, str]:
    """
    Resolve LOCAL_DOCKER_SOURCE_ENV chains and merge values in load order.

    This keeps isolated test profiles aligned with the effective runtime config,
    including inherited bootstrap credentials such as web_server.username/password.
    """
    merged: Dict[str, str] = {}
    for candidate in resolve_env_files([str(env_file)]):
        merged.update(parse_env_file_values(candidate))
    return merged


def _clean_subprocess_env() -> Dict[str, str]:
    """
    Build an env for subprocesses that does NOT leak CLOUD_DOG__* vars from pytest.
    """
    env = dict(os.environ)
    for k in list(env.keys()):
        if k.startswith("CLOUD_DOG__"):
            env.pop(k, None)
    # Also avoid accidentally pinning server_control.sh to a default ENV_FILE
    env.pop("ENV_FILE", None)
    return env


def _run_server_control(
    env_file: str,
    action: str,
    *,
    component: str = "api",
    conflict_markers: List[str],
    control_env: Optional[Dict[str, str]] = None,
):
    project_root = _project_root()

    def _run(args: List[str]) -> subprocess.CompletedProcess:
        run_env = _clean_subprocess_env()
        if control_env:
            run_env.update(control_env)
        return subprocess.run(args, cwd=project_root, capture_output=True, text=True, env=run_env)

    r = _run(["./server_control.sh", "--env", str(env_file), action, component])
    if r.returncode == 0:
        return

    combined = f"{r.stdout}\n{r.stderr}".strip()
    print(r.stdout)
    print(r.stderr)

    # server_control can fail to stop if PID files are stale while the port is occupied.
    # In that case, it explicitly suggests `force-stop api` — follow that guidance.
    needs_force = (
        component == "api"
        and action in ("restart", "start")
        and (
            any(s in combined for s in conflict_markers)
            or "process died" in combined.lower()
            or "address already in use" in combined.lower()
            or "bind on address" in combined.lower()
        )
    )
    if needs_force:
        r2 = _run(["./server_control.sh", "--env", str(env_file), "force-stop", "api"])
        if r2.returncode != 0:
            print(r2.stdout)
            print(r2.stderr)
            raise AssertionError(f"server_control.sh failed: action=force-stop component=api env={env_file}")

        r3 = _run(["./server_control.sh", "--env", str(env_file), "start", "api"])
        if r3.returncode != 0:
            print(r3.stdout)
            print(r3.stderr)
            raise AssertionError(f"server_control.sh failed: action=start component=api env={env_file}")
        return

    raise AssertionError(f"server_control.sh failed: action={action} component={component} env={env_file}")


def _load_profile(env_file: str) -> _EnvProfile:
    kv = _parse_env_file(str(env_file))
    api_base_url = kv.get("CLOUD_DOG__API_SERVER__URL")
    api_key = kv.get("CLOUD_DOG__API_SERVER__API_KEY")
    if not api_base_url:
        raise AssertionError(f"api_server.url not configured for env={env_file}")
    if not api_key:
        raise AssertionError(f"api_server.api_key not configured for env={env_file}")
    return _EnvProfile(env_file=str(env_file), api_base_url=str(api_base_url).rstrip("/"), api_key=str(api_key))


def _progress(message: str):
    print(f"[IT2.16] {message}", flush=True)


def _wait_ready(profile: _EnvProfile, *, timeout_s: float, request_timeout_s: float, poll_interval_s: float):
    headers = {"X-API-Key": profile.api_key}
    last = None
    next_log_at = 0.0
    for _elapsed in _wait_until(deadline_s=timeout_s, interval_s=poll_interval_s):
        try:
            r = requests.get(f"{profile.api_base_url}/health", headers=headers, timeout=request_timeout_s)
            last = (r.status_code, (r.text or "")[:200])
            if _elapsed >= next_log_at:
                _progress(f"wait_ready elapsed={_elapsed:.0f}s status={r.status_code}")
                next_log_at = _elapsed + max(15.0, float(poll_interval_s) * 5.0)
            if r.status_code != 200:
                continue
            body = r.json() or {}
            if body.get("ready") is True:
                _progress(f"wait_ready complete elapsed={_elapsed:.0f}s")
                return
        except Exception as e:
            last = ("EXC", str(e)[:200])
            if _elapsed >= next_log_at:
                _progress(f"wait_ready elapsed={_elapsed:.0f}s exception={str(e)[:120]}")
                next_log_at = _elapsed + max(15.0, float(poll_interval_s) * 5.0)
    raise AssertionError(f"API did not become ready within timeout (last={last})")


def _ensure_validation_clean(profile: _EnvProfile, *, timeout_s: float, request_timeout_s: float, poll_interval_s: float):
    headers = {"X-API-Key": profile.api_key}

    # First probe
    r = requests.get(f"{profile.api_base_url}/context/validate", headers=headers, timeout=request_timeout_s)
    assert r.status_code == 200, r.text[:200]
    v = r.json() or {}

    status = str(v.get("status") or "").upper()
    errors = int((v.get("counts") or {}).get("errors") or 0)
    warnings = int((v.get("counts") or {}).get("warnings") or 0)

    if status == "PASSED" and errors == 0 and warnings == 0:
        _progress("validation already clean")
        return v

    # Trigger a clean rebuild and wait until clean.
    # /context/update is synchronous for full rebuilds; allow a long request timeout.
    trigger_timeout_s = max(float(request_timeout_s), float(timeout_s))
    trigger_note = "not-triggered"
    try:
        rebuild = requests.post(
            f"{profile.api_base_url}/context/update?full_update=true",
            headers=headers,
            timeout=trigger_timeout_s,
        )
        if rebuild.status_code == 504:
            rebuild_body = rebuild.json() or {}
            error_code = str(((rebuild_body.get("error") or {}).get("code") or "")).upper()
            assert error_code == "TIMEOUT", rebuild.text[:200]
            trigger_note = f"trigger-server-timeout-status={rebuild.status_code}"
            _progress(f"validation rebuild trigger timed out on server ({trigger_note})")
        else:
            assert rebuild.status_code in (200, 202), rebuild.text[:200]
            trigger_note = f"trigger-status={rebuild.status_code}"
            _progress(f"validation rebuild trigger accepted ({trigger_note})")
    except requests.exceptions.ReadTimeout:
        # Accept timeout here and continue polling. The server may still be rebuilding.
        trigger_note = f"trigger-read-timeout>{trigger_timeout_s}s"
        _progress(f"validation rebuild trigger timed out ({trigger_note})")

    last = None
    next_log_at = 0.0
    for _elapsed in _wait_until(deadline_s=timeout_s, interval_s=poll_interval_s):
        build_phase = None
        build_total = None
        build_current = None
        try:
            bs = requests.get(
                f"{profile.api_base_url}/context/build_status",
                headers=headers,
                timeout=request_timeout_s,
            )
            if bs.status_code == 200:
                b = bs.json() or {}
                p = b.get("context_progress") or {}
                build_phase = str(p.get("phase") or "")
                build_total = int(p.get("total_tables") or 0)
                build_current = int(p.get("current_table") or 0)
        except Exception:
            pass

        r2 = requests.get(f"{profile.api_base_url}/context/validate", headers=headers, timeout=request_timeout_s)
        assert r2.status_code == 200, r2.text[:200]
        v2 = r2.json() or {}
        status2 = str(v2.get("status") or "").upper()
        errors2 = int((v2.get("counts") or {}).get("errors") or 0)
        warnings2 = int((v2.get("counts") or {}).get("warnings") or 0)
        last = {
            "validation_status": status2,
            "errors": errors2,
            "warnings": warnings2,
            "build_phase": build_phase,
            "build_total_tables": build_total,
            "build_current_table": build_current,
            "trigger": trigger_note,
        }
        if _elapsed >= next_log_at:
            _progress(
                f"wait_validation elapsed={_elapsed:.0f}s status={status2} "
                f"errors={errors2} warnings={warnings2} "
                f"phase={build_phase or 'n/a'} table={build_current or 0}/{build_total or 0}"
            )
            next_log_at = _elapsed + max(15.0, float(poll_interval_s) * 5.0)
        if status2 == "PASSED" and errors2 == 0 and warnings2 == 0:
            _progress(f"validation clean elapsed={_elapsed:.0f}s")
            return v2

    raise AssertionError(f"Validation did not become clean within timeout (last={last})")


def _wait_job_completed(profile: _EnvProfile, job_id: str, *, timeout_s: float, poll_interval_s: float, request_timeout_s: float) -> Dict[str, Any]:
    headers = {"X-API-Key": profile.api_key}
    last = None
    next_log_at = 0.0
    for _elapsed in _wait_until(deadline_s=timeout_s, interval_s=poll_interval_s):
        r = requests.get(f"{profile.api_base_url}/jobs/{job_id}", headers=headers, timeout=request_timeout_s)
        assert r.status_code == 200, r.text[:200]
        job = r.json() or {}
        status = str(job.get("status") or "").lower()
        last = status
        if _elapsed >= next_log_at:
            _progress(f"wait_job job_id={job_id} elapsed={_elapsed:.0f}s status={status}")
            next_log_at = _elapsed + max(10.0, float(poll_interval_s) * 5.0)
        if status in ("completed", "failed", "stopped", "cancelled"):
            _progress(f"wait_job complete job_id={job_id} status={status} elapsed={_elapsed:.0f}s")
            return job
    raise AssertionError(f"Timed out waiting for job completion: {job_id} (last={last})")
def _classify_failure(job: Dict[str, Any] | None, parse_error: str | None = None) -> str:
    if parse_error:
        t = str(parse_error).lower()
    else:
        t = str((job or {}).get("error") or (job or {}).get("answer") or (job or {}).get("result") or "").lower()

    if "discovery json extraction failed" in t:
        return "discovery_json_extraction_failed"
    if "cannot answer" in t or "cannot_answer" in t:
        return "cannot_answer"
    if "timeout" in t:
        return "timeout"
    if "read timed out" in t:
        return "read_timeout"
    if "empty response" in t:
        return "empty_response"
    if "format=json" in t or "json" in t:
        return "json_parse_or_format_error"
    return "query_failed"


def _run_query_and_get_outcome(
    profile: _EnvProfile,
    question: str,
    *,
    timeout_s: float,
    poll_interval_s: float,
    request_timeout_s: float,
    result_timeout_s: float,
    max_attempts: int = 2,
) -> Dict[str, Any]:
    headers = {"X-API-Key": profile.api_key, "Content-Type": "application/json"}
    last_job: Dict[str, Any] | None = None
    last_parse_error: str | None = None

    for attempt in range(1, max(int(max_attempts), 1) + 1):
        submit = requests.post(
            f"{profile.api_base_url}/query",
            headers=headers,
            json={"question": question, "use_history": False},
            timeout=request_timeout_s,
        )
        assert submit.status_code in (200, 201), submit.text[:200]
        body = submit.json() or {}
        job_id = body.get("job_id")
        assert isinstance(job_id, str) and job_id.startswith("JOB-"), body

        job = _wait_job_completed(
            profile,
            job_id=job_id,
            timeout_s=timeout_s,
            poll_interval_s=poll_interval_s,
            request_timeout_s=request_timeout_s,
        )
        last_job = job
        if str(job.get("status") or "").lower() != "completed":
            if attempt < max_attempts:
                continue
            break

        fmt = requests.get(
            f"{profile.api_base_url}/jobs/{job_id}/result?format=json",
            headers={"X-API-Key": profile.api_key},
            timeout=result_timeout_s,
        )
        assert fmt.status_code == 200, fmt.text[:200]
        payload = fmt.json() or {}
        text = str(payload.get("result") or "")
        try:
            data = json.loads(text)
            if isinstance(data, list) and data and isinstance(data[0], dict):
                return {
                    "ok": True,
                    "rows": data,
                }
            last_parse_error = f"format=json payload not list[dict]: {text[:200]}"
        except Exception as e:
            last_parse_error = f"format=json parse failed: {e}"

        if attempt < max_attempts:
            continue

    return {
        "ok": False,
        "failure_class": _classify_failure(last_job, last_parse_error),
        "failure_detail": str(last_parse_error or last_job or "")[:500],
        "job": last_job,
    }


def _normalise_rows(
    rows: List[Dict[str, Any]],
    *,
    precision: int,
    mode: str,
    max_values: int,
) -> List[Dict[str, str]]:
    def norm_value(v: Any) -> str:
        if v is None:
            return ""
        # normalise floats across models/formatters
        try:
            if isinstance(v, (int, float)):
                return str(round(float(v), int(precision)))
            s = str(v).strip()
            # attempt numeric normalisation for numeric-looking strings
            if s and any(ch.isdigit() for ch in s):
                try:
                    f = float(s)
                    return str(round(f, int(precision)))
                except Exception:
                    return s
            return s
        except Exception:
            return str(v).strip()

    def _extract_label_numeric(r: Dict[str, Any]) -> Dict[str, str]:
        label = ""
        numeric = ""
        for v in r.values():
            n = norm_value(v)
            if not n:
                continue
            # numeric detection
            try:
                float(n)
                if not numeric:
                    numeric = n
                continue
            except Exception:
                pass
            if not label:
                label = n
        return {"label": label, "numeric_value": numeric}

    def _extract_values(r: Dict[str, Any]) -> Dict[str, str]:
        values = [norm_value(v) for v in r.values() if norm_value(v)]
        values.sort()
        if max_values > 0:
            values = values[: int(max_values)]
        return {str(i): v for i, v in enumerate(values)}

    out: List[Dict[str, str]] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        if mode == "label_numeric":
            out.append(_extract_label_numeric(r))
        else:
            out.append(_extract_values(r))

    # Stable ordering for comparison.
    out.sort(key=lambda d: json.dumps(d, sort_keys=True))
    return out


def _read_validation_summary(profile: _EnvProfile, *, request_timeout_s: float) -> Dict[str, Any]:
    response = requests.get(
        f"{profile.api_base_url}/context/validate",
        headers={"X-API-Key": profile.api_key},
        timeout=request_timeout_s,
    )
    assert response.status_code == 200, response.text[:200]
    return response.json() or {}
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-83")  # W28E-1806A semantic binding: archived probe semantic binding


def test_it2_16_subset_context_build_and_validation(pytestconfig, test_config, test_timeout, tmp_path):
    # Candidate full env file passed to pytest (required by RULES.md)
    candidate_full_env = resolve_env_file_path(pytestconfig.getoption("--env"))
    assert candidate_full_env, "CRITICAL ERROR: --env parameter is REQUIRED"

    cand_kv = _parse_env_file(candidate_full_env)
    subset_env = cand_kv.get("CLOUD_DOG__TEST__SUBSET_ENV_FILE")
    assert subset_env, "CRITICAL ERROR: CLOUD_DOG__TEST__SUBSET_ENV_FILE must be configured in --env file"

    profile = _build_isolated_env_profile(
        str(subset_env),
        tmp_path,
        "it216_subset",
        fallback_env_file=str(candidate_full_env),
    )
    subset_kv = _parse_env_file(str(subset_env))
    timeout_s_raw = subset_kv.get("CLOUD_DOG__TEST__TIMEOUT") or cand_kv.get("CLOUD_DOG__TEST__TIMEOUT")
    assert timeout_s_raw, "CRITICAL ERROR: CLOUD_DOG__TEST__TIMEOUT must be configured in env file"
    timeout_s = float(timeout_s_raw)

    request_timeout_s = parse_float_value(
        require_config_value(test_config, "test.llm.equivalence.request_timeout"),
        "test.llm.equivalence.request_timeout",
    )
    poll_interval_s = parse_float_value(
        require_config_value(test_config, "test.llm.equivalence.poll_interval"),
        "test.llm.equivalence.poll_interval",
    )
    conflict_markers = parse_list_value(
        require_config_value(test_config, "test.llm.equivalence.server_control_conflict_markers"),
        "test.llm.equivalence.server_control_conflict_markers",
    )
    control_env = {
        "CLOUD_DOG_SERVER_PID_DIR": str((tmp_path / ".pids").resolve()),
        "INITIAL_WAIT": "1",
        "API_MAX_WAIT": "90",
        "MAX_WAIT": "90",
    }

    try:
        # Restart under subset env and wait ready
        _run_server_control(
            profile.env_file,
            action="restart",
            component="api",
            conflict_markers=conflict_markers,
            control_env=control_env,
        )
        _wait_ready(profile, timeout_s=timeout_s, request_timeout_s=request_timeout_s, poll_interval_s=poll_interval_s)

        # Context must validate cleanly (trigger rebuild if needed)
        v = _ensure_validation_clean(
            profile,
            timeout_s=timeout_s,
            request_timeout_s=request_timeout_s,
            poll_interval_s=poll_interval_s,
        )
        assert str(v.get("status") or "").upper() == "PASSED"
        assert int((v.get("counts") or {}).get("errors") or 0) == 0
        assert int((v.get("counts") or {}).get("warnings") or 0) == 0

        # Optional: verify subset expected table count if configured (read from subset env profile).
        expected_tables = subset_kv.get("CLOUD_DOG__TEST__EXPECTED_TABLE_COUNT")
        if expected_tables is not None:
            ctx = requests.get(
                f"{profile.api_base_url}/context/full",
                headers={"X-API-Key": profile.api_key},
                timeout=request_timeout_s,
            )
            assert ctx.status_code == 200, ctx.text[:200]
            table_count = int((ctx.json() or {}).get("table_count") or 0)
            assert table_count == int(expected_tables), f"Expected table_count={expected_tables}, got={table_count}"
    finally:
        try:
            _run_server_control(
                profile.env_file,
                action="force-stop",
                component="api",
                conflict_markers=conflict_markers,
                control_env=control_env,
            )
        except Exception:
            pass
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-83")  # W28E-1806A semantic binding: archived probe semantic binding


def test_it2_16_tb3_smoke_equivalence_vs_qwen_baseline(pytestconfig, test_config, test_timeout, tmp_path):
    # Candidate env file passed to pytest (required by RULES.md)
    candidate_env = resolve_env_file_path(pytestconfig.getoption("--env"))
    assert candidate_env, "CRITICAL ERROR: --env parameter is REQUIRED"

    cand_kv = _parse_env_file(candidate_env)
    baseline_env = cand_kv.get("CLOUD_DOG__TEST__BASELINE_ENV_FILE")
    assert baseline_env, "CRITICAL ERROR: CLOUD_DOG__TEST__BASELINE_ENV_FILE must be configured in --env file"

    candidate_runtime_env = cand_kv.get("CLOUD_DOG__TEST__CANDIDATE_ENV_FILE") or candidate_env
    baseline = _build_isolated_env_profile(
        str(baseline_env),
        tmp_path,
        "it216_baseline",
        fallback_env_file=str(candidate_env),
        skip_startup_context_build=True,
    )
    candidate = _build_isolated_env_profile(
        str(candidate_runtime_env),
        tmp_path,
        "it216_candidate",
        fallback_env_file=str(candidate_env),
        skip_startup_context_build=True,
    )

    timeout_s_raw = cand_kv.get("CLOUD_DOG__TEST__TIMEOUT")
    assert timeout_s_raw, "CRITICAL ERROR: CLOUD_DOG__TEST__TIMEOUT must be configured in --env file"
    timeout_s = float(timeout_s_raw)

    request_timeout_s = parse_float_value(
        require_config_value(test_config, "test.llm.equivalence.request_timeout"),
        "test.llm.equivalence.request_timeout",
    )
    poll_interval_s = parse_float_value(
        require_config_value(test_config, "test.llm.equivalence.poll_interval"),
        "test.llm.equivalence.poll_interval",
    )
    result_timeout_s = parse_float_value(
        require_config_value(test_config, "test.llm.equivalence.result_timeout"),
        "test.llm.equivalence.result_timeout",
    )
    context_timeout_s = parse_float_value(
        require_config_value(test_config, "test.llm.equivalence.context_timeout"),
        "test.llm.equivalence.context_timeout",
    )
    prompt_term_min_length = parse_int_value(
        require_config_value(test_config, "test.llm.equivalence.prompt_term_min_length"),
        "test.llm.equivalence.prompt_term_min_length",
    )
    conflict_markers = parse_list_value(
        require_config_value(test_config, "test.llm.equivalence.server_control_conflict_markers"),
        "test.llm.equivalence.server_control_conflict_markers",
    )
    precision = parse_int_value(
        require_config_value(test_config, "test.llm.equivalence.numeric_precision"),
        "test.llm.equivalence.numeric_precision",
    )
    value_mode = str(
        require_config_value(test_config, "test.llm.equivalence.row_value_mode")
    ).strip()
    max_values = parse_int_value(
        require_config_value(test_config, "test.llm.equivalence.max_values"),
        "test.llm.equivalence.max_values",
    )
    query_attempts_raw = test_config.get("test.llm.equivalence.query_attempts")
    query_attempts = int(query_attempts_raw) if query_attempts_raw is not None else 2
    queries = parse_list_value(
        require_config_value(test_config, "test.llm.equivalence.questions"),
        "test.llm.equivalence.questions",
    )

    control_env = {
        "CLOUD_DOG_SERVER_PID_DIR": str((tmp_path / ".pids").resolve()),
        "INITIAL_WAIT": "1",
        "API_MAX_WAIT": "120",
        "MAX_WAIT": "120",
    }

    try:
        # Run baseline first
        _run_server_control(
            baseline.env_file,
            action="restart",
            component="api",
            conflict_markers=conflict_markers,
            control_env=control_env,
        )
        _wait_ready(baseline, timeout_s=timeout_s, request_timeout_s=request_timeout_s, poll_interval_s=poll_interval_s)
        baseline_validation = _read_validation_summary(
            baseline,
            request_timeout_s=request_timeout_s,
        )
        _progress(
            "baseline validation status="
            f"{baseline_validation.get('status')} "
            f"errors={((baseline_validation.get('counts') or {}).get('errors') or 0)} "
            f"warnings={((baseline_validation.get('counts') or {}).get('warnings') or 0)}"
        )
        baseline_terms = get_context_terms(baseline.api_base_url, baseline.api_key, timeout=context_timeout_s)
        baseline_results: Dict[str, Dict[str, Any]] = {}
        for q in queries:
            assert_prompt_is_generic(q, context_terms=baseline_terms, min_term_length=prompt_term_min_length)
            baseline_results[q] = _run_query_and_get_outcome(
                baseline,
                question=q,
                timeout_s=timeout_s,
                poll_interval_s=poll_interval_s,
                request_timeout_s=request_timeout_s,
                result_timeout_s=result_timeout_s,
                max_attempts=query_attempts,
            )

        # Run candidate and compare results (project to baseline keys; allow extra columns in candidate)
        _run_server_control(
            candidate.env_file,
            action="restart",
            component="api",
            conflict_markers=conflict_markers,
            control_env=control_env,
        )
        _wait_ready(candidate, timeout_s=timeout_s, request_timeout_s=request_timeout_s, poll_interval_s=poll_interval_s)
        candidate_validation = _read_validation_summary(
            candidate,
            request_timeout_s=request_timeout_s,
        )
        _progress(
            "candidate validation status="
            f"{candidate_validation.get('status')} "
            f"errors={((candidate_validation.get('counts') or {}).get('errors') or 0)} "
            f"warnings={((candidate_validation.get('counts') or {}).get('warnings') or 0)}"
        )
        candidate_terms = get_context_terms(candidate.api_base_url, candidate.api_key, timeout=context_timeout_s)

        for q in queries:
            base_outcome = baseline_results[q]

            assert_prompt_is_generic(q, context_terms=candidate_terms, min_term_length=prompt_term_min_length)
            cand_outcome = _run_query_and_get_outcome(
                candidate,
                question=q,
                timeout_s=timeout_s,
                poll_interval_s=poll_interval_s,
                request_timeout_s=request_timeout_s,
                result_timeout_s=result_timeout_s,
                max_attempts=query_attempts,
            )

            if base_outcome.get("ok"):
                assert cand_outcome.get("ok"), (
                    f"Candidate failed while baseline succeeded for query={q!r}. "
                    f"candidate_failure={cand_outcome}"
                )

                base_rows = base_outcome.get("rows") or []
                cand_rows = cand_outcome.get("rows") or []
                base_norm = _normalise_rows(
                    base_rows,
                    precision=precision,
                    mode=value_mode,
                    max_values=max_values,
                )
                cand_norm = _normalise_rows(
                    cand_rows,
                    precision=precision,
                    mode=value_mode,
                    max_values=max_values,
                )

                assert cand_norm == base_norm, (
                    f"Candidate result mismatch vs baseline for query={q!r}. "
                    f"baseline_rows={len(base_norm)} candidate_rows={len(cand_norm)} "
                    f"value_mode={value_mode} max_values={max_values}"
                )
            else:
                assert not cand_outcome.get("ok"), (
                    f"Candidate succeeded while baseline failed for query={q!r}. "
                    f"baseline_failure={base_outcome} candidate_rows={len(cand_outcome.get('rows') or [])}"
                )
                assert cand_outcome.get("failure_class") == base_outcome.get("failure_class"), (
                    f"Candidate failure class mismatch for query={q!r}. "
                    f"baseline={base_outcome.get('failure_class')} candidate={cand_outcome.get('failure_class')} "
                    f"baseline_detail={base_outcome.get('failure_detail')} candidate_detail={cand_outcome.get('failure_detail')}"
                )
    finally:
        for profile in (candidate, baseline):
            try:
                _run_server_control(
                    profile.env_file,
                    action="force-stop",
                    component="api",
                    conflict_markers=conflict_markers,
                    control_env=control_env,
                )
            except Exception:
                pass
