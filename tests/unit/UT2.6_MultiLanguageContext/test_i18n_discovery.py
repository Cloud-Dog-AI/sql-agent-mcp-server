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
Unit tests: Multi-language (i18n) discovery support

Validates that:
- Structured context search can match non-English (e.g. Spanish) keywords when context.json includes i18n blocks
- Legacy search_keywords tool can also match those i18n keywords
- Validator can enforce presence of i18n blocks when languages.prebuild requires them
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.tools.context_query_tool import ContextQueryTool
from src.tools.structured_context import StructuredContextTool
from src.validation.context_validator import ContextValidator
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]



class _DotConfig:
    """Minimal dotted-path config shim for tests."""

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


def _write_context(tmp_path: Path, *, include_i18n: bool) -> Path:
    ctx = {
        "database": {"description": "Test database context"},
        "tables": [
            {
                "name": "corruption_perceptions_index",
                "enabled": True,
                "title": "Corruption Perceptions Index",
                "description": "Annual corruption perceptions index data by country and year.",
                "keywords": ["corruption", "perception", "cpi"],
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
                **(
                    {
                        "i18n": {
                            "es": {
                                "description": "Índice anual de percepción de la corrupción por país y año.",
                                "keywords": ["corrupción", "índice de corrupción", "percepción de la corrupción"],
                                "trigger_words": ["índice de corrupción", "percepción de la corrupción"],
                                "field_names_readable": {},
                                "field_translations": {},
                            }
                        }
                    }
                    if include_i18n
                    else {}
                ),
            }
        ],
    }
    path = tmp_path / "context.json"
    path.write_text(json.dumps(ctx, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_structured_search_matches_spanish_i18n(tmp_path: Path):
    context_path = _write_context(tmp_path, include_i18n=True)
    tool = StructuredContextTool(
        context_file=str(context_path),
        search_config={
            "language": "es",
            "stemming_enabled": False,  # avoid dependency on snowballstemmer in unit tests
            "llm_fallback_enabled": False,
        },
    )

    results = tool.search_tables_structured("corrupción", exclude_tables=set(), top_k=5, field_limit=10)
    assert results["tables_found"] == 1
    assert results["tables"][0]["name"] == "corruption_perceptions_index"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_legacy_search_keywords_matches_spanish_i18n(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Ensure the search language seen by ContextQueryTool is 'es'
    monkeypatch.setenv("CLOUD_DOG__SEARCH__LANGUAGE", "es")

    context_path = _write_context(tmp_path, include_i18n=True)
    tool = ContextQueryTool(context_file=str(context_path))

    out = tool.query_context(query_type="search_keywords", search_term="corrupción")
    assert "corruption_perceptions_index" in out
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_validator_enforces_prebuilt_language_i18n_when_configured(tmp_path: Path):
    # Context WITHOUT i18n.es
    context_path = _write_context(tmp_path, include_i18n=False)
    context = json.loads(context_path.read_text(encoding="utf-8"))

    cfg = _DotConfig(
        {
            "languages": {
                "default": "en",
                "prebuild": ["es"],
                "min_keywords": 2,
                "min_trigger_words": 1,
            }
        }
    )

    validator = ContextValidator(config=cfg)
    result = validator.validate_full_context(context)

    assert result["status"] in {"FAILED", "ERROR"}
    assert any("i18n_required 'es'" in e for e in result.get("errors", []))
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_legacy_search_keywords_matches_polish_i18n_with_inflection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CLOUD_DOG__SEARCH__LANGUAGE", "pl")

    ctx = {
        "database": {"description": "Test database context"},
        "tables": [
            {
                "name": "corruption_perceptions_index",
                "enabled": True,
                "title": "Corruption Perceptions Index",
                "description": "Annual corruption perceptions index data by country and year.",
                "keywords": ["corruption", "perception", "cpi"],
                "trigger_words": ["corruption index", "corruption perceptions"],
                "relationships": [],
                "field_descriptions": {},
                "field_names_readable": {},
                "field_translations": {},
                "schema": {"columns": {"country_name": {"type": "TEXT"}}},
                "i18n": {
                    "pl": {
                        "description": "Roczny indeks percepcji korupcji według kraju i roku.",
                        "keywords": ["korupcja", "indeks korupcji", "kraj"],
                        "trigger_words": ["poziom korupcji", "kraje"],
                        "field_names_readable": {},
                        "field_translations": {},
                    }
                },
            }
        ],
    }
    context_path = tmp_path / "context-pl.json"
    context_path.write_text(json.dumps(ctx, ensure_ascii=False, indent=2), encoding="utf-8")

    tool = ContextQueryTool(context_file=str(context_path))
    out = tool.query_context(query_type="search_keywords", search_term="korupcji")
    assert "corruption_perceptions_index" in out
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_legacy_search_keywords_matches_chinese_i18n_phrase(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CLOUD_DOG__SEARCH__LANGUAGE", "zh")

    ctx = {
        "database": {"description": "Test database context"},
        "tables": [
            {
                "name": "corruption_perceptions_index",
                "enabled": True,
                "title": "Corruption Perceptions Index",
                "description": "Annual corruption perceptions index data by country and year.",
                "keywords": ["corruption", "perception", "cpi"],
                "trigger_words": ["corruption index", "corruption perceptions"],
                "relationships": [],
                "field_descriptions": {},
                "field_names_readable": {},
                "field_translations": {},
                "schema": {"columns": {"country_name": {"type": "TEXT"}}},
                "i18n": {
                    "zh": {
                        "description": "按国家和年份统计的年度腐败感知指数数据。",
                        "keywords": ["腐败", "腐败指数", "国家"],
                        "trigger_words": ["腐败程度", "国家"],
                        "field_names_readable": {},
                        "field_translations": {},
                    }
                },
            }
        ],
    }
    context_path = tmp_path / "context-zh.json"
    context_path.write_text(json.dumps(ctx, ensure_ascii=False, indent=2), encoding="utf-8")

    tool = ContextQueryTool(context_file=str(context_path))
    out = tool.query_context(query_type="search_keywords", search_term="哪些国家的腐败程度最低")
    assert "corruption_perceptions_index" in out
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_scale_interpretation_detects_cpi_field_level_equals_scale(tmp_path: Path):
    context_path = _write_context(tmp_path, include_i18n=False)
    context = json.loads(context_path.read_text(encoding="utf-8"))
    table = context["tables"][0]
    table["field_descriptions"] = {
        "corruption_perception_index": (
            "Numerical score (0-100) representing perceived corruption levels, "
            "with 0=highly corrupt and 100=very clean."
        )
    }
    context_path.write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8")

    tool = ContextQueryTool(context_file=str(context_path))
    scale = tool._get_field_scale_interpretation(
        tool.context_data["tables"][0],
        "corruption_perception_index",
    )

    assert scale is not None
    assert scale["direction"] == "higher_is_better"
    assert scale["min"] == "0"
    assert scale["max"] == "100"
    assert "clean" in scale["max_meaning"].lower()
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_scale_interpretation_detects_obesity_percent_field_without_descriptions(tmp_path: Path):
    ctx = {
        "database": {"description": "Test database context"},
        "tables": [
            {
                "name": "who_obesity",
                "enabled": True,
                "description": "",
                "field_descriptions": {},
                "field_names_readable": {},
                "field_translations": {},
                "schema": {
                    "columns": {
                        "country_name": {"type": "TEXT"},
                        "iso_code": {"type": "TEXT"},
                        "percent_of_population_that_are_obese_bmi_gt_30_for_both": {"type": "DOUBLE"},
                    }
                },
            }
        ],
    }
    context_path = tmp_path / "context-obesity.json"
    context_path.write_text(json.dumps(ctx, ensure_ascii=False, indent=2), encoding="utf-8")

    context_tool = ContextQueryTool(context_file=str(context_path))
    context_scale = context_tool._get_field_scale_interpretation(
        context_tool.context_data["tables"][0],
        "percent_of_population_that_are_obese_bmi_gt_30_for_both",
    )

    structured_tool = StructuredContextTool(
        context_file=str(context_path),
        search_config={
            "language": "en",
            "stemming_enabled": False,
            "llm_fallback_enabled": False,
        },
    )
    structured_scale = structured_tool._get_field_scale_interpretation(
        structured_tool.context_data["tables"][0],
        "percent_of_population_that_are_obese_bmi_gt_30_for_both",
    )

    for scale in (context_scale, structured_scale):
        assert scale is not None
        assert scale["direction"] == "lower_is_better"
        assert scale["min"] == "0"
        assert scale["max"] == "100"
        assert "obesity" in scale["max_meaning"].lower()
