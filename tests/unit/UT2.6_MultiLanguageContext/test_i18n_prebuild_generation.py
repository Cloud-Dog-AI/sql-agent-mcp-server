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

"""Unit tests for i18n prebuild robustness and keyword top-up behavior."""

from unittest.mock import Mock, patch

from src.database.context_builder import ContextBuilder
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]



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


def _make_builder(llm_service: Mock) -> ContextBuilder:
    builder = ContextBuilder.__new__(ContextBuilder)
    builder.logger = Mock()
    builder.llm_service = llm_service
    return builder
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_extract_json_dict_handles_fenced_json_with_trailing_text():
    builder = _make_builder(Mock())
    raw = '```json\n{"description":"ok","keywords":["a"],"trigger_words":["b"]}\n```\nextra text'
    parsed = builder._extract_json_dict(raw)
    assert parsed["description"] == "ok"
    assert parsed["keywords"] == ["a"]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


@patch("src.database.context_builder.get_config")
def test_prebuild_table_i18n_tops_up_missing_terms(mock_get_config):
    mock_get_config.return_value = _DotConfig(
        {
            "context": {"enhancement": {"llm_json_format": "json"}},
            "llm": {"retry_delay": 0},
        }
    )

    llm = Mock()
    llm.call_llm.side_effect = [
        # Initial translation output misses keyword/trigger minimums.
        (
            '{"description":"Descripcion extensa para pruebas de generacion i18n",'
            '"keywords":["resiliencia","indice","metricas"],'
            '"trigger_words":["indice resiliencia","metricas relacionadas","tendencia resiliencia"]}'
        ),
        # Targeted top-up provides additional unique terms.
        (
            '{"keywords":["estabilidad","vulnerabilidad","capacidad de recuperacion"],'
            '"trigger_words":["riesgo estructural","desempeno comparativo","capacidad de respuesta"]}'
        ),
    ]

    builder = _make_builder(llm)
    table = {
        "name": "state_resilience_index_and_related_metrics",
        "description": "State resilience metrics with related indicators by country and period.",
        "keywords": ["resilience", "index", "metrics", "state indicators"],
        "trigger_words": ["resilience index", "related metrics", "state resilience"],
    }

    block = builder._prebuild_table_i18n(
        table,
        "es",
        timeout_seconds=120,
        min_keywords=5,
        min_trigger_words=5,
        retry_count=2,
    )

    assert len(block["keywords"]) >= 5
    assert len(block["trigger_words"]) >= 5
    assert block["description"]

    assert llm.call_llm.call_count == 2
    first_kwargs = llm.call_llm.call_args_list[0].kwargs
    second_kwargs = llm.call_llm.call_args_list[1].kwargs
    assert first_kwargs["format"] == "json"
    assert second_kwargs["format"] == "json"
    assert first_kwargs["think"] is False
    assert second_kwargs["think"] is False
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")

@patch("src.database.context_builder.get_config")
def test_prebuild_table_i18n_uses_source_fallback_after_retry_exhaustion(mock_get_config):
    mock_get_config.return_value = _DotConfig(
        {
            "context": {"enhancement": {"llm_json_format": "json"}},
            "llm": {"retry_delay": 0},
            "languages": {"prebuild_source_fallback_enabled": True},
        }
    )

    llm = Mock()
    llm.call_llm.return_value = (
        '{"description":"desc corta",'
        '"keywords":["solo"],'
        '"trigger_words":["muy corto"]}'
    )

    builder = _make_builder(llm)
    table = {
        "name": "environmental_vulnerability_notre_dame",
        "description": "Environmental vulnerability indicators across countries and years.",
        "keywords": ["environmental vulnerability", "climate resilience", "exposure index", "adaptation readiness", "risk profile"],
        "trigger_words": [
            "environmental vulnerability trend",
            "climate resilience comparison",
            "adaptation readiness by country",
            "risk profile indicators",
            "vulnerability index analysis",
        ],
    }

    block = builder._prebuild_table_i18n(
        table,
        "es",
        timeout_seconds=30,
        min_keywords=5,
        min_trigger_words=5,
        retry_count=1,
    )

    assert block["description"] == table["description"]
    assert len(block["keywords"]) >= 5
    assert len(block["trigger_words"]) >= 5
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


@patch("src.database.context_builder.get_config")
def test_prebuild_table_i18n_raises_when_source_fallback_disabled(mock_get_config):
    mock_get_config.return_value = _DotConfig(
        {
            "context": {"enhancement": {"llm_json_format": "json"}},
            "llm": {"retry_delay": 0},
            "languages": {"prebuild_source_fallback_enabled": False},
        }
    )

    llm = Mock()
    llm.call_llm.return_value = (
        '{"description":"desc corta",'
        '"keywords":["solo"],'
        '"trigger_words":["muy corto"]}'
    )

    builder = _make_builder(llm)
    table = {
        "name": "environmental_vulnerability_notre_dame",
        "description": "short",
        "keywords": ["only one"],
        "trigger_words": ["only one"],
    }

    try:
        builder._prebuild_table_i18n(
            table,
            "es",
            timeout_seconds=30,
            min_keywords=5,
            min_trigger_words=5,
            retry_count=1,
        )
        raised = False
    except RuntimeError as exc:
        raised = True
        assert "Failed to generate i18n.es" in str(exc)

    assert raised
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")

