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

import json
from pathlib import Path

import pytest
from cloud_dog_cache import CacheConfig, get_cache_manager, init_cache

from src.cache.sql_agent_cache import run_sync
from src.tools.context_query_tool import ContextQueryTool


pytestmark = [pytest.mark.unit, pytest.mark.fast, pytest.mark.cache]


class _DotConfig:
    def __init__(self, data: dict):
        self._data = data

    def get(self, key: str, default=None):
        cur = self._data
        for part in key.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return default
        return cur


def _write_context(tmp_path: Path, *, keyword: str = "corruption") -> Path:
    ctx = {
        "database": {"description": "Test database context"},
        "tables": [
            {
                "name": "corruption_perceptions_index",
                "enabled": True,
                "title": "Corruption Perceptions Index",
                "description": "Annual corruption perceptions index data by country and year.",
                "keywords": [keyword, "perception", "cpi"],
                "trigger_words": ["corruption index", "corruption perceptions"],
                "relationships": [],
                "field_descriptions": {},
                "field_names_readable": {},
                "field_translations": {},
                "schema": {
                    "columns": {
                        "iso_code": {"type": "VARCHAR(3)"},
                        "year": {"type": "INT"},
                        "corruption_perception_index": {"type": "INT"},
                    }
                },
                "i18n": {
                    "es": {
                        "description": "Indice anual de percepcion de la corrupcion por pais y ano.",
                        "keywords": ["corrupcion", "indice de corrupcion"],
                        "trigger_words": ["indice de corrupcion"],
                        "field_names_readable": {},
                        "field_translations": {},
                    }
                },
            }
        ],
    }
    path = tmp_path / "context.json"
    path.write_text(json.dumps(ctx, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _config(tmp_path: Path, *, model: str = "qwen3:14b", prompt: str = "system") -> _DotConfig:
    return _DotConfig(
        {
            "app": {"cachefolder": str(tmp_path / "cache")},
            "context_query_tool": {"cache_subdir": "context_query_tool_cache"},
            "llm": {
                "provider": "ollama",
                "base_url": "https://llm.example.com",
                "model": model,
                "temperature": 0.0,
                "timeout": 240,
                "query_timeout": 240,
            },
            "agent": {
                "system_prompt": prompt,
                "json_discovery_prompt": "discover",
                "json_sql_generation_prompt": "generate",
                "refinement_prompt": "refine",
            },
        }
    )


@pytest.fixture(autouse=True)
def _init_platform_cache():
    init_cache(CacheConfig(enabled=True, backend="memory", ttl_seconds=3600, max_entries=100))
    yield
    manager = get_cache_manager()
    if manager is not None:
        run_sync(manager.flush())


def _stats() -> dict[str, int]:
    manager = get_cache_manager()
    assert manager is not None
    snapshot = run_sync(manager.stats())
    return {
        "entries": int(snapshot.entries),
        "hits": int(snapshot.hits),
        "misses": int(snapshot.misses),
    }
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_context_query_tool_reuses_platform_cache_on_repeat_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    context_path = _write_context(tmp_path)
    config = _config(tmp_path)

    before = _stats()
    tool = ContextQueryTool(config=config, context_file=str(context_path))
    first = tool.query_context(query_type="search_keywords", search_term="corrupcion")
    assert "corruption_perceptions_index" in first
    mid = _stats()
    assert mid["misses"] > before["misses"]

    cached_tool = ContextQueryTool(config=config, context_file=str(context_path))

    def _should_not_run(*args, **kwargs):
        raise AssertionError("Expected cached file result, not fresh search execution")

    monkeypatch.setattr(cached_tool, "_search_by_keywords", _should_not_run)
    second = cached_tool.query_context(query_type="search_keywords", search_term="corrupcion")
    assert second == first
    after = _stats()
    assert after["hits"] > mid["hits"]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_context_query_tool_invalidates_platform_cache_when_context_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    context_path = _write_context(tmp_path, keyword="corruption")
    config = _config(tmp_path)

    tool = ContextQueryTool(config=config, context_file=str(context_path))
    tool.query_context(query_type="search_keywords", search_term="corrupcion")
    before_change = _stats()

    context_path = _write_context(tmp_path, keyword="governance")
    fresh_tool = ContextQueryTool(config=config, context_file=str(context_path))
    monkeypatch.setattr(fresh_tool, "_search_by_keywords", lambda *args, **kwargs: "fresh-after-context-change")

    result = fresh_tool.query_context(query_type="search_keywords", search_term="corrupcion")
    assert result == "fresh-after-context-change"
    after_change = _stats()
    assert after_change["misses"] > before_change["misses"]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_context_query_tool_invalidates_platform_cache_when_model_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    context_path = _write_context(tmp_path)
    tool = ContextQueryTool(config=_config(tmp_path, model="qwen3:14b"), context_file=str(context_path))
    tool.query_context(query_type="search_keywords", search_term="corrupcion")
    before_change = _stats()

    changed_model_tool = ContextQueryTool(config=_config(tmp_path, model="qwen3:32b"), context_file=str(context_path))
    monkeypatch.setattr(changed_model_tool, "_search_by_keywords", lambda *args, **kwargs: "fresh-after-model-change")

    result = changed_model_tool.query_context(query_type="search_keywords", search_term="corrupcion")
    assert result == "fresh-after-model-change"
    after_change = _stats()
    assert after_change["misses"] > before_change["misses"]
