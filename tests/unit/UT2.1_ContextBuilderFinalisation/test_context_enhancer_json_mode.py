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

"""Unit tests for ContextEnhancer JSON-mode LLM calls and retry logging behavior."""

import logging
from unittest.mock import Mock

import pytest

from src.context.context_enhancer import ContextEnhancer
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")



def test_call_llm_forces_json_format_for_ollama_provider():
    enhancer = ContextEnhancer.__new__(ContextEnhancer)
    enhancer.num_predict = 256
    enhancer.num_ctx = 2048
    enhancer.timeout = 60
    enhancer.temperature = 0.0
    enhancer.model = "test-model"
    enhancer.force_json_output = True
    enhancer.force_think_false = True
    enhancer.logger = Mock()
    enhancer.llm_service = Mock()
    enhancer.llm_service.provider = "ollama"
    enhancer.llm_service.call_llm.return_value = '{"ok":true}'

    out = enhancer._call_llm("{}", table_name="demo_table")
    assert out == '{"ok":true}'

    kwargs = enhancer.llm_service.call_llm.call_args.kwargs
    assert kwargs["num_ctx"] == 2048
    assert kwargs["num_predict"] == 256
    assert kwargs["format"] == "json"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_call_llm_with_retries_logs_retry_parse_failures_at_info_not_warning():
    enhancer = ContextEnhancer.__new__(ContextEnhancer)
    enhancer.retry_count = 1
    enhancer.retry_delay = 0
    enhancer.logger = Mock()

    responses = iter(
        [
            "not json at all",
            '{"description":"Detailed table description for retry success",'
            '"keywords":["alpha","beta","gamma"],'
            '"trigger_words":["alpha trend","beta trend","gamma trend"]}',
        ]
    )
    enhancer._call_llm = lambda prompt, num_predict=None, table_name=None: next(responses)

    parsed = enhancer._call_llm_with_retries(
        base_prompt="Return JSON",
        table_name="demo_table",
        min_description_chars=20,
        min_keywords=3,
        min_triggers=3,
    )

    assert len(parsed["keywords"]) >= 3
    assert len(parsed["trigger_words"]) >= 3

    levels = [call.args[0] for call in enhancer.logger.log.call_args_list]
    assert logging.INFO in levels
    assert logging.WARNING not in levels
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_keyword_trigger_topup_uses_table_parser_and_can_reach_minimums():
    enhancer = ContextEnhancer.__new__(ContextEnhancer)
    enhancer.retry_count = 1
    enhancer.retry_delay = 0
    enhancer.logger = Mock()

    # Intentionally do NOT define _parse_llm_response; regression is that top-up
    # must use _parse_table_enhancement_response.
    enhancer._call_llm = lambda prompt, num_predict=None, table_name=None, think=None: '{"keywords":["extra keyword"],"trigger_words":["extra trigger phrase"]}'
    enhancer._parse_table_enhancement_response = lambda response: {
        "keywords": ["extra keyword"],
        "trigger_words": ["extra trigger phrase"],
    }

    parsed = {
        "description": "ok",
        "keywords": [f"kw{i}" for i in range(10)],
        "trigger_words": [f"trigger {i}" for i in range(6)],
    }

    out = enhancer._ensure_keyword_trigger_minimums(
        base_prompt="Return JSON",
        table_name="who_vaccination_prevalence",
        parsed=parsed,
        min_keywords=7,
        min_triggers=7,
    )

    assert len(out["keywords"]) >= 10
    assert len(out["trigger_words"]) >= 7
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_keyword_trigger_topup_logs_info_then_warning_on_final_failure():
    enhancer = ContextEnhancer.__new__(ContextEnhancer)
    enhancer.retry_count = 1
    enhancer.retry_delay = 0
    enhancer.logger = Mock()
    enhancer._call_llm = lambda prompt, num_predict=None, table_name=None, think=None: "not-json"

    def _raise_parse(_response):
        raise ValueError("parse failed")

    enhancer._parse_table_enhancement_response = _raise_parse

    parsed = {
        "description": "ok",
        "keywords": ["kw"],
        "trigger_words": ["tw"],
    }

    try:
        enhancer._ensure_keyword_trigger_minimums(
            base_prompt="Return JSON",
            table_name="demo_table",
            parsed=parsed,
            min_keywords=3,
            min_triggers=3,
        )
    except ValueError:
        pass

    levels = [call.args[0] for call in enhancer.logger.log.call_args_list]
    assert logging.INFO in levels
    assert logging.WARNING in levels


