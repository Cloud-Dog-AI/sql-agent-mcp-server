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

"""TTL and disabled-mode integration coverage for sql-agent cache behaviour."""

from __future__ import annotations

import asyncio
import time

import httpx
import pytest
from cloud_dog_cache import CacheConfig, cached, init_cache

from tests.integration.cache_test_support import (
    build_managed_env,
    cache_stats,
    query_sync,
    require_granite_env,
    start_managed_stack,
    stats_delta,
    stop_managed_stack,
)


pytestmark = [pytest.mark.integration, pytest.mark.llm, pytest.mark.db, pytest.mark.cache, pytest.mark.slow]


def _client(api_base_url: str, api_key: str) -> httpx.Client:
    return httpx.Client(
        base_url=str(api_base_url).rstrip("/"),
        headers={"X-API-Key": str(api_key)},
        timeout=300.0,
    )
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_it_cache_04_cache_expiry():
    init_cache(CacheConfig(enabled=True, backend="memory", ttl_seconds=1, max_entries=1000))
    calls = {"count": 0}

    @cached(ttl=1, key_params=("value",))
    async def _ttl_probe(*, value: str):
        calls["count"] += 1
        await asyncio.sleep(0.01)
        return {"value": value, "count": calls["count"]}

    first = asyncio.run(_ttl_probe(value="same"))
    second = asyncio.run(_ttl_probe(value="same"))
    assert first == second

    time.sleep(2)
    third = asyncio.run(_ttl_probe(value="same"))
    assert third["count"] == 2
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_it_cache_08_cache_disabled(resolved_env_file, api_base_url, api_key, test_timeout, tmp_path_factory):
    require_granite_env(str(resolved_env_file))
    run_root = tmp_path_factory.mktemp("it_cache_disabled")
    env_path, _ = build_managed_env(
        resolved_env_file=str(resolved_env_file),
        run_root=run_root,
        extra_lines=["CLOUD_DOG__CACHE__ENABLED=false"],
    )
    state = start_managed_stack(
        env_path=env_path,
        run_root=run_root,
        api_base_url=str(api_base_url).rstrip("/"),
        timeout_s=min(float(test_timeout), 300.0),
    )
    try:
        with _client(api_base_url, api_key) as client:
            before = cache_stats(client)
            assert before["enabled"] is False, before

            first_elapsed, _ = query_sync(client=client, question="List 2 countries.")
            second_elapsed, _ = query_sync(client=client, question="List 2 countries.")
            after = cache_stats(client)

            assert after["enabled"] is False, after
            assert after["entries"] == 0, after
            assert stats_delta(before, after)["hits"] == 0, (before, after)
            assert second_elapsed >= first_elapsed * 0.7, (first_elapsed, second_elapsed)
    finally:
        stop_managed_stack(env_path=env_path, control_env=state["control_env"])
