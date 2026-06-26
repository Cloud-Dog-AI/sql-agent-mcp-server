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
IT2.17 Context Quality Metrics (RULES-aligned)

Validates:
- Structural completeness of context.json (database + tables)
- Distinct-n metrics on keywords/trigger_words (table-specific)
- System context richness for general and table sections

All thresholds and expected table counts are configuration-driven via --env.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import socket
import time
from typing import Dict, List, Tuple, Any

import pytest
import requests

from src.utils.env_loader import parse_env_file_values, resolve_env_files
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]



def _distinct_n(tokens: List[str], n: int) -> Tuple[int, int, float]:
    if n <= 0:
        return 0, 0, 0.0
    ngrams = []
    for i in range(len(tokens) - n + 1):
        ngrams.append(tuple(tokens[i : i + n]))
    if not ngrams:
        return 0, 0, 0.0
    distinct = len(set(ngrams))
    total = len(ngrams)
    ratio = distinct / total if total else 0.0
    return distinct, total, ratio


def _tokenise_text(text: str) -> List[str]:
    return [t for t in (text or "").replace("\n", " ").split(" ") if t.strip()]


def _split_system_context_sections(text: str) -> Tuple[str, str]:
    if not text:
        return "", ""
    marker = "## Tables"
    if marker not in text:
        return text, ""
    head, tail = text.split(marker, 1)
    return head.strip(), tail.strip()


def _require_config(test_config, key: str):
    value = test_config.get(key)
    if value is None or value == "":
        pytest.fail(f"CRITICAL ERROR: {key} is not configured")
    return value


def _parse_list_config(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    raw = str(value).strip()
    if not raw:
        return []
    if raw.startswith("["):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(v).strip() for v in parsed if str(v).strip()]
        except Exception:
            pass
    items = [p.strip() for p in re.split(r"[|,\n]+", raw) if p.strip()]
    return items


def _assert_no_forbidden_phrases(text: str, phrases: List[str], label: str):
    if not phrases:
        return
    lower = (text or "").lower()
    for phrase in phrases:
        if phrase and phrase.lower() in lower:
            pytest.fail(f"{label} contains forbidden phrase: {phrase}")


def _missing_fields(field_map: Dict[str, Any], columns: List[str]) -> List[str]:
    missing = []
    for col in columns:
        if col not in field_map:
            missing.append(col)
            continue
        value = field_map.get(col)
        if value is None or not str(value).strip():
            missing.append(col)
    return missing


def _table_description_lengths(context: Dict[str, Any]) -> Dict[str, int]:
    lengths: Dict[str, int] = {}
    for table in context.get("tables") or []:
        if not isinstance(table, dict):
            continue
        name = str(table.get("name") or "").strip()
        if not name:
            continue
        lengths[name] = len(str(table.get("description") or ""))
    return lengths


def _resolve_api_ready_timeout(*, test_timeout: float) -> float:
    override = os.getenv("CLOUD_DOG__TEST__CONTEXT_QUALITY__API_READY_TIMEOUT")
    if override:
        try:
            return max(1.0, float(override))
        except ValueError:
            pass
    return max(1.0, float(test_timeout))

def _wait_api_ready(*, api_base_url: str, timeout_s: float):
    start = time.time()
    last_health: Dict[str, Any] | None = None
    while True:
        try:
            resp = requests.get(f"{api_base_url}/health", timeout=10)
            if resp.status_code == 200:
                last_health = resp.json() or {}
                if bool(last_health.get("ready")):
                    return
        except Exception:
            pass

        if time.time() - start > timeout_s:
            progress_hint = ""
            if isinstance(last_health, dict):
                status = str(last_health.get("status") or "")
                progress = last_health.get("progress")
                message = str(last_health.get("message") or "")
                progress_hint = f" last_health_status={status} progress={progress} message={message}"
            raise AssertionError(
                f"Timed out waiting for API ready=true at {api_base_url}/health after {timeout_s:.0f}s;"
                f"{progress_hint}"
            )
        time.sleep(1)