class _Cfg:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_keyword_trigger_topup_raises_even_when_deterministic_flag_enabled(monkeypatch):
    enhancer = ContextEnhancer.__new__(ContextEnhancer)
    enhancer.retry_count = 0
    enhancer.retry_delay = 0
    enhancer.fail_on_quality_minimums = True
    enhancer.minimum_keywords_required = 5
    enhancer.minimum_trigger_words_required = 5
    enhancer.logger = Mock()
    enhancer._call_llm = lambda prompt, num_predict=None, table_name=None, think=None: '{"keywords":[],"trigger_words":[]}'
    enhancer._parse_table_enhancement_response = lambda response: {
        "keywords": [],
        "trigger_words": [],
    }

    monkeypatch.setattr(
        "src.context.context_enhancer.get_config",
        lambda: _Cfg({"context.enhancement.gap_filling.deterministic_topup_enabled": True}),
    )

    parsed = {
        "description": "ok",
        "keywords": [
            "vaccination prevalence",
            "immunization coverage",
            "vaccine uptake",
            "coverage rate",
            "public health",
            "preventive care",
            "immunization program",
            "vaccination schedule",
            "dose completion",
            "population coverage",
        ],
        "trigger_words": [
            "vaccination trend",
            "vaccination comparison",
            "immunization insights",
            "coverage trend",
            "vaccine uptake comparison",
            "public health vaccination",
        ],
    }

    with pytest.raises(ValueError, match=r"Keyword/trigger minimums not met after top-up"):
        enhancer._ensure_keyword_trigger_minimums(
            base_prompt="Return JSON",
            table_name="who_vaccination_prevalence",
            parsed=parsed,
            min_keywords=7,
            min_triggers=7,
        )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")



def test_keyword_trigger_topup_returns_when_soft_targets_missed_but_hard_minimums_met():
    enhancer = ContextEnhancer.__new__(ContextEnhancer)
    enhancer.retry_count = 0
    enhancer.retry_delay = 0
    enhancer.fail_on_quality_minimums = False
    enhancer.minimum_keywords_required = 5
    enhancer.minimum_trigger_words_required = 5
    enhancer.logger = Mock()
    enhancer._call_llm = lambda prompt, num_predict=None, table_name=None, think=None: '{"keywords":[],"trigger_words":[]}'
    enhancer._parse_table_enhancement_response = lambda response: {
        "keywords": [],
        "trigger_words": [],
    }

    parsed = {
        "description": "ok",
        "keywords": [f"keyword {i}" for i in range(23)],
        "trigger_words": [f"trigger word {i}" for i in range(14)],
    }

    out = enhancer._ensure_keyword_trigger_minimums(
        base_prompt="Return JSON",
        table_name="demo_table",
        parsed=parsed,
        min_keywords=15,
        min_triggers=15,
    )

    assert len(out["keywords"]) == 23
    assert len(out["trigger_words"]) == 14
    enhancer.logger.warning.assert_called()
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_keyword_trigger_topup_raises_when_deterministic_fallback_disabled(monkeypatch):
    enhancer = ContextEnhancer.__new__(ContextEnhancer)
    enhancer.retry_count = 0
    enhancer.retry_delay = 0
    enhancer.fail_on_quality_minimums = True
    enhancer.minimum_keywords_required = 5
    enhancer.minimum_trigger_words_required = 5
    enhancer.logger = Mock()
    enhancer._call_llm = lambda prompt, num_predict=None, table_name=None, think=None: '{"keywords":[],"trigger_words":[]}'
    enhancer._parse_table_enhancement_response = lambda response: {
        "keywords": [],
        "trigger_words": [],
    }

    monkeypatch.setattr(
        "src.context.context_enhancer.get_config",
        lambda: _Cfg({"context.enhancement.gap_filling.deterministic_topup_enabled": False}),
    )

    parsed = {
        "description": "ok",
        "keywords": ["vaccination prevalence"] * 10,
        "trigger_words": [
            "vaccination trend",
            "vaccination comparison",
            "immunization insights",
            "coverage trend",
            "vaccine uptake comparison",
            "public health vaccination",
        ],
    }

    with pytest.raises(ValueError, match=r"Keyword/trigger minimums not met after top-up"):
        enhancer._ensure_keyword_trigger_minimums(
            base_prompt="Return JSON",
            table_name="who_vaccination_prevalence",
            parsed=parsed,
            min_keywords=7,
            min_triggers=7,
        )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")

