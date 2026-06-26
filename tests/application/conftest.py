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

"""Application-test managed stack fixture for local SQL Agent Web/API tests."""

from __future__ import annotations

import json
import time

import httpx
import pytest

from tests.integration.managed_stack_helper import (
    build_control_env,
    is_externally_managed_local_env,
    is_remote_env,
    run_server_control,
    wait_a2a_ready,
    wait_api_ready,
    wait_mcp_ready,
)


def _wait_web_ready(*, web_base_url: str, timeout_s: float) -> None:
    start = time.time()
    last = None
    with httpx.Client(timeout=10.0, follow_redirects=True) as client:
        while True:
            try:
                resp = client.get(f"{str(web_base_url).rstrip('/')}/login")
                last = {"status": resp.status_code, "body": (resp.text or "")[:200]}
                if resp.status_code == 200:
                    return
            except httpx.HTTPError as exc:
                last = {"error": str(exc)[:200]}

            if time.time() - start > timeout_s:
                raise AssertionError(
                    f"Timed out waiting for Web reachability at {web_base_url}/login after {timeout_s:.0f}s;"
                    f" last={last}"
                )
            time.sleep(1)


@pytest.fixture(scope="session", autouse=True)
def _managed_application_stack(
    request,
    tmp_path_factory,
    resolved_env_file,
    test_timeout,
    api_base_url,
    web_base_url,
    mcp_base_url,
    a2a_ws_url,
    a2a_client_api_key_header,
    api_key,
):
    env_file = str(resolved_env_file)
    timeout_s = float(test_timeout)
    waiters = [
        lambda: wait_api_ready(api_base_url=str(api_base_url), timeout_s=timeout_s),
        lambda: _wait_web_ready(web_base_url=str(web_base_url), timeout_s=timeout_s),
        lambda: wait_mcp_ready(mcp_base_url=str(mcp_base_url), timeout_s=timeout_s),
        lambda: wait_a2a_ready(
            a2a_ws_url=str(a2a_ws_url),
            a2a_client_api_key_header=str(a2a_client_api_key_header),
            api_key=str(api_key),
            timeout_s=timeout_s,
        ),
    ]

    if is_remote_env(resolved_env_file=env_file, api_base_url=str(api_base_url)):
        for waiter in waiters:
            waiter()
        yield
        return

    if is_externally_managed_local_env(resolved_env_file=env_file):
        for waiter in waiters:
            waiter()
        yield
        return

    tmp_path = tmp_path_factory.mktemp("application-managed")
    control_env = build_control_env(
        pid_subdir=str((tmp_path / ".pids").resolve()),
        preserve_cache_dirs=True,
    )
    control_timeout = max(300.0, min(timeout_s, 1800.0))

    stopped = run_server_control(env_file, "force-stop-all", control_env=control_env)
    if stopped.returncode != 0:
        pytest.fail(
            "Managed application stack failed to stop local stack.\n"
            f"STDOUT:\n{stopped.stdout}\nSTDERR:\n{stopped.stderr}"
        )

    started = run_server_control(env_file, "start-all", control_env=control_env)
    if started.returncode != 0:
        pytest.fail(
            "Managed application stack failed to start local stack.\n"
            f"STDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}"
        )

    start_deadline = time.time() + control_timeout
    last_error = None
    while time.time() < start_deadline:
        try:
            waiters[0]()
            waiters[1]()
            waiters[2]()
            waiters[3]()
            break
        except AssertionError as exc:
            last_error = str(exc)
            time.sleep(1)
    else:
        pytest.fail(
            "Managed application stack did not become ready within timeout. "
            f"last_error={last_error}"
        )

    try:
        yield
    finally:
        try:
            run_server_control(env_file, "force-stop-all", control_env=control_env, timeout_s=30)
        except Exception:
            pass


@pytest.fixture(scope="session", autouse=True)
def _verify_context_completeness(
    _managed_application_stack,
    api_base_url,
    api_key,
):
    """Pre-flight check: context must have enriched metadata for AT validity.

    Per AGENT-LESSONS §2.12, tests against unenriched context are INVALID.
    This fixture warns (but does not block) when context is skeleton-only,
    since AT env intentionally disables startup enrichment and relies on
    cached context from prior builds.
    """
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(
                f"{api_base_url}/context/full",
                headers={"X-API-Key": api_key},
            )
            if resp.status_code != 200:
                print(
                    f"\n[W28A-967] WARNING: /context/full returned {resp.status_code} "
                    f"— cannot verify context completeness"
                )
                return

            ctx = resp.json()
            tables = ctx.get("tables", [])
            if isinstance(tables, dict):
                tables = list(tables.values())

            total = len(tables)
            enriched = 0
            skeleton = 0
            for t in tables:
                desc = t.get("description", "")
                kw = t.get("keywords", [])
                has_enrichment = len(desc) > 200 and len(kw) >= 5
                if has_enrichment:
                    enriched += 1
                else:
                    skeleton += 1

            print(
                f"\n[W28A-967] Context completeness: {enriched}/{total} tables enriched, "
                f"{skeleton} skeleton-only"
            )
            if skeleton == total:
                print(
                    "[W28A-967] WARNING: ALL tables are skeleton-only. "
                    "Tool-calling will have minimal context data. "
                    "Consider running with enrichment enabled for valid AT results."
                )
    except Exception as exc:
        print(f"\n[W28A-967] Context completeness check failed: {exc}")