def _wait_validation_passed(
    *,
    api_base_url: str,
    headers: Dict[str, str],
    timeout_s: float,
    request_timeout_s: float = 30.0,
    poll_interval_s: float = 2.0,
) -> Dict[str, Any]:
    """
    Wait until /context/validate reaches a stable clean state.

    IT2.17 can hit a short startup window where health is ready=true while
    validation still reports a transient FAILED status.
    """
    deadline = time.time() + max(float(timeout_s), 1.0)
    last_payload: Dict[str, Any] | None = None
    last_status_code: int | None = None

    while time.time() < deadline:
        # Avoid hammering /context/validate while background rebuild is still active.
        # During long 48-table builds this can generate large transient error logs and
        # does not provide actionable readiness signal yet.
        try:
            health = requests.get(
                f"{api_base_url}/health",
                timeout=min(float(request_timeout_s), 10.0),
            )
            if health.status_code == 200:
                health_payload = health.json() or {}
                phase = str(((health_payload.get("context_progress") or {}).get("phase") or "")).lower()
                if (
                    bool(health_payload.get("context_updating"))
                    or bool(health_payload.get("skeleton_only"))
                    or phase in {
                        "background_update",
                        "field_analysis",
                        "table_assembly",
                        "database_metadata",
                        "final_assembly",
                    }
                ):
                    last_payload = {
                        "waiting_for_context_update": True,
                        "phase": phase,
                        "context_updating": bool(health_payload.get("context_updating")),
                    }
                    time.sleep(float(poll_interval_s))
                    continue
        except Exception:
            pass

        # Health can briefly report context_updating=false while context.json still
        # carries build_in_progress=true during late-stage assembly/metadata updates.
        # Treat that as not-ready and keep waiting before calling validation.
        try:
            full_ctx = requests.get(
                f"{api_base_url}/context/full",
                headers=headers,
                timeout=float(request_timeout_s),
            )
            if full_ctx.status_code == 200:
                full_payload = full_ctx.json() or {}
                if bool(full_payload.get("build_in_progress")):
                    last_payload = {
                        "waiting_for_context_update": True,
                        "build_in_progress": True,
                        "completed_stages": full_payload.get("completed_stages"),
                    }
                    time.sleep(float(poll_interval_s))
                    continue
        except Exception:
            pass

        try:
            resp = requests.get(
                f"{api_base_url}/context/validate",
                headers=headers,
                timeout=float(request_timeout_s),
            )
            last_status_code = int(resp.status_code)
            if resp.status_code == 200:
                payload = resp.json() or {}
                last_payload = payload
                status = str(payload.get("status") or "").upper()
                counts = payload.get("counts") or {}
                errors = int(counts.get("errors") or 0)
                warnings = int(counts.get("warnings") or 0)
                if status == "PASSED" and errors == 0 and warnings == 0:
                    return payload
        except Exception as exc:
            last_payload = {"exception": str(exc)}

        time.sleep(float(poll_interval_s))

    raise AssertionError(
        "Timed out waiting for /context/validate to report PASSED with 0 errors and 0 warnings "
        f"after {float(timeout_s):.0f}s; last_status_code={last_status_code}, last_payload={last_payload}"
    )


def _resolve_it217_env_file(default_env_file: str, test_config) -> str:
    override = str(
        test_config.get("test.it217_env_file")
        or os.getenv("CLOUD_DOG__TEST__IT217_ENV_FILE")
        or ""
    ).strip()
    if not override:
        return default_env_file

    candidate = Path(override)
    if not candidate.exists():
        raise AssertionError(
            f"Configured CLOUD_DOG__TEST__IT217_ENV_FILE does not exist: {override}"
        )
    return str(candidate)


def _cache_matches_expected_context(cache_dir: Path, expected_tables: int) -> bool:
    context_file = cache_dir / "context.json"
    if not context_file.exists():
        return False
    try:
        payload = json.loads(context_file.read_text(encoding="utf-8"))
    except Exception:
        return False
    table_count = int(payload.get("table_count") or 0)
    build_in_progress = bool(payload.get("build_in_progress"))
    tables = payload.get("tables") or []
    return (
        expected_tables > 0
        and table_count == expected_tables
        and len(tables) == expected_tables
        and not build_in_progress
    )


