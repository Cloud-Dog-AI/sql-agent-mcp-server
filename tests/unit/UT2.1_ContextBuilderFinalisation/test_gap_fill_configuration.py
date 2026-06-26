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
UT2.1.6 - Gap Fill Configuration Tests

Purpose:
- Ensure gap-filling prompt construction is configuration-driven (defaults.yaml + env overrides),
  not hardcoded.

RULES.md alignment:
- No hardcoded paths (use tmp_path)
- No hardcoded timeouts (use config/env)
- Deterministic: validates prompt rendering only (no DB/LLM calls)
"""

from __future__ import annotations

import logging

import pytest

from src.config import get_config
from src.database.context_builder import ContextBuilder
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]



class _FakeDBManager:
    def get_dialect(self) -> str:
        return "mysql"


def _make_builder(tmp_path) -> ContextBuilder:
    logger = logging.getLogger("UT2.1.6")
    return ContextBuilder(db_manager=_FakeDBManager(), cache_folder=str(tmp_path), llm_client=None, logger=logger)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_prompt_template_and_description_max_length(monkeypatch, tmp_path):
    # Override prompt template and truncation length via env vars
    monkeypatch.setenv(
        "CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__PROMPT_TEMPLATE",
        "DESC={description}|NEEDS_KW={needs_keywords}|NEEDS_TW={needs_trigger_words}|EX={examples_section}",
    )
    monkeypatch.setenv("CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__DESCRIPTION_MAX_LENGTH", "10")
    monkeypatch.setenv("CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__INCLUDE_EXAMPLES", "false")

    # Force reload so ContextBuilder sees the updated config
    get_config(reload=True)

    builder = _make_builder(tmp_path)
    table = {
        "name": "table_a",
        "description": "abcdefghijklmnopqrstuvwxyz",
        "schema": {"columns": {"col_a": {"type": "INT"}}},
        "keywords": ["kw1", "kw2"],
        "trigger_words": ["tw1"],
    }
    forbidden = {"keywords": set(), "trigger_words": set()}
    prompt = builder._build_gap_filling_prompt(table, forbidden, needs_keywords=2, needs_trigger_words=3, max_forbidden_list_size=50)

    assert "DESC=abcdefghij" in prompt  # truncated to 10 chars
    assert "NEEDS_KW=2" in prompt
    assert "NEEDS_TW=3" in prompt
    assert "EX=" in prompt  # examples_section present but empty
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_current_keywords_display_limit(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__PROMPT_TEMPLATE",
        "CURRENT={current_keywords_list}",
    )
    monkeypatch.setenv("CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__CURRENT_KEYWORDS_DISPLAY_LIMIT", "1")
    get_config(reload=True)

    builder = _make_builder(tmp_path)
    table = {
        "name": "table_a",
        "description": "desc",
        "schema": {"columns": {}},
        "keywords": ["first_kw", "second_kw", "third_kw"],
        "trigger_words": [],
    }
    forbidden = {"keywords": set(), "trigger_words": set()}
    prompt = builder._build_gap_filling_prompt(table, forbidden, needs_keywords=1, needs_trigger_words=0, max_forbidden_list_size=50)

    # Should include only the first keyword due to display limit
    assert prompt == "CURRENT=first_kw"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_examples_section_included_when_enabled(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__PROMPT_TEMPLATE",
        "EXAMPLES={examples_section}",
    )
    monkeypatch.setenv("CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__INCLUDE_EXAMPLES", "true")
    monkeypatch.setenv("CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__EXAMPLE_KEYWORDS", "KW_EXAMPLE")
    monkeypatch.setenv("CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__EXAMPLE_TRIGGER_WORDS", "TW_EXAMPLE")
    get_config(reload=True)

    builder = _make_builder(tmp_path)
    table = {
        "name": "table_a",
        "description": "desc",
        "schema": {"columns": {}},
        "keywords": [],
        "trigger_words": [],
    }
    forbidden = {"keywords": set(), "trigger_words": set()}
    prompt = builder._build_gap_filling_prompt(table, forbidden, needs_keywords=1, needs_trigger_words=1, max_forbidden_list_size=50)

    assert prompt == "EXAMPLES=KW_EXAMPLE\n\nTW_EXAMPLE"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_current_trigger_words_display_limit(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__PROMPT_TEMPLATE",
        "CURRENT_TW={current_trigger_words_list}",
    )
    monkeypatch.setenv("CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__CURRENT_TRIGGER_WORDS_DISPLAY_LIMIT", "1")
    get_config(reload=True)

    builder = _make_builder(tmp_path)
    table = {
        "name": "table_a",
        "description": "desc",
        "schema": {"columns": {}},
        "keywords": [],
        "trigger_words": ["first_tw", "second_tw"],
    }
    forbidden = {"keywords": set(), "trigger_words": set()}
    prompt = builder._build_gap_filling_prompt(table, forbidden, needs_keywords=0, needs_trigger_words=1, max_forbidden_list_size=50)

    assert prompt == "CURRENT_TW=first_tw"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llm_json_format_honours_model_override(monkeypatch, tmp_path):
    monkeypatch.setenv("CLOUD_DOG__LLM__MODEL", "qwen3:14b")
    monkeypatch.setenv("CLOUD_DOG__LLM__FORMAT", "json")
    monkeypatch.setenv("CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_RESPONSE_FORMAT", "off")
    monkeypatch.setenv("CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_THINK", "false")
    get_config(reload=True)

    builder = _make_builder(tmp_path)

    assert builder._get_llm_json_format() is None
    assert builder._resolve_optional_bool(builder._get_model_override("qwen3:14b", "json_think")) is False
