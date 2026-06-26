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
UT2.4 - SQL Normalizer

Unit coverage for conservative SQL normalisation fixes that prevent invalid SQL being executed.
"""

from __future__ import annotations

from src.agent.sql_normalizer import normalize_sql
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.fast]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")



def test_fix_missing_derived_wrapper_before_alias():
    # Pattern: FROM <table> WHERE ... ) AS <alias> LEFT JOIN ...
    # Fix:     FROM (SELECT * FROM <table> WHERE ... ) AS <alias> LEFT JOIN ...
    sql = (
        "SELECT g.country_name "
        "FROM gallup_world_happiness_index WHERE year = (SELECT MAX(year) FROM gallup_world_happiness_index)) AS g "
        "LEFT JOIN corruption_perceptions_index AS c ON g.country_name = c.country_name;"
    )
    fixed, changes = normalize_sql(sql, job_id=None)
    assert "FROM (SELECT * FROM gallup_world_happiness_index WHERE" in fixed
    assert changes.get("normalized") is True
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_qualify_ambiguous_country_name_in_where():
    sql = (
        "SELECT g.country_name, c.country_name "
        "FROM (SELECT * FROM table_a WHERE x = 1) AS g "
        "LEFT JOIN table_b AS c ON g.country_name = c.country_name "
        "WHERE country_name IS NOT NULL AND g.country_name IN ('Germany', 'France');"
    )
    fixed, changes = normalize_sql(sql, job_id=None)
    assert "WHERE g.country_name IS NOT NULL" in fixed
    assert "AND g.country_name IN ('Germany', 'France')" in fixed
    assert changes.get("normalized") is True
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_does_not_qualify_where_inside_derived_table():
    # The inner WHERE is inside the derived table; only the outer WHERE should be considered.
    sql = (
        "SELECT g.country_name "
        "FROM (SELECT * FROM table_a WHERE country_name IS NOT NULL) AS g "
        "LEFT JOIN table_b AS c ON g.country_name = c.country_name "
        "WHERE g.country_name IN ('Germany', 'France');"
    )
    fixed, _changes = normalize_sql(sql, job_id=None)
    # Inner WHERE must remain unqualified (no 'g.country_name' injected inside the derived subquery)
    assert "FROM (SELECT * FROM table_a WHERE country_name IS NOT NULL) AS g" in fixed
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_rewrite_countries_iso_code_to_country_code():
    sql = (
        "SELECT c.country_name "
        "FROM corruption_perceptions_index cpi "
        "LEFT JOIN countries c ON cpi.iso_code = c.iso_code "
        "WHERE cpi.corruption_perception_index = 0"
    )
    fixed, changes = normalize_sql(sql, job_id=None)
    assert "cpi.iso_code = c.country_code" in fixed
    assert changes.get("normalized") is True