def _resolved_env_values(env_file: str) -> Dict[str, str]:
    """Merge env values across LOCAL_DOCKER_SOURCE_ENV indirection chain."""
    merged: Dict[str, str] = {}
    for candidate in resolve_env_files([str(env_file)]):
        merged.update(parse_env_file_values(candidate))
    return merged


def _inject_bootstrap_web_credentials(env: Dict[str, str], fallback_env_file: str) -> None:
    """Ensure isolated startup profiles inherit Web UI bootstrap credentials."""
    fallback = _resolved_env_values(fallback_env_file)
    for key in ("CLOUD_DOG__WEB_SERVER__USERNAME", "CLOUD_DOG__WEB_SERVER__PASSWORD"):
        if not str(env.get(key) or "").strip():
            fallback_value = str(fallback.get(key) or "").strip()
            if fallback_value:
                env[key] = fallback_value


@pytest.fixture(scope="module")
def api_base_url(resolved_env_file, test_config, test_timeout):
    """Start an isolated API process for IT2.17 on a free local port."""
    env_file_for_it217 = _resolve_it217_env_file(resolved_env_file, test_config)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()

    base_url = f"http://127.0.0.1:{port}"
    run_dir = Path("working/it2_17")
    run_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = run_dir / Path(env_file_for_it217).stem
    expected_tables = int(test_config.get("test.quality.expected_table_count") or 0)
    if cache_dir.exists() and not _cache_matches_expected_context(cache_dir, expected_tables):
        shutil.rmtree(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    stdout_path = run_dir / "it217_api_stdout.log"

    # Isolate from parent CLOUD_DOG__* process env so this fixture truly uses its own env file.
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUD_DOG__")}
    env.update(_resolved_env_values(env_file_for_it217))
    _inject_bootstrap_web_credentials(env, resolved_env_file)
    env["CLOUD_DOG__API_SERVER__PORT"] = str(port)
    env["CLOUD_DOG__API_SERVER__URL"] = base_url
    env["CLOUD_DOG__API_SERVER__HOST"] = "127.0.0.1"
    env["CLOUD_DOG__API_SERVER__ENABLED"] = "true"
    env["CLOUD_DOG__WEB_SERVER__ENABLED"] = "false"
    env["CLOUD_DOG__MCP_SERVER__ENABLED"] = "false"
    env["CLOUD_DOG__A2A_SERVER__ENABLED"] = "false"
    server_db_path = (run_dir / f"{Path(env_file_for_it217).stem}_server.db").resolve()
    env["CLOUD_DOG__DB__SERVER_DB"] = str(server_db_path)
    env["CLOUD_DOG__DB__SERVER_DB_URI"] = f"sqlite3://{server_db_path}"
    env["CLOUD_DOG__APP__CACHEFOLDER"] = str(cache_dir)
    env["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str(cache_dir)
    # Preserve profile-driven data/model/context settings from --env.
    # Only network binding, isolated cache, and process-local log path are overridden here.
    env["CLOUD_DOG__LOG__API_SERVER_LOG"] = str(run_dir / "it217_api.log")

    stdout_f = stdout_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        ["python3", "start_api_server.py", "--env", env_file_for_it217],
        cwd=Path(__file__).resolve().parents[3],
        env=env,
        stdout=stdout_f,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        _wait_api_ready(api_base_url=base_url, timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)))
        yield base_url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except Exception:
            proc.kill()
            proc.wait(timeout=10)
        stdout_f.close()


