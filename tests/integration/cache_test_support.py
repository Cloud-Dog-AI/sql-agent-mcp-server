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

"""Shared helpers for cache integration and performance tests."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.integration.managed_stack_helper import build_control_env, run_server_control, wait_api_ready


def require_granite_env(resolved_env_file: str) -> None:
    """Skip unless the test is running against a granite integration profile."""
    env_name = Path(str(resolved_env_file)).name
    if not env_name.startswith("env-IT-granite"):
        pytest.skip(f"Cache granite tests require --env tests/env-IT-granite* (got {resolved_env_file})")


def build_managed_env(
    *,
    resolved_env_file: str,
    run_root: Path,
    extra_lines: list[str] | None = None,
) -> tuple[Path, Path]:
    """Create a managed env file with isolated cache and log paths."""
    cache_dir = run_root / "cache"
    log_path = run_root / "api.log"
    env_path = run_root / f"{Path(str(resolved_env_file)).name}-managed"
    base_text = Path(str(resolved_env_file)).read_text(encoding="utf-8")
    additions = [
        f"CLOUD_DOG__APP__CACHEFOLDER={cache_dir}",
        f"CLOUD_DOG__CONTEXT__CACHE_DIR={cache_dir}",
        f"CLOUD_DOG__LEARNING__CACHE_DIR={cache_dir}",
        f"CLOUD_DOG__LOG__API_SERVER_LOG={log_path}",
    ]
    if extra_lines:
        additions.extend(extra_lines)
    env_path.write_text(base_text + "\n" + "\n".join(additions) + "\n", encoding="utf-8")
    return env_path, log_path


def start_managed_stack(*, env_path: Path, run_root: Path, api_base_url: str, timeout_s: float) -> dict[str, Any]:
    """Start a managed local stack and wait for API readiness."""
    control_env = build_control_env(pid_subdir=str(run_root / ".pids"))
    stopped = run_server_control(str(env_path), "force-stop-all", control_env=control_env)
    if stopped.returncode != 0:
        pytest.fail(f"force-stop-all failed\nSTDOUT:\n{stopped.stdout}\nSTDERR:\n{stopped.stderr}")

    started = run_server_control(str(env_path), "start-all", control_env=control_env)
    if started.returncode != 0:
        pytest.fail(f"start-all failed\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

    wait_api_ready(api_base_url=str(api_base_url).rstrip("/"), timeout_s=timeout_s)
    return {"control_env": control_env, "env_path": str(env_path)}


def stop_managed_stack(*, env_path: Path, control_env: dict[str, str]) -> None:
    """Stop the managed local stack."""
    run_server_control(str(env_path), "force-stop-all", control_env=control_env)


def cache_stats(client: httpx.Client) -> dict[str, Any]:
    """Return normalized cache stats from the API."""
    response = client.get("/cache/stats")
    assert response.status_code == 200, response.text
    payload = response.json() or {}
    raw = payload.get("stats") if isinstance(payload, dict) else {}
    raw = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(payload.get("enabled", False)),
        "entries": int(raw.get("entries", 0) or 0),
        "hits": int(raw.get("hits", 0) or 0),
        "misses": int(raw.get("misses", 0) or 0),
        "hit_rate": float(raw.get("hit_rate", 0.0) or 0.0),
        "memory_bytes": int(raw.get("memory_bytes", 0) or 0),
    }


def cache_flush(client: httpx.Client) -> None:
    """Flush the cache through the public API."""
    response = client.post("/cache/flush")
    assert response.status_code == 200, response.text


def query_sync(*, client: httpx.Client, question: str, timeout_s: float = 300.0) -> tuple[float, dict[str, Any]]:
    """Run `/query-sync` and return elapsed wall time plus payload."""
    start = time.perf_counter()
    response = client.post(
        "/query-sync",
        json={"question": question, "use_history": False},
        timeout=timeout_s,
    )
    elapsed = time.perf_counter() - start
    assert response.status_code == 200, response.text[:500]
    payload = response.json() or {}
    assert payload.get("success") is True, payload
    assert str(payload.get("status") or "").lower() == "completed", payload
    return elapsed, payload


def query_result_json(*, client: httpx.Client, job_id: str, timeout_s: float = 60.0) -> dict[str, Any]:
    """Return the JSON result payload for a completed job."""
    response = client.get(f"/jobs/{job_id}/result?format=json", timeout=timeout_s)
    assert response.status_code == 200, response.text[:500]
    return response.json() or {}


def stats_delta(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Return delta values for additive cache counters."""
    return {
        "hits": int(after["hits"]) - int(before["hits"]),
        "misses": int(after["misses"]) - int(before["misses"]),
        "entries": int(after["entries"]) - int(before["entries"]),
    }


def phase_duration_seconds(log_path: Path, job_id: str, phase_label: str) -> float | None:
    """Extract a logged phase duration for a specific job."""
    if not log_path.exists():
        return None
    log_text = log_path.read_text(encoding="utf-8", errors="ignore")
    pattern = re.compile(
        rf"\[{re.escape(job_id)}\].*?{re.escape(phase_label)} completed in ([0-9.]+)s",
        re.DOTALL,
    )
    match = pattern.search(log_text)
    if not match:
        return None
    try:
        return float(match.group(1))
    except Exception:
        return None
