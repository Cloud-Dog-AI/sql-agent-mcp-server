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

"""Unit tests for SQLAgent JSON response format override resolution."""

import logging
from unittest.mock import Mock

from src.agent.sql_agent import SQLAgent
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")



def test_resolve_json_response_format_keeps_explicit_json() -> None:
    assert SQLAgent._resolve_json_response_format("json") == "json"
    assert SQLAgent._resolve_json_response_format("  json  ") == "json"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_resolve_json_response_format_disables_when_empty_or_off() -> None:
    for value in (None, "", "   ", "none", "null", "off", "false", "FALSE"):
        assert SQLAgent._resolve_json_response_format(value) is None
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_resolve_optional_bool_parses_expected_values() -> None:
    assert SQLAgent._resolve_optional_bool(True) is True
    assert SQLAgent._resolve_optional_bool(False) is False
    assert SQLAgent._resolve_optional_bool(" yes ") is True
    assert SQLAgent._resolve_optional_bool("OFF") is False
    assert SQLAgent._resolve_optional_bool("maybe") is None
    assert SQLAgent._resolve_optional_bool(None) is None
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_sql_generation_payload_contract_validation() -> None:
    assert SQLAgent._sql_generation_payload_is_valid({"decision": "cannot_answer", "sql_query": None}) is True
    assert SQLAgent._sql_generation_payload_is_valid({"decision": "generate_sql", "sql_query": "SELECT 1"}) is True
    assert SQLAgent._sql_generation_payload_is_valid({"sql_query": "SELECT 1"}) is True
    assert SQLAgent._sql_generation_payload_is_valid({}) is False
    assert SQLAgent._sql_generation_payload_is_valid({"decision": "generate_sql", "sql_query": ""}) is False
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_sql_generation_contract_retry_recovers_from_empty_object() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_sql_generation_contract_retry")
    agent.llm_service = Mock()
    agent.llm_service.call_llm.return_value = '{"decision":"generate_sql","sql_query":"SELECT 1","thinking":{},"confidence":"high"}'

    sql_data, final_response = agent._enforce_sql_generation_json_contract(
        sql_response="{}",
        sql_gen_prompt="Generate SQL",
        model="qwen3:14b",
        phase3_timeout=60,
        phase3_num_predict=1024,
        options={},
        json_response_format="json",
        json_think=False,
        contract_retries=1,
        retry_temperature=0.0,
        job_id="JOB-TEST",
    )

    assert sql_data is not None
    assert sql_data.get("sql_query") == "SELECT 1"
    assert "SELECT 1" in final_response
    assert agent.llm_service.call_llm.call_count == 1
    called_prompt = agent.llm_service.call_llm.call_args.kwargs.get("prompt", "")
    assert "CRITICAL OUTPUT CONTRACT" in called_prompt
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_sql_generation_contract_retry_fails_after_limit() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_sql_generation_contract_retry_limit")
    agent.llm_service = Mock()
    agent.llm_service.call_llm.return_value = "{}"

    sql_data, final_response = agent._enforce_sql_generation_json_contract(
        sql_response="{}",
        sql_gen_prompt="Generate SQL",
        model="qwen3:14b",
        phase3_timeout=60,
        phase3_num_predict=1024,
        options={},
        json_response_format="json",
        json_think=False,
        contract_retries=2,
        retry_temperature=0.0,
        job_id="JOB-TEST",
    )

    assert sql_data is None
    assert final_response == "{}"
    assert agent.llm_service.call_llm.call_count == 2
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_autofix_join_keys_rewrites_row_index_joins_to_entity_codes() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_autofix_join_keys_row_index")
    agent.context = {
        "tables": [
            {
                "name": "gallup_world_happiness_index",
                "schema": {
                    "columns": {
                        "row_index": {"type": "BIGINT"},
                        "country_name": {"type": "TEXT"},
                        "iso_code": {"type": "TEXT"},
                        "year": {"type": "BIGINT"},
                    }
                },
            },
            {
                "name": "corruption_perceptions_index",
                "schema": {
                    "columns": {
                        "row_index": {"type": "BIGINT"},
                        "country_name": {"type": "TEXT"},
                        "iso_code": {"type": "TEXT"},
                        "year": {"type": "BIGINT"},
                    }
                },
            },
            {
                "name": "who_universal_health_coverage_index",
                "schema": {
                    "columns": {
                        "row_index": {"type": "BIGINT"},
                        "country_name": {"type": "TEXT"},
                        "iso_code": {"type": "TEXT"},
                        "year": {"type": "BIGINT"},
                    }
                },
            },
        ]
    }

    sql = (
        "SELECT g.country_name, g.world_happiness_index, c.corruption_perception_index "
        "FROM gallup_world_happiness_index g "
        "JOIN corruption_perceptions_index c ON g.row_index = c.row_index AND g.year = c.year "
        "JOIN who_universal_health_coverage_index w ON g.row_index = w.row_index AND g.year = w.year "
        "WHERE g.country_name = 'Germany'"
    )

    fixed_sql, changed = agent._autofix_join_keys(sql, job_id="JOB-TEST")

    assert changed is True
    assert "g.iso_code = c.iso_code" in fixed_sql
    assert "g.iso_code = w.iso_code" in fixed_sql
    assert "g.year = c.year" in fixed_sql
    assert "g.year = w.year" in fixed_sql
    assert "g.row_index = c.row_index" not in fixed_sql
    assert "g.row_index = w.row_index" not in fixed_sql
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_strip_temporal_equalities_preserves_latest_filters_per_table() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_strip_temporal_equalities")
    agent.context = {
        "tables": [
            {
                "name": "gallup_world_happiness_index",
                "schema": {"columns": {"iso_code": {"type": "TEXT"}, "year": {"type": "BIGINT"}}},
            },
            {
                "name": "corruption_perceptions_index",
                "schema": {"columns": {"iso_code": {"type": "TEXT"}, "year": {"type": "BIGINT"}}},
            },
            {
                "name": "who_universal_health_coverage_index",
                "schema": {"columns": {"iso_code": {"type": "TEXT"}, "year": {"type": "BIGINT"}}},
            },
        ]
    }

    sql = (
        "SELECT g.country_name, g.world_happiness_index, c.corruption_perception_index "
        "FROM gallup_world_happiness_index g "
        "JOIN corruption_perceptions_index c ON g.iso_code = c.iso_code AND g.year = c.year "
        "JOIN who_universal_health_coverage_index w ON g.iso_code = w.iso_code AND g.year = w.year "
        "WHERE g.country_name = 'Germany' "
        "AND g.year = (SELECT MAX(year) FROM gallup_world_happiness_index WHERE country_name = 'Germany') "
        "AND c.year = (SELECT MAX(year) FROM corruption_perceptions_index WHERE country_name = 'Germany') "
        "AND w.year = (SELECT MAX(year) FROM who_universal_health_coverage_index WHERE country_name = 'Germany')"
    )

    fixed_sql = agent._strip_temporal_equalities_only(sql)

    assert "g.iso_code = c.iso_code" in fixed_sql
    assert "g.iso_code = w.iso_code" in fixed_sql
    assert "g.year = c.year" not in fixed_sql
    assert "g.year = w.year" not in fixed_sql
    assert "g.year = (SELECT MAX(year) FROM gallup_world_happiness_index" in fixed_sql
    assert "c.year = (SELECT MAX(year) FROM corruption_perceptions_index" in fixed_sql
    assert "w.year = (SELECT MAX(year) FROM who_universal_health_coverage_index" in fixed_sql
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_ensure_derived_table_aliases_adds_aliases_for_mariadb_union_subqueries() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_ensure_derived_table_aliases")

    sql = (
        "SELECT 'annual_per_capita_consumption_of_sugar_and_sweeteners' AS table_name, "
        "COUNT(row_index) AS record_count "
        "FROM (SELECT * FROM annual_per_capita_consumption_of_sugar_and_sweeteners "
        "WHERE year = (SELECT MAX(year) FROM annual_per_capita_consumption_of_sugar_and_sweeteners)) "
        "UNION ALL "
        "SELECT 'countries' AS table_name, COUNT(country_code) AS record_count FROM countries"
    )

    fixed_sql = agent._ensure_derived_table_aliases(sql, job_id="JOB-TEST")

    assert "FROM (SELECT * FROM annual_per_capita_consumption_of_sugar_and_sweeteners" in fixed_sql
    assert ") AS derived_1 UNION ALL" in fixed_sql
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_ensure_derived_table_aliases_preserves_existing_alias() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_ensure_derived_table_aliases_existing")

    sql = (
        "SELECT latest.country_name "
        "FROM (SELECT * FROM corruption_perceptions_index WHERE year = 2024) AS latest "
        "WHERE latest.country_name IS NOT NULL"
    )

    fixed_sql = agent._ensure_derived_table_aliases(sql, job_id="JOB-TEST")

    assert fixed_sql == sql
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_prepare_sql_for_execution_fixes_preprod_mariadb_union_subqueries() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_prepare_sql_for_execution")

    sql = (
        "SELECT 'annual_per_capita_consumption_of_sugar_and_sweeteners' AS table_name, "
        "COUNT(row_index) AS annual_per_capita_consumption_of_sugar_and_sweeteners_count FROM "
        "(SELECT * FROM annual_per_capita_consumption_of_sugar_and_sweeteners "
        "WHERE year = (SELECT MAX(year) FROM annual_per_capita_consumption_of_sugar_and_sweeteners)) "
        "UNION ALL SELECT 'countries' AS table_name, COUNT(country_code) AS countries_count FROM countries "
        "UNION ALL SELECT 'un_population_projections_2025' AS table_name, "
        "COUNT(row_index) AS un_population_projections_2025_count "
        "FROM (SELECT * FROM un_population_projections_2025 "
        "WHERE year = (SELECT MAX(year) FROM un_population_projections_2025)) "
        "UNION ALL SELECT 'who_absence_from_work' AS table_name, COUNT(row_index) AS who_absence_from_work_count "
        "FROM (SELECT * FROM who_absence_from_work WHERE year = (SELECT MAX(year) FROM who_absence_from_work)) "
        "UNION ALL SELECT 'access_logs' AS table_name, COUNT(id) AS access_logs_count "
        "FROM access_logs WHERE table_name IS NOT NULL;"
    )

    fixed_sql = agent._prepare_sql_for_execution(sql, job_id="JOB-TEST")

    assert ") AS derived_1 UNION ALL" in fixed_sql
    assert ") AS derived_2 UNION ALL" in fixed_sql
    assert ") AS derived_3 UNION ALL" in fixed_sql
    assert "WHERE table_name IS NOT NULL" not in fixed_sql
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_extract_requested_result_limit_parses_numeric_and_word_forms() -> None:
    assert SQLAgent._extract_requested_result_limit("List the five countries with the lowest score") == 5
    assert SQLAgent._extract_requested_result_limit("Show top 3 countries by GDP") == 3
    assert SQLAgent._extract_requested_result_limit("Return 12 results ordered by value") == 12
    assert SQLAgent._extract_requested_result_limit("Explain the environmental vulnerability score") is None
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_ensure_explicit_result_limit_rewrites_default_limit_to_requested_count() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_ensure_explicit_result_limit")

    sql = (
        "SELECT country_name, environmental_vulnerability_score "
        "FROM environmental_vulnerability_notre_dame "
        "ORDER BY environmental_vulnerability_score ASC LIMIT 10;"
    )

    fixed_sql = agent._ensure_explicit_result_limit(
        "For the latest year, list the five countries with the lowest environmental vulnerability score.",
        sql,
        job_id="JOB-TEST",
    )

    assert "LIMIT 5" in fixed_sql
    assert "LIMIT 10" not in fixed_sql
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_ensure_explicit_result_limit_adds_missing_limit_when_question_requests_specific_count() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_ensure_explicit_result_limit_add")

    sql = (
        "SELECT country_name, score FROM fragile_state_index "
        "ORDER BY score DESC"
    )

    fixed_sql = agent._ensure_explicit_result_limit(
        "Show the top 3 countries by fragility score",
        sql,
        job_id="JOB-TEST",
    )

    assert fixed_sql.endswith("LIMIT 3;")
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_ensure_explicit_result_limit_does_not_shrink_multi_country_comparison_to_one_row_per_country() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_ensure_explicit_result_limit_compare_guard")

    sql = (
        "SELECT a.country_name, a.metric_a, b.metric_b "
        "FROM table_a a JOIN table_b b ON a.iso_code = b.iso_code "
        "WHERE a.country_name IN ('Germany', 'France') LIMIT 2;"
    )

    fixed_sql = agent._ensure_explicit_result_limit(
        "Compare Germany and France on two metrics and return one row per country.",
        sql,
        job_id="JOB-TEST",
    )

    assert "LIMIT 2" in fixed_sql
    assert "LIMIT 1" not in fixed_sql
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_ensure_corruption_scale_ordering_flips_lowest_corruption_to_desc() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_ensure_corruption_scale_ordering_desc")

    sql = (
        "SELECT country_name, corruption_perception_index "
        "FROM corruption_perceptions_index "
        "ORDER BY corruption_perception_index ASC LIMIT 10"
    )

    fixed_sql = agent._ensure_corruption_scale_ordering(
        "Which countries have the lowest level of corruption (least corrupt, highest CPI scores)?",
        sql,
        job_id="JOB-TEST",
    )

    assert "ORDER BY corruption_perception_index DESC" in fixed_sql
    assert "ORDER BY corruption_perception_index ASC" not in fixed_sql
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_ensure_corruption_scale_ordering_keeps_most_corrupt_ascending() -> None:
    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_ensure_corruption_scale_ordering_asc")

    sql = (
        "SELECT country_name, corruption_perception_index "
        "FROM corruption_perceptions_index "
        "ORDER BY corruption_perception_index DESC LIMIT 10"
    )

    fixed_sql = agent._ensure_corruption_scale_ordering(
        "Show me the most corrupt countries",
        sql,
        job_id="JOB-TEST",
    )

    assert "ORDER BY corruption_perception_index ASC" in fixed_sql
    assert "ORDER BY corruption_perception_index DESC" not in fixed_sql
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_builtin_show_all_tables_uses_real_table_listing_sql() -> None:
    class _FakeDB:
        def run(self, sql: str) -> str:
            assert sql == "SHOW TABLES;"
            return "[('countries',), ('fragile_state_index',)]"

    agent = SQLAgent.__new__(SQLAgent)
    agent.logger = logging.getLogger("test_builtin_show_all_tables")
    agent.db_uri = "mysql://<user>:<redacted>@localhost/db"
    agent.db = _FakeDB()
    agent.system_prompt = "system"
    agent.context_summary = "context"

    result = agent._handle_builtin_list_tables("Show all tables", job_id="JOB-TEST")

    assert result["success"] is True
    assert result["sql_query"] == "SHOW TABLES;"
    assert "[Query Result]" in result["answer"]
    assert "countries" in result["answer"]
