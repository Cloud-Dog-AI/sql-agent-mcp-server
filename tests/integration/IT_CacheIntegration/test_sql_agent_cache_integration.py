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

"""Integration coverage for sql-agent cache endpoints and SQL-generation caching."""

from __future__ import annotations

import httpx
import pytest

from tests.integration.cache_test_support import (
    build_managed_env,
    cache_flush,
    cache_stats,
    phase_duration_seconds,
    query_result_json,
    query_sync,
    require_granite_env,
    start_managed_stack,
    stats_delta,
    stop_managed_stack,
)


pytestmark = [pytest.mark.integration, pytest.mark.llm, pytest.mark.db, pytest.mark.cache, pytest.mark.slow]


@pytest.fixture(scope="module")
def granite_cache_stack(resolved_env_file, api_base_url, test_timeout, tmp_path_factory):
    require_granite_env(str(resolved_env_file))
    run_root = tmp_path_factory.mktemp("it_cache_integration")
    env_path, log_path = build_managed_env(
        resolved_env_file=str(resolved_env_file),
        run_root=run_root,
    )
    state = start_managed_stack(
        env_path=env_path,
        run_root=run_root,
        api_base_url=str(api_base_url).rstrip("/"),
        timeout_s=min(float(test_timeout), 300.0),
    )
    state["log_path"] = log_path
    try:
        yield state
    finally:
        stop_managed_stack(env_path=env_path, control_env=state["control_env"])


@pytest.fixture
def api_client(granite_cache_stack, api_base_url, api_key):
    with httpx.Client(
        base_url=str(api_base_url).rstrip("/"),
        headers={"X-API-Key": str(api_key)},
        timeout=300.0,
    ) as client:
        cache_flush(client)
        yield client
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_it_cache_01_cache_miss_first_call(api_client):
    before = cache_stats(api_client)
    _, payload = query_sync(client=api_client, question="List 2 countries.")
    result = query_result_json(client=api_client, job_id=str(payload["job_id"]))
    assert str(result.get("sql_query") or "").strip(), result

    after = cache_stats(api_client)
    delta = stats_delta(before, after)
    assert delta["misses"] >= 1, delta
    assert after["entries"] >= 1, after
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_it_cache_02_cache_hit_repeat_call(api_client, granite_cache_stack):
    before = cache_stats(api_client)
    first_elapsed, first_payload = query_sync(client=api_client, question="List 2 countries.")
    first_result = query_result_json(client=api_client, job_id=str(first_payload["job_id"]))
    second_elapsed, second_payload = query_sync(client=api_client, question="List 2 countries.")
    second_result = query_result_json(client=api_client, job_id=str(second_payload["job_id"]))

    first_phase3 = phase_duration_seconds(granite_cache_stack["log_path"], str(first_payload["job_id"]), "PHASE 3: SQL Generation")
    second_phase3 = phase_duration_seconds(granite_cache_stack["log_path"], str(second_payload["job_id"]), "PHASE 3: SQL Generation")

    after = cache_stats(api_client)
    delta = stats_delta(before, after)

    assert first_result.get("sql_query") == second_result.get("sql_query")
    assert delta["hits"] >= 1, delta
    assert delta["misses"] >= 1, delta
    if first_phase3 is not None and second_phase3 is not None:
        assert second_phase3 <= first_phase3, (first_phase3, second_phase3)
    else:
        assert second_elapsed <= first_elapsed, (first_elapsed, second_elapsed)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_it_cache_03_cache_miss_different_parameters(api_client):
    before = cache_stats(api_client)
    _, first_payload = query_sync(client=api_client, question="List 2 countries.")
    _, second_payload = query_sync(client=api_client, question="List 2 country codes.")
    first_result = query_result_json(client=api_client, job_id=str(first_payload["job_id"]))
    second_result = query_result_json(client=api_client, job_id=str(second_payload["job_id"]))

    after = cache_stats(api_client)
    delta = stats_delta(before, after)

    assert delta["misses"] >= 2, delta
    assert str(first_result.get("sql_query") or "").strip()
    assert str(second_result.get("sql_query") or "").strip()
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_it_cache_05_cache_invalidation(api_client):
    before = cache_stats(api_client)
    query_sync(client=api_client, question="List 2 countries.")
    query_sync(client=api_client, question="List 2 countries.")
    mid = cache_stats(api_client)
    assert stats_delta(before, mid)["hits"] >= 1, (before, mid)

    invalidate = api_client.post("/context/rebuild_system_context")
    assert invalidate.status_code == 200, invalidate.text
    payload = invalidate.json() or {}
    assert payload.get("success") is True, payload

    query_sync(client=api_client, question="List 2 countries.")
    after = cache_stats(api_client)
    assert stats_delta(mid, after)["misses"] >= 1, (mid, after)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_it_cache_06_cache_flush(api_client):
    query_sync(client=api_client, question="List 2 countries.")
    query_sync(client=api_client, question="List 2 countries.")
    before_flush = cache_stats(api_client)
    assert before_flush["entries"] >= 1, before_flush

    cache_flush(api_client)
    after_flush = cache_stats(api_client)
    assert after_flush["entries"] == 0, after_flush

    before_rerun = dict(after_flush)
    query_sync(client=api_client, question="List 2 countries.")
    after_rerun = cache_stats(api_client)
    assert stats_delta(before_rerun, after_rerun)["misses"] >= 1, (before_rerun, after_rerun)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_it_cache_07_cache_stats_endpoint(api_client):
    query_sync(client=api_client, question="List 2 countries.")
    stats = cache_stats(api_client)
    assert stats["enabled"] is True
    assert "entries" in stats
    assert "hits" in stats
    assert "misses" in stats
    assert "hit_rate" in stats
    assert "memory_bytes" in stats
    assert stats["entries"] >= 1, stats
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_it_cache_08_tool_cache_uses_platform_cache_and_invalidates(api_client):
    before = cache_stats(api_client)
    response = api_client.post(
        "/test/query_context_search",
        json={"query_type": "search_keywords", "search_term": "corruption"},
        timeout=60.0,
    )
    assert response.status_code == 200, response.text
    payload = response.json() or {}
    assert payload.get("success") is True, payload

    mid = cache_stats(api_client)
    assert stats_delta(before, mid)["misses"] >= 1, (before, mid)

    repeat = api_client.post(
        "/test/query_context_search",
        json={"query_type": "search_keywords", "search_term": "corruption"},
        timeout=60.0,
    )
    assert repeat.status_code == 200, repeat.text

    repeated = cache_stats(api_client)
    assert stats_delta(mid, repeated)["hits"] >= 1, (mid, repeated)

    invalidate = api_client.post("/context/rebuild_system_context")
    assert invalidate.status_code == 200, invalidate.text
    invalidate_payload = invalidate.json() or {}
    assert invalidate_payload.get("success") is True, invalidate_payload

    rerun = api_client.post(
        "/test/query_context_search",
        json={"query_type": "search_keywords", "search_term": "corruption"},
        timeout=60.0,
    )
    assert rerun.status_code == 200, rerun.text

    after_rebuild = cache_stats(api_client)
    assert stats_delta(repeated, after_rebuild)["misses"] >= 1, (repeated, after_rebuild)