@patch("src.database.context_builder.get_config")
def test_prebuild_table_i18n_source_fallback_only_bypasses_llm(mock_get_config):
    mock_get_config.return_value = _DotConfig(
        {
            "context": {"enhancement": {"llm_json_format": "json"}},
            "llm": {"retry_delay": 0},
            "languages": {"prebuild_source_fallback_only": True},
        }
    )

    llm = Mock()
    builder = _make_builder(llm)
    table = {
        "name": "who_vaccination_prevalence",
        "description": "Vaccination prevalence indicators across countries and years.",
        "keywords": [
            "vaccination prevalence",
            "immunization coverage",
            "vaccine uptake",
            "public health",
            "preventive care",
        ],
        "trigger_words": [
            "vaccination trend",
            "vaccination comparison",
            "immunization insights",
            "coverage by country",
            "vaccine uptake analysis",
        ],
    }

    block = builder._prebuild_table_i18n(
        table,
        "es",
        timeout_seconds=120,
        min_keywords=5,
        min_trigger_words=5,
        retry_count=3,
    )

    assert block["description"] == table["description"]
    assert block["keywords"] == table["keywords"]
    assert block["trigger_words"] == table["trigger_words"]
    llm.call_llm.assert_not_called()
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


@patch("src.database.context_builder.get_config")
def test_prebuild_table_i18n_does_not_force_think_when_disabled(mock_get_config):
    mock_get_config.return_value = _DotConfig(
        {
            "context": {"enhancement": {"llm_json_format": "json"}},
            "llm": {"retry_delay": 0},
            "languages": {"prebuild_force_think_false": False},
        }
    )

    llm = Mock()
    llm.call_llm.return_value = (
        '{"description":"Descripcion extensa para pruebas de generacion i18n",'
        '"keywords":["resiliencia","indice","metricas","estabilidad","riesgo"],'
        '"trigger_words":["indice resiliencia","metricas relacionadas","riesgo estructural","capacidad de respuesta","analisis comparativo"]}'
    )

    builder = _make_builder(llm)
    table = {
        "name": "state_resilience_index_and_related_metrics",
        "description": "State resilience metrics with related indicators by country and period.",
        "keywords": ["resilience", "index", "metrics", "state indicators", "stability"],
        "trigger_words": ["resilience index", "related metrics", "state resilience", "structural risk", "response capacity"],
    }

    builder._prebuild_table_i18n(
        table,
        "es",
        timeout_seconds=120,
        min_keywords=5,
        min_trigger_words=5,
        retry_count=1,
    )

    kwargs = llm.call_llm.call_args.kwargs
    assert kwargs["format"] == "json"
    assert "think" not in kwargs
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


@patch("src.database.context_builder.get_config")
def test_prebuild_table_i18n_bounds_prompt_and_output_description_lengths(mock_get_config):
    mock_get_config.return_value = _DotConfig(
        {
            "context": {"enhancement": {"llm_json_format": "json"}},
            "llm": {"retry_delay": 0},
            "languages": {
                "prebuild_source_description_max_chars": 80,
                "prebuild_output_description_max_chars": 60,
            },
        }
    )

    llm = Mock()
    llm.call_llm.return_value = (
        '{"description":"' + ("descripcion muy larga " * 20) + '",' 
        '"keywords":["resiliencia","indice","metricas","estabilidad","riesgo"],' 
        '"trigger_words":["indice resiliencia","metricas relacionadas","riesgo estructural","capacidad de respuesta","analisis comparativo"]}'
    )

    builder = _make_builder(llm)
    src_description = (
        "Esta descripcion contiene mucho detalle para pruebas unitarias y no debe pasar completa al prompt "
        "TAILMARKER"
    )
    table = {
        "name": "state_resilience_index_and_related_metrics",
        "description": src_description,
        "keywords": ["resilience", "index", "metrics", "state indicators", "stability"],
        "trigger_words": ["resilience index", "related metrics", "state resilience", "structural risk", "response capacity"],
    }

    block = builder._prebuild_table_i18n(
        table,
        "es",
        timeout_seconds=120,
        min_keywords=5,
        min_trigger_words=5,
        retry_count=1,
    )

    prompt = llm.call_llm.call_args.kwargs["prompt"]
    assert "TAILMARKER" not in prompt
    assert len(block["description"]) <= 60
import pytest

