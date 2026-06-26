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

"""Performance proof for sql-agent cache hits on granite-backed SQL generation."""

from __future__ import annotations

import httpx
import pytest

from tests.integration.cache_test_support import (
    build_managed_env,
    cache_flush,
    cache_stats,
    phase_duration_seconds,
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
    run_root = tmp_path_factory.mktemp("it_cache_performance")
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


def _phase3_or_elapsed(log_path, payload, elapsed):
    phase3 = phase_duration_seconds(log_path, str(payload["job_id"]), "PHASE 3: SQL Generation")
    return phase3 if phase3 is not None else elapsed
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_cold_vs_hot_single_sql_query(api_client, granite_cache_stack):
    before = cache_stats(api_client)
    cold_elapsed, cold_payload = query_sync(client=api_client, question="List 2 countries.")
    hot_elapsed, hot_payload = query_sync(client=api_client, question="List 2 countries.")

    cold_metric = _phase3_or_elapsed(granite_cache_stack["log_path"], cold_payload, cold_elapsed)
    hot_metric = _phase3_or_elapsed(granite_cache_stack["log_path"], hot_payload, hot_elapsed)
    speedup = cold_metric / hot_metric if hot_metric > 0 else float("inf")
    print(f"Cold: {cold_metric:.3f}s, Hot: {hot_metric:.3f}s, Speedup: {speedup:.2f}x")

    after = cache_stats(api_client)
    delta = stats_delta(before, after)
    assert delta["hits"] >= 1, delta
    assert hot_metric < cold_metric, (cold_metric, hot_metric)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_batch_speedup_for_10_repeated_queries(api_client, granite_cache_stack):
    before = cache_stats(api_client)
    cold_elapsed, cold_payload = query_sync(client=api_client, question="List 2 countries.")
    cold_metric = _phase3_or_elapsed(granite_cache_stack["log_path"], cold_payload, cold_elapsed)

    batch_metrics = []
    for _ in range(10):
        elapsed, payload = query_sync(client=api_client, question="List 2 countries.")
        batch_metrics.append(_phase3_or_elapsed(granite_cache_stack["log_path"], payload, elapsed))

    hot_avg = sum(batch_metrics) / len(batch_metrics)
    speedup = cold_metric / hot_avg if hot_avg > 0 else float("inf")
    print(f"Cold: {cold_metric:.3f}s, Hot avg: {hot_avg:.3f}s, Speedup: {speedup:.2f}x")

    after = cache_stats(api_client)
    delta = stats_delta(before, after)
    assert delta["hits"] >= 10, delta
    assert hot_avg < cold_metric, (cold_metric, hot_avg)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_stats_show_hit_rate(api_client):
    before = cache_stats(api_client)
    query_sync(client=api_client, question="List 2 countries.")
    for _ in range(5):
        query_sync(client=api_client, question="List 2 countries.")

    after = cache_stats(api_client)
    delta = stats_delta(before, after)
    total = delta["hits"] + delta["misses"]
    hit_rate = (delta["hits"] / total) if total else 0.0
    print(f"Stats delta: {delta}, hit_rate={hit_rate:.2%}")

    assert delta["hits"] >= 5, delta
    assert delta["misses"] >= 1, delta
    assert hit_rate >= 0.8, hit_rate
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_different_queries_are_not_cached(api_client):
    before = cache_stats(api_client)
    for question in ("List 2 countries.", "List 2 country codes.", "List 2 years from annual vacation days."):
        query_sync(client=api_client, question=question)

    after = cache_stats(api_client)
    delta = stats_delta(before, after)
    assert delta["misses"] >= 3, delta
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_invalidation_resets_speed(api_client, granite_cache_stack):
    cold_elapsed, cold_payload = query_sync(client=api_client, question="List 2 countries.")
    hot_elapsed, hot_payload = query_sync(client=api_client, question="List 2 countries.")
    hot_metric = _phase3_or_elapsed(granite_cache_stack["log_path"], hot_payload, hot_elapsed)

    invalidate = api_client.post("/context/rebuild_system_context")
    assert invalidate.status_code == 200, invalidate.text
    invalidate_payload = invalidate.json() or {}
    assert invalidate_payload.get("success") is True, invalidate_payload

    warm_elapsed, warm_payload = query_sync(client=api_client, question="List 2 countries.")
    warm_metric = _phase3_or_elapsed(granite_cache_stack["log_path"], warm_payload, warm_elapsed)
    cold_metric = _phase3_or_elapsed(granite_cache_stack["log_path"], cold_payload, cold_elapsed)
    print(f"Initial cold: {cold_metric:.3f}s, Cached: {hot_metric:.3f}s, After invalidation: {warm_metric:.3f}s")

    assert warm_metric > hot_metric, (hot_metric, warm_metric)