def test_call_llm_with_retries_raises_when_quality_minimums_enabled():
    enhancer = ContextEnhancer.__new__(ContextEnhancer)
    enhancer.retry_count = 1
    enhancer.retry_delay = 0
    enhancer.fail_on_quality_minimums = True
    enhancer.logger = Mock()
    enhancer.num_predict = 1024
    enhancer.retry_max_num_predict = 4096

    responses = iter(
        [
            '{"description":"short desc", "keywords":["k1","k2","k3"], "trigger_words":["t1 t","t2 t","t3 t"]}',
            '{"description":"still short", "keywords":["k1","k2","k3"], "trigger_words":["t1 t","t2 t","t3 t"]}',
        ]
    )
    enhancer._call_llm = lambda prompt, num_predict=None, table_name=None: next(responses)
    enhancer._parse_table_enhancement_response = lambda response: __import__("json").loads(response)

    with pytest.raises(RuntimeError, match=r"LLM description failed after"):
        enhancer._call_llm_with_retries(
            base_prompt="Return JSON",
            table_name="average_sleep_duration",
            min_description_chars=400,
            min_keywords=7,
            min_triggers=7,
        )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")

def test_keyword_trigger_topup_avoids_repeated_duplicate_attempts():
    enhancer = ContextEnhancer.__new__(ContextEnhancer)
    enhancer.retry_count = 2
    enhancer.retry_delay = 0
    enhancer.num_predict = 1024
    enhancer.retry_max_num_predict = 4096
    enhancer.logger = Mock()

    call_prompts = []

    def _mock_call(prompt, num_predict=None, table_name=None, think=None):
        call_prompts.append(prompt)
        if "Previously rejected trigger_words (forbidden): none" in prompt:
            return '{"keywords": ["cancer epidemiology"], "trigger_words": ["assess cancer health outcomes globally"]}'
        return '{"keywords": ["oncology incidence patterns"], "trigger_words": ["which populations show highest incidence"]}'

    enhancer._call_llm = _mock_call
    enhancer._parse_table_enhancement_response = lambda response: __import__("json").loads(response)

    parsed = {
        "description": "ok",
        "keywords": [f"keyword {i}" for i in range(16)],
        "trigger_words": [
            "how many new cancer cases are diagnosed globally",
            "what is the age standardised rate of cancer in a country",
            "compare cancer rates between countries",
            "include non-melanoma skin cancer in cancer statistics",
            "exclude non-melanoma skin cancer from cancer data",
            "cancer incidence by region",
            "global cancer trends over time",
            "how does cancer affect different populations",
            "what is the cancer burden in a specific country",
            "analyze cancer diagnosis numbers worldwide",
            "understand cancer rates across demographics",
            "compare age standardised cancer rates",
            "track new cancer cases annually",
            "assess cancer health outcomes globally",
        ],
    }

    out = enhancer._ensure_keyword_trigger_minimums(
        base_prompt="table context for cancer incidence",
        table_name="cancer_incidence",
        parsed=parsed,
        min_keywords=15,
        min_triggers=15,
    )

    assert len(out["trigger_words"]) >= 15
    assert len(call_prompts) >= 2
    assert any("Previously rejected trigger_words (forbidden): assess cancer health outcomes globally" in p for p in call_prompts)
