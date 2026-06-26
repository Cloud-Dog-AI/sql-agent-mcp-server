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
import logging
from datetime import datetime, timedelta

import pytest

from src.database.context_builder import ContextBuilder

_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.fast]


class _FakeDBManager:
    def get_dialect(self) -> str:
        return "mysql"

    def get_tables(self) -> list[str]:
        return ["metadata"]

    def execute_query(self, query: str):
        raise NotImplementedError


def _complete_context(now_iso: str) -> dict:
    return {
        "timestamp": now_iso,
        "table_count": 1,
        "build_in_progress": False,
        "skeleton_only": False,
        "schema_hash": "schema-123",
        "database": {
            "description": "A complete context for AT cache recovery tests.",
            "scope": "Country comparison metrics.",
        },
        "tables": [
            {
                "name": "who_obesity",
                "schema": {"columns": {"country_name": {"type": "VARCHAR(255)"}}},
                "description": "Obesity prevalence by country and year.",
                "keywords": ["obesity", "prevalence", "country"],
                "trigger_words": ["obese", "fettleibigkeit", "obesidad"],
                "analyzed_at": now_iso,
                "relationships": [],
            }
        ],
        "completed_stages": ["schema_analysis", "relationship_analysis", "final_assembly"],
    }
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_load_from_cache_hydrates_store_from_disk_when_memory_is_empty(monkeypatch, tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()

    now_iso = (datetime.now() - timedelta(minutes=1)).isoformat()
    complete = _complete_context(now_iso)
    incomplete = {
        "timestamp": now_iso,
        "table_count": 0,
        "build_in_progress": True,
        "database": {},
        "tables": [],
    }

    (cache_dir / "context.json").write_text(json.dumps(incomplete), encoding="utf-8")
    (cache_dir / "context_20260119_135240.json").write_text(
        json.dumps(complete),
        encoding="utf-8",
    )

    builder = ContextBuilder(
        db_manager=_FakeDBManager(),
        cache_folder=str(cache_dir),
        llm_client=None,
        logger=logging.getLogger("UT2.1.cache_recovery"),
    )
    builder._context_store.set_context(None)
    monkeypatch.setattr(builder, "_compute_schema_hash", lambda: "schema-123")

    cached = builder._load_from_cache()

    assert cached is not None
    assert cached["table_count"] == 1
    assert cached["tables"][0]["name"] == "who_obesity"
    assert cached.get("build_in_progress") is False

    restored = json.loads((cache_dir / "context.json").read_text(encoding="utf-8"))
    assert restored["table_count"] == 1
    assert restored["tables"][0]["name"] == "who_obesity"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cache_missing_i18n_prebuild_stage_is_not_valid(monkeypatch, tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()

    now_iso = (datetime.now() - timedelta(minutes=1)).isoformat()
    cached = _complete_context(now_iso)
    cached["completed_stages"] = ["schema_analysis", "relationship_analysis", "table_processing"]
    cached["config_digest"] = "digest-123"

    builder = ContextBuilder(
        db_manager=_FakeDBManager(),
        cache_folder=str(cache_dir),
        llm_client=None,
        logger=logging.getLogger("UT2.1.cache_validity"),
    )
    monkeypatch.setattr(builder, "_compute_schema_hash", lambda: "schema-123")
    monkeypatch.setattr(builder, "calculate_config_digest", lambda: "digest-123")
    monkeypatch.setattr(
        builder,
        "_get_i18n_requirements",
        lambda: ("en", ["fr"], 3, 3, 120, 1),
    )

    assert builder._is_cache_valid(cached) is False
    assert cached.get("needs_i18n_prebuild") is True
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_can_defer_startup_rebuild_requires_complete_context(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()

    now_iso = (datetime.now() - timedelta(minutes=1)).isoformat()
    partial = {
        "timestamp": now_iso,
        "table_count": 1,
        "build_in_progress": False,
        "database": {"description": "db", "scope": "scope"},
        "tables": [
            {
                "name": "who_obesity",
                "schema": {"columns": {"country_name": {"type": "VARCHAR(255)"}}},
                "description": "",
                "keywords": [],
                "trigger_words": [],
                "analyzed_at": "",
                "relationships": [],
            }
        ],
        "completed_stages": ["schema_analysis", "relationship_analysis", "table_processing_10", "database_metadata_pending"],
    }

    builder = ContextBuilder(
        db_manager=_FakeDBManager(),
        cache_folder=str(cache_dir),
        llm_client=None,
        logger=logging.getLogger("UT2.1.startup_ready"),
    )

    assert builder.can_defer_startup_rebuild(partial) is False
    assert builder.can_defer_startup_rebuild(_complete_context(now_iso)) is True
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_metadata_repairs_run_once_per_canonical_row(monkeypatch, tmp_path):
    class _MetadataDBManager(_FakeDBManager):
        def execute_query(self, query: str):
            assert query == "SELECT * FROM metadata"
            return [
                {
                    "id": 1,
                    "tablename": "fragile_state_index",
                    "title": "Fragile State Index",
                    "description": "",
                    "source": "",
                    "creator": "",
                    "created_date": None,
                    "updated_date": None,
                    "url": "",
                    "notes": "",
                }
            ]

    builder = ContextBuilder(
        db_manager=_MetadataDBManager(),
        cache_folder=str(tmp_path),
        llm_client=None,
        logger=logging.getLogger("UT2.1.metadata_alias_fix"),
    )
    builder.metadata_table = "metadata"

    repaired = {
        "title": "Fragile State Index",
        "description": "Country fragility indicators with governance, conflict, and resilience measures.",
        "source": "Fund for Peace",
        "creator": "Fund for Peace",
        "created_date": None,
        "updated_date": None,
        "url": "",
        "notes": "",
        "raw_metadata": {"tablename": "fragile_state_index"},
    }
    repair_calls: list[str] = []

    monkeypatch.setattr(builder, "_validate_metadata_quality_for_entry", lambda _name, _meta: False)

    def _fake_fix(table_name: str, bad_metadata: dict):
        repair_calls.append(table_name)
        return dict(repaired)

    monkeypatch.setattr(builder, "_fix_metadata_with_llm", _fake_fix)

    metadata = builder._load_metadata_from_table()

    assert repair_calls == ["fragile_state_index"]
    assert metadata["fragile_state_index"]["description"] == repaired["description"]
    assert metadata["fragile-state-index"]["description"] == repaired["description"]
    assert metadata[1]["description"] == repaired["description"]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_validate_metadata_quality_for_entry_is_non_recursive(tmp_path):
    builder = ContextBuilder(
        db_manager=_FakeDBManager(),
        cache_folder=str(tmp_path),
        llm_client=None,
        logger=logging.getLogger("UT2.1.metadata_quality_guard"),
    )

    metadata = {
        "description": "An annual ranking of countries based on fragility, conflict assessment, and state collapse risk.",
        "creator": "Fund for Peace",
        "source": "fragilestatesindex.org",
    }

    assert builder._validate_metadata_quality_for_entry("fragile_state_index", metadata) is True
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llm_client_helpers_fall_back_to_config_when_legacy_client_is_missing(tmp_path):
    builder = ContextBuilder(
        db_manager=_FakeDBManager(),
        cache_folder=str(tmp_path),
        llm_client=None,
        logger=logging.getLogger("UT2.1.llm_fallback"),
    )
    builder.config = {
        "llm": {
            "base_url": "https://llm.example.com",
            "model": "qwen3:14b",
        }
    }

    assert builder._get_llm_client_base_url() == "https://llm.example.com"
    assert builder._get_llm_client_model() == "qwen3:14b"