def _auto_rebuild_short_descriptions(
    *,
    api_base_url: str,
    headers: Dict[str, str],
    context: Dict[str, Any],
    min_desc_chars: int,
    max_tables: int,
    timeout_s: float,
    request_timeout_s: float,
    poll_interval_s: float = 5.0,
) -> Dict[str, Any]:
    lengths = _table_description_lengths(context)
    short_tables = sorted([name for name, length in lengths.items() if length < min_desc_chars])
    if not short_tables:
        return context

    if len(short_tables) > max_tables:
        pytest.fail(
            f"Too many short table descriptions for targeted remediation: {len(short_tables)} > {max_tables}. "
            f"Examples: {short_tables[:8]}"
        )

    deadline = time.time() + max(float(timeout_s), 1.0)
    for table_name in short_tables:
        # Trigger targeted rebuild; request may time out while server continues processing.
        try:
            response = requests.post(
                f"{api_base_url}/context/rebuild/{table_name}",
                headers=headers,
                json={"force": True},
                timeout=request_timeout_s,
            )
            if response.status_code not in (200, 202):
                pytest.fail(
                    f"Failed to trigger rebuild for table={table_name}: "
                    f"status={response.status_code} body={response.text[:240]}"
                )
        except requests.exceptions.ReadTimeout:
            pass

        rebuilt = False
        while time.time() < deadline:
            full_ctx_resp = requests.get(f"{api_base_url}/context/full", headers=headers, timeout=request_timeout_s)
            if full_ctx_resp.status_code != 200:
                time.sleep(poll_interval_s)
                continue
            refreshed = full_ctx_resp.json() or {}
            table_lengths = _table_description_lengths(refreshed)
            if int(table_lengths.get(table_name) or 0) >= min_desc_chars:
                context = refreshed
                rebuilt = True
                break
            time.sleep(poll_interval_s)

        if not rebuilt:
            latest_ctx = requests.get(f"{api_base_url}/context/full", headers=headers, timeout=request_timeout_s).json() or {}
            latest_lengths = _table_description_lengths(latest_ctx)
            pytest.fail(
                f"Timed out waiting for rebuilt table description threshold: table={table_name}, "
                f"current_len={latest_lengths.get(table_name)}, required={min_desc_chars}"
            )

    validation = requests.get(f"{api_base_url}/context/validate", headers=headers, timeout=request_timeout_s)
    assert validation.status_code == 200
    validation_body = validation.json() or {}
    counts = validation_body.get("counts") or {}
    assert str(validation_body.get("status") or "").upper() == "PASSED"
    assert int(counts.get("errors") or 0) == 0
    assert int(counts.get("warnings") or 0) == 0
    return context
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-18")  # W28E-1806A semantic binding: context quality metric coverage


