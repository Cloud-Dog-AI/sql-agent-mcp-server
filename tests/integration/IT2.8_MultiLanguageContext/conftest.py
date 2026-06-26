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

from __future__ import annotations

import os
import time

import httpx
import pytest

from tests.system.managed_stack import (
    control_timeout_seconds,
    resolve_control_env_file,
    resolve_env_setting,
    run_control,
)


@pytest.fixture(scope="session")
def _managed_it28_servers(request, tmp_path_factory, test_timeout):
    env_file = resolve_control_env_file(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("IT2.8 requires --env with a valid env file")

    tmp_path = tmp_path_factory.mktemp("it28-managed")
    control_env = dict(os.environ)
    control_env["CLOUD_DOG_SERVER_PID_DIR"] = str((tmp_path / ".pids").resolve())

    include_tables = resolve_env_setting(env_file, "CLOUD_DOG__DB__INCLUDE_TABLES")
    include_limit = resolve_env_setting(env_file, "CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT")
    if include_tables:
        control_env["CLOUD_DOG__DB__INCLUDE_TABLES"] = include_tables
    else:
        control_env["CLOUD_DOG__DB__INCLUDE_TABLES"] = (
            "countries,gallup_world_happiness_index,corruption_perceptions_index,press_freedom_index,"
            "wb_gini_index_of_inequality,annual_vacation_days,average_sleep_duration,cancer_incidence,"
            "environmental_vulnerability_notre_dame,fragile_state_index"
        )
    control_env["CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT"] = include_limit or "10"

    # IT2.8 needs a fully built startup context with runtime language config intact.
    control_env["CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED"] = "true"
    control_env["CLOUD_DOG__SKIP_FIELD_ANALYSIS"] = "false"
    control_env["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "true"
    control_env["CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED"] = "true"
    control_env["CLOUD_DOG__LANGUAGES__PREBUILD"] = "fr"
    control_env["CLOUD_DOG__LANGUAGES__PREBUILD_SOURCE_FALLBACK_ENABLED"] = "true"
    control_env["CLOUD_DOG__LANGUAGES__PREBUILD_SOURCE_FALLBACK_ONLY"] = "false"

    cache_dir = (tmp_path / "cache").resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    control_env["CLOUD_DOG__APP__CACHEFOLDER"] = str(cache_dir)
    control_env["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str(cache_dir)

    control_env["CLOUD_DOG__LLM__NUM_PREDICT"] = "2048"
    control_env["CLOUD_DOG__LLM__QUERY_TIMEOUT"] = "300"
    control_env["CLOUD_DOG__CONTEXT__ENHANCEMENT__NUM_PREDICT"] = "2048"
    control_env["CLOUD_DOG__CONTEXT__ENHANCEMENT__RETRY_MAX_NUM_PREDICT"] = "4096"
    control_env["CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_TIMEOUT"] = "300"
    control_env["CLOUD_DOG__CONTEXT__ENHANCEMENT__TARGET_SIZE_TOKENS"] = "8192"
    control_env["API_MAX_WAIT"] = "0"

    control_timeout = control_timeout_seconds(float(test_timeout))

    run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
    started = run_control(env_file, "start-all", control_env=control_env, timeout_seconds=control_timeout)
    if started.returncode != 0:
        pytest.fail(f"Managed IT2.8 stack failed to start:\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

    api_url = str(request.getfixturevalue("api_base_url")).rstrip("/")
    deadline = time.time() + float(test_timeout)
    last_health = None
    while time.time() < deadline:
        try:
            resp = httpx.get(f"{api_url}/health", timeout=5, follow_redirects=True)
            if resp.status_code == 200:
                payload = resp.json() or {}
                last_health = payload
                if bool(payload.get("ready")):
                    break
        except Exception:
            pass
        time.sleep(1)
    else:
        pytest.fail(
            f"Managed IT2.8 stack API not ready at {api_url}/health within timeout; last_health={last_health}"
        )

    try:
        yield
    finally:
        run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
