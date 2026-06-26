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
UT2.1.5 - Enhanced Deduplication Scoring Tests

Scope:
- Unit-level verification of ContextBuilder's ambiguity/deduplication pass on synthetic tables.

RULES.md alignment:
- No hardcoded URLs/ports/keys/timeouts
- No hardcoded filesystem paths (use tmp_path)
- Deterministic: does not depend on a live DB/LLM
"""

from __future__ import annotations

import logging
from typing import Dict, List

import pytest

from src.database.context_builder import ContextBuilder
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]



class _FakeDBManager:
    def get_dialect(self) -> str:  # ContextBuilder may query dialect
        return "mysql"


@pytest.fixture()
def builder(tmp_path) -> ContextBuilder:
    logger = logging.getLogger("UT2.1.5")
    return ContextBuilder(db_manager=_FakeDBManager(), cache_folder=str(tmp_path), llm_client=None, logger=logger)


def _count_occurrences(tables: List[Dict], field: str, token: str) -> int:
    token_l = token.strip().lower()
    n = 0
    for t in tables:
        for item in (t.get(field) or []):
            if isinstance(item, str) and item.strip().lower() == token_l:
                n += 1
    return n
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_same_table_duplicates_removed(builder: ContextBuilder):
    tables = [
        {
            "name": "table_a",
            "description": "A table about health metrics and outcomes.",
            "title": "Table A",
            "keywords": ["health metrics", "health metrics", "population health"],
            "trigger_words": ["health metrics", "health metrics"],
            "schema": {"columns": {"col_a": {}, "col_b": {}}},
            "metadata": {},
        }
    ]

    builder._resolve_keyword_ambiguities_comprehensive(tables)

    assert _count_occurrences(tables, "keywords", "health metrics") == 1
    assert _count_occurrences(tables, "trigger_words", "health metrics") == 1
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_2_tables_close_overlap_keyword_dedup(builder: ContextBuilder):
    tables = [
        {
            "name": "table_health_metrics",
            "description": "Health metrics and statistics for population analysis.",
            "title": "Health Metrics",
            "keywords": ["health metrics", "population health"],
            "trigger_words": [],
            "schema": {"columns": {"health_index": {}, "population": {}}},
            "metadata": {},
        },
        {
            "name": "table_health_statistics",
            "description": "Health data and metrics for statistical analysis.",
            "title": "Health Statistics",
            "keywords": ["health metrics", "statistical data"],
            "trigger_words": [],
            "schema": {"columns": {"health_score": {}, "metrics": {}}},
            "metadata": {},
        },
    ]

    builder._resolve_keyword_ambiguities_comprehensive(tables)

    assert _count_occurrences(tables, "keywords", "health metrics") == 1
    assert len(tables[0].get("keywords") or []) >= 1
    assert len(tables[1].get("keywords") or []) >= 1
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_2_tables_sparse_overlap_generic_keyword_dedup(builder: ContextBuilder):
    tables = [
        {
            "name": "table_economic_indicators",
            "description": "Economic data and trends for financial analysis.",
            "title": "Economic Indicators",
            "keywords": ["data trends", "economic growth"],
            "trigger_words": [],
            "schema": {"columns": {"gdp": {}, "inflation": {}}},
            "metadata": {"source": "source_a"},
        },
        {
            "name": "table_health_indicators",
            "description": "Health data and trends for medical analysis.",
            "title": "Health Indicators",
            "keywords": ["data trends", "health metrics"],
            "trigger_words": [],
            "schema": {"columns": {"mortality": {}, "disease": {}}},
            "metadata": {"source": "source_b"},
        },
    ]

    builder._resolve_keyword_ambiguities_comprehensive(tables)

    assert _count_occurrences(tables, "keywords", "data trends") == 1
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_3_tables_keyword_dedup(builder: ContextBuilder):
    tables = [
        {
            "name": "table_a_democracy",
            "description": "Democracy and governance metrics for analysis.",
            "title": "Democracy A",
            "keywords": ["democracy"],
            "trigger_words": ["democracy index"],
            "schema": {"columns": {"democracy_score": {}}},
            "metadata": {},
        },
        {
            "name": "table_b_media",
            "description": "Media freedom and press metrics.",
            "title": "Media B",
            "keywords": ["media freedom", "democracy"],
            "trigger_words": ["press freedom"],
            "schema": {"columns": {"press_score": {}}},
            "metadata": {},
        },
        {
            "name": "table_c_politics",
            "description": "Political institutions and democracy indicators.",
            "title": "Politics C",
            "keywords": ["democracy"],
            "trigger_words": [],
            "schema": {"columns": {"political_score": {}}},
            "metadata": {},
        },
    ]

    builder._resolve_keyword_ambiguities_comprehensive(tables)

    assert _count_occurrences(tables, "keywords", "democracy") == 1
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_4_tables_right_outcome_keeps_best_match(builder: ContextBuilder):
    keyword = "contraceptive prevalence"
    tables = [
        {
            "name": "contraceptive_prevalence_data",
            "description": "Contraceptive prevalence and family planning indicators.",
            "title": "Contraceptive Prevalence",
            "keywords": [keyword, "family planning"],
            "trigger_words": [],
            "schema": {"columns": {"contraceptive_rate": {}, "prevalence": {}}},
            "metadata": {"source": "source_health"},
        },
        {
            "name": "table_health_access",
            "description": "Healthcare access metrics and coverage.",
            "title": "Health Access",
            "keywords": [keyword],
            "trigger_words": [],
            "schema": {"columns": {"access_score": {}}},
            "metadata": {},
        },
        {
            "name": "table_economic_data",
            "description": "Economic indicators and growth metrics.",
            "title": "Economic Data",
            "keywords": [keyword],
            "trigger_words": [],
            "schema": {"columns": {"gdp": {}}},
            "metadata": {},
        },
        {
            "name": "table_governance_metrics",
            "description": "Governance and institutions metrics.",
            "title": "Governance Metrics",
            "keywords": [keyword],
            "trigger_words": [],
            "schema": {"columns": {"governance_score": {}}},
            "metadata": {},
        },
    ]

    builder._resolve_keyword_ambiguities_comprehensive(tables)

    assert _count_occurrences(tables, "keywords", keyword) == 1
    keeper = next((t for t in tables if keyword in (t.get("keywords") or [])), None)
    assert keeper is not None
    assert keeper.get("name") == "contraceptive_prevalence_data"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_word_boundary_matching_dedup(builder: ContextBuilder):
    # Ensure word-boundary matching doesn't retain duplicates across tables
    tables = [
        {
            "name": "table_regional_data",
            "description": "Regional data analysis and regional trends.",
            "title": "Regional Data",
            "keywords": ["region"],
            "trigger_words": [],
            "schema": {"columns": {}},
            "metadata": {},
        },
        {
            "name": "table_region_specific",
            "description": "Region-specific information and data.",
            "title": "Region Specific",
            "keywords": ["region"],
            "trigger_words": [],
            "schema": {"columns": {}},
            "metadata": {},
        },
    ]

    builder._resolve_keyword_ambiguities_comprehensive(tables)
    assert _count_occurrences(tables, "keywords", "region") == 1
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cross_table_conflict_repair_preserves_keyword_minimum(builder: ContextBuilder):
    tables = [
        {
            "name": "alpha_customer_retention",
            "description": "Customer retention analytics with renewal and loyalty measures.",
            "title": "Alpha Customer Retention",
            "keywords": [
                "shared insight",
                "customer retention",
                "renewal rate",
                "loyalty score",
                "subscriber churn",
            ],
            "trigger_words": [
                "customer retention trend",
                "renewal rate analysis",
                "loyalty score review",
                "subscriber churn summary",
                "retention performance view",
            ],
            "schema": {
                "columns": {
                    "customer_segment": {},
                    "renewal_rate": {},
                    "loyalty_score": {},
                }
            },
            "metadata": {},
        },
        {
            "name": "beta_market_performance",
            "description": "Market performance metrics with revenue and margin indicators.",
            "title": "Beta Market Performance",
            "keywords": [
                "shared insight",
                "market performance",
                "revenue growth",
                "sales trend",
                "profit margin",
            ],
            "trigger_words": [
                "market performance trend",
                "revenue growth review",
                "sales trend analysis",
                "profit margin summary",
                "performance indicator view",
            ],
            "schema": {
                "columns": {
                    "market_segment": {},
                    "revenue_growth": {},
                    "profit_margin": {},
                }
            },
            "metadata": {},
        },
    ]

    builder._resolve_cross_table_keyword_conflicts(tables)

    assert _count_occurrences(tables, "keywords", "shared insight") == 1
    repaired = next(t for t in tables if "shared insight" not in (t.get("keywords") or []))
    assert len(repaired.get("keywords") or []) >= 5
    assert "shared insight" in (repaired.get("_removed_keywords") or [])
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_title_match_biases_keeper(builder: ContextBuilder):
    keyword = "health metrics"
    tables = [
        {
            "name": "table_health_metrics",
            "description": "General health data and statistics.",
            "title": "Health Metrics",
            "keywords": [keyword],
            "trigger_words": [],
            "schema": {"columns": {}},
            "metadata": {},
        },
        {
            "name": "table_medical_data",
            "description": "Health metrics and medical information.",
            "title": "Medical Data",
            "keywords": [keyword],
            "trigger_words": [],
            "schema": {"columns": {}},
            "metadata": {},
        },
    ]

    builder._resolve_keyword_ambiguities_comprehensive(tables)

    assert _count_occurrences(tables, "keywords", keyword) == 1
    keeper = next((t for t in tables if keyword in (t.get("keywords") or [])), None)
    assert keeper is not None
    assert keeper.get("name") == "table_health_metrics"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_table_name_token_overlap_biases_keeper(builder: ContextBuilder):
    keyword = "diabetes rates"
    tables = [
        {
            "name": "table_diabetes_prevalence",
            "description": "Health data on diabetes prevalence and outcomes.",
            "title": "Diabetes Prevalence",
            "keywords": [keyword],
            "trigger_words": [],
            "schema": {"columns": {"diabetes_rate": {}, "prevalence": {}}},
            "metadata": {},
        },
        {
            "name": "table_economic_growth",
            "description": "Economic indicators and growth rates.",
            "title": "Economic Growth",
            "keywords": [keyword],
            "trigger_words": [],
            "schema": {"columns": {"gdp": {}}},
            "metadata": {},
        },
    ]

    builder._resolve_keyword_ambiguities_comprehensive(tables)

    assert _count_occurrences(tables, "keywords", keyword) == 1
    keeper = next((t for t in tables if keyword in (t.get("keywords") or [])), None)
    assert keeper is not None
    assert keeper.get("name") == "table_diabetes_prevalence"