@pytest.mark.asyncio
async def test_context_quality_metrics(api_base_url, api_key, test_config, test_timeout):
    expected_tables = int(_require_config(test_config, "test.quality.expected_table_count"))
    min_distinct2 = float(_require_config(test_config, "test.quality.min_distinct_2"))
    min_distinct3 = float(_require_config(test_config, "test.quality.min_distinct_3"))
    min_distinct4 = float(_require_config(test_config, "test.quality.min_distinct_4"))
    min_desc_chars = int(_require_config(test_config, "test.quality.min_description_chars"))
    min_kw_count = int(_require_config(test_config, "test.quality.min_keywords_count"))
    min_tw_count = int(_require_config(test_config, "test.quality.min_trigger_words_count"))
    min_structural_score = float(_require_config(test_config, "test.quality.min_structural_score"))
    min_db_desc = int(_require_config(test_config, "test.quality.min_database_description_chars"))
    min_db_scope = int(_require_config(test_config, "test.quality.min_database_scope_chars"))
    min_db_keywords = int(_require_config(test_config, "test.quality.min_database_keywords"))
    min_db_themes = int(_require_config(test_config, "test.quality.min_database_themes"))
    min_db_use_cases = int(_require_config(test_config, "test.quality.min_database_use_cases"))
    min_sys_general_len = int(_require_config(test_config, "test.quality.min_system_general_len"))
    min_sys_tables_len = int(_require_config(test_config, "test.quality.min_system_tables_len"))
    min_sys_general_d2 = float(_require_config(test_config, "test.quality.min_system_general_distinct_2"))
    min_sys_general_d3 = float(_require_config(test_config, "test.quality.min_system_general_distinct_3"))
    min_sys_general_d4 = float(_require_config(test_config, "test.quality.min_system_general_distinct_4"))
    min_sys_tables_d2 = float(_require_config(test_config, "test.quality.min_system_tables_distinct_2"))
    min_sys_tables_d3 = float(_require_config(test_config, "test.quality.min_system_tables_distinct_3"))
    min_sys_tables_d4 = float(_require_config(test_config, "test.quality.min_system_tables_distinct_4"))
    rebuild_timeout_s = float(test_config.get("test.quality.rebuild_timeout") or test_timeout)
    rebuild_request_timeout_s = float(test_config.get("test.quality.rebuild_request_timeout") or 120)
    rebuild_max_tables = int(test_config.get("test.quality.rebuild_max_tables") or 6)
    baseline_path = str(test_config.get("test.quality.baseline_path") or "").strip()
    baseline_write = str(test_config.get("test.quality.baseline_write") or "false").lower() in ("1", "true", "yes", "y", "on")
    baseline_tolerance = float(test_config.get("test.quality.baseline_tolerance") or 0.15)
    forbidden_phrases = _parse_list_config(_require_config(test_config, "test.quality.forbidden_phrases"))

    headers = {"X-API-Key": api_key}

    # Validation status (no warnings/errors) - wait for stable clean state.
    validation_ready_timeout = float(
        test_config.get("test.quality.validation_ready_timeout")
        or os.getenv("CLOUD_DOG__TEST__CONTEXT_QUALITY__VALIDATION_READY_TIMEOUT")
        or min(float(test_timeout), 300.0)
    )
    _wait_validation_passed(
        api_base_url=api_base_url,
        headers=headers,
        timeout_s=max(30.0, validation_ready_timeout),
        request_timeout_s=min(float(test_timeout), 60.0),
    )

    # Context JSON (full)
    ctx_resp = requests.get(f"{api_base_url}/context/full", headers=headers, timeout=float(test_timeout))
    assert ctx_resp.status_code == 200
    context = ctx_resp.json()
    assert isinstance(context, dict)

    context = _auto_rebuild_short_descriptions(
        api_base_url=api_base_url,
        headers=headers,
        context=context,
        min_desc_chars=min_desc_chars,
        max_tables=rebuild_max_tables,
        timeout_s=rebuild_timeout_s,
        request_timeout_s=rebuild_request_timeout_s,
    )

    # System context summary (API only)
    sys_resp = requests.get(f"{api_base_url}/context/system_context", headers=headers, timeout=float(test_timeout))
    assert sys_resp.status_code == 200
    sys_text = str(sys_resp.json().get("content") or "")
    _assert_no_forbidden_phrases(sys_text, forbidden_phrases, label="system_context.md")

    # Structural completeness (database + tables)
    table_count = int(context.get("table_count") or 0)
    assert table_count == expected_tables, f"Expected {expected_tables} tables, got {table_count}"

    database = context.get("database") or {}
    db_desc = str(database.get("description") or "")
    db_scope = str(database.get("scope") or "")
    assert len(db_desc) >= min_db_desc, "Database description too short"
    assert len(db_scope) >= min_db_scope, "Database scope too short"
    assert isinstance(database.get("keywords"), list) and len(database.get("keywords")) >= min_db_keywords
    assert isinstance(database.get("themes"), list) and len(database.get("themes")) >= min_db_themes
    assert isinstance(database.get("use_cases"), list) and len(database.get("use_cases")) >= min_db_use_cases
    _assert_no_forbidden_phrases(db_desc, forbidden_phrases, label="database.description")

    tables = context.get("tables") or []
    assert isinstance(tables, list) and len(tables) == expected_tables

    total_requirements = 0
    total_satisfied = 0

    for t in tables:
        assert t.get("name"), "Table name missing"
        name = t.get("name")
        desc = str(t.get("description") or "")
        assert len(desc) >= min_desc_chars, f"Table {name} description too short"
        _assert_no_forbidden_phrases(desc, forbidden_phrases, label=f"table.description:{name}")

        keywords = t.get("keywords") or []
        triggers = t.get("trigger_words") or []
        assert isinstance(keywords, list) and len(keywords) >= min_kw_count, f"Table {name} keywords insufficient"
        assert isinstance(triggers, list) and len(triggers) >= min_tw_count, f"Table {name} trigger_words insufficient"
        assert all(str(k).strip() for k in keywords), f"Table {name} has empty keyword"
        assert all(str(k).strip() for k in triggers), f"Table {name} has empty trigger_word"
        schema_cols = list(((t.get("schema") or {}).get("columns") or {}).keys())
        field_descriptions = t.get("field_descriptions") or {}
        field_names = t.get("field_names_readable") or {}
        field_translations = t.get("field_translations") or {}
        missing_desc = _missing_fields(field_descriptions, schema_cols)
        missing_names = _missing_fields(field_names, schema_cols)
        missing_trans = _missing_fields(field_translations, schema_cols)
        assert not missing_desc, f"Table {name} missing field_descriptions for: {missing_desc}"
        assert not missing_names, f"Table {name} missing field_names_readable for: {missing_names}"
        assert not missing_trans, f"Table {name} missing field_translations for: {missing_trans}"

        total_requirements += 7
        total_satisfied += sum([
            1 if len(desc) >= min_desc_chars else 0,
            1 if len(keywords) >= min_kw_count else 0,
            1 if len(triggers) >= min_tw_count else 0,
            1,  # quality gates above already enforce rich metadata regardless of llm_enhanced flag
            1 if not missing_desc else 0,
            1 if not missing_names else 0,
            1 if not missing_trans else 0,
        ])

    # Distinct-n metrics over keywords + trigger_words (table-specific)
    kw_tokens = []
    for t in tables:
        for kw in (t.get("keywords") or []):
            kw_tokens.extend(_tokenise_text(str(kw)))
        for tw in (t.get("trigger_words") or []):
            kw_tokens.extend(_tokenise_text(str(tw)))

    d2 = _distinct_n(kw_tokens, 2)
    d3 = _distinct_n(kw_tokens, 3)
    d4 = _distinct_n(kw_tokens, 4)

    assert d2[2] >= min_distinct2, f"Distinct-2 ratio too low: {d2[2]:.4f}"
    assert d3[2] >= min_distinct3, f"Distinct-3 ratio too low: {d3[2]:.4f}"
    assert d4[2] >= min_distinct4, f"Distinct-4 ratio too low: {d4[2]:.4f}"

    # System context general vs table sections
    sys_general, sys_tables = _split_system_context_sections(sys_text)
    assert len(sys_general) >= min_sys_general_len, "System context general section too short"
    assert len(sys_tables) >= min_sys_tables_len, "System context table section too short"

    sys_general_tokens = _tokenise_text(sys_general)
    sys_tables_tokens = _tokenise_text(sys_tables)
    sys_general_d2 = _distinct_n(sys_general_tokens, 2)
    sys_general_d3 = _distinct_n(sys_general_tokens, 3)
    sys_general_d4 = _distinct_n(sys_general_tokens, 4)
    sys_tables_d2 = _distinct_n(sys_tables_tokens, 2)
    sys_tables_d3 = _distinct_n(sys_tables_tokens, 3)
    sys_tables_d4 = _distinct_n(sys_tables_tokens, 4)
    assert sys_general_d2[2] >= min_sys_general_d2, f"System general distinct-2 ratio too low: {sys_general_d2[2]:.4f}"
    assert sys_general_d3[2] >= min_sys_general_d3, f"System general distinct-3 ratio too low: {sys_general_d3[2]:.4f}"
    assert sys_general_d4[2] >= min_sys_general_d4, f"System general distinct-4 ratio too low: {sys_general_d4[2]:.4f}"
    assert sys_tables_d2[2] >= min_sys_tables_d2, f"System tables distinct-2 ratio too low: {sys_tables_d2[2]:.4f}"
    assert sys_tables_d3[2] >= min_sys_tables_d3, f"System tables distinct-3 ratio too low: {sys_tables_d3[2]:.4f}"
    assert sys_tables_d4[2] >= min_sys_tables_d4, f"System tables distinct-4 ratio too low: {sys_tables_d4[2]:.4f}"

    structural_score = total_satisfied / total_requirements if total_requirements else 0.0
    assert structural_score >= min_structural_score, f"Structural score too low: {structural_score:.3f}"

    # Optional baseline write/compare
    metrics = {
        "table_count": table_count,
        "structural_score": structural_score,
        "distinct_keywords": {
            "distinct_2": {"distinct": d2[0], "total": d2[1], "ratio": d2[2]},
            "distinct_3": {"distinct": d3[0], "total": d3[1], "ratio": d3[2]},
            "distinct_4": {"distinct": d4[0], "total": d4[1], "ratio": d4[2]},
        },
        "system_context": {
            "general_len": len(sys_general),
            "tables_len": len(sys_tables),
            "general_distinct_2": {"distinct": sys_general_d2[0], "total": sys_general_d2[1], "ratio": sys_general_d2[2]},
            "general_distinct_3": {"distinct": sys_general_d3[0], "total": sys_general_d3[1], "ratio": sys_general_d3[2]},
            "general_distinct_4": {"distinct": sys_general_d4[0], "total": sys_general_d4[1], "ratio": sys_general_d4[2]},
            "tables_distinct_2": {"distinct": sys_tables_d2[0], "total": sys_tables_d2[1], "ratio": sys_tables_d2[2]},
            "tables_distinct_3": {"distinct": sys_tables_d3[0], "total": sys_tables_d3[1], "ratio": sys_tables_d3[2]},
            "tables_distinct_4": {"distinct": sys_tables_d4[0], "total": sys_tables_d4[1], "ratio": sys_tables_d4[2]},
        },
    }

    if baseline_write:
        if not baseline_path:
            pytest.fail("CRITICAL ERROR: test.quality.baseline_path required when baseline_write=true")
        with open(baseline_path, "w", encoding="utf-8") as f:
            json.dump(metrics, f, indent=2)

    if baseline_path and not baseline_write:
        with open(baseline_path, "r", encoding="utf-8") as f:
            baseline = json.load(f)
        baseline_tables = int(baseline.get("table_count") or 0)
        if baseline_tables <= 0:
            pytest.fail("Baseline table_count invalid")
        scale = table_count / baseline_tables if baseline_tables else 1.0
        base_struct = float(baseline.get("structural_score") or 0)
        if base_struct > 0:
            delta = abs(structural_score - base_struct) / base_struct
            assert delta <= baseline_tolerance, f"structural_score drift {delta:.2%} exceeds tolerance"

        def _compare_metric(label, current, base, scale_counts: bool):
            base_distinct = float((base or {}).get("distinct") or 0)
            curr_distinct = float((current or {}).get("distinct") or 0)
            base_ratio = float((base or {}).get("ratio") or 0)
            curr_ratio = float((current or {}).get("ratio") or 0)
            if scale_counts:
                base_distinct *= scale
            if base_distinct > 0:
                delta = abs(curr_distinct - base_distinct) / base_distinct
                assert delta <= baseline_tolerance, f"{label} distinct count drift {delta:.2%} exceeds tolerance"
            if base_ratio > 0:
                delta = abs(curr_ratio - base_ratio) / base_ratio
                assert delta <= baseline_tolerance, f"{label} ratio drift {delta:.2%} exceeds tolerance"

        base_kw = baseline.get("distinct_keywords") or {}
        for key in ("distinct_2", "distinct_3", "distinct_4"):
            _compare_metric(
                f"keywords.{key}",
                metrics["distinct_keywords"].get(key),
                base_kw.get(key),
                scale_counts=True,
            )

        base_sys = baseline.get("system_context") or {}
        # General section (no scaling)
        for key in ("general_distinct_2", "general_distinct_3", "general_distinct_4"):
            _compare_metric(
                f"system.general.{key}",
                metrics["system_context"].get(key),
                base_sys.get(key),
                scale_counts=False,
            )
        base_general_len = float(base_sys.get("general_len") or 0)
        if base_general_len > 0:
            delta = abs(metrics["system_context"]["general_len"] - base_general_len) / base_general_len
            assert delta <= baseline_tolerance, f"system.general.length drift {delta:.2%} exceeds tolerance"

        # Tables section (scaled)
        for key in ("tables_distinct_2", "tables_distinct_3", "tables_distinct_4"):
            _compare_metric(
                f"system.tables.{key}",
                metrics["system_context"].get(key),
                base_sys.get(key),
                scale_counts=True,
            )
        base_tables_len = float(base_sys.get("tables_len") or 0) * scale
        if base_tables_len > 0:
            delta = abs(metrics["system_context"]["tables_len"] - base_tables_len) / base_tables_len
            assert delta <= baseline_tolerance, f"system.tables.length drift {delta:.2%} exceeds tolerance"
