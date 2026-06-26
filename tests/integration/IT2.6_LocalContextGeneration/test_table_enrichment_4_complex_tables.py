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
Integration test: complex schema handling (env-driven; no skips).

This is intentionally **not** a full LLM enrichment build: it validates that the
schema/skeleton build path can handle “wide” tables without excessive runtime.
"""

import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")



def test_schema_build_handles_4_complex_tables(it26_context_builder_factory, it26_db_manager, it26_config, tmp_path):
    schemas = it26_db_manager.get_all_schemas() or {}
    exclude_csv = str(it26_config.get("db.exclude_tables") or "")
    excluded = {t.strip().lower() for t in exclude_csv.split(",") if t.strip()}

    # Pick the 4 tables with highest column count (excluding any configured excludes).
    ranked = []
    for name, schema in schemas.items():
        n = str(name)
        if n.strip().lower() in excluded:
            continue
        cols = (schema or {}).get("columns") or {}
        ranked.append((len(cols), n))
    ranked.sort(reverse=True)

    if len(ranked) < 4:
        pytest.fail(f"CRITICAL ERROR: need at least 4 non-excluded tables, found {len(ranked)}")

    table_names = [n for _, n in ranked[:4]]
    cb = it26_context_builder_factory(tmp_path, table_names)

    skeleton = cb.build_skeleton_context()
    assert isinstance(skeleton, dict)
    tables = [t for t in (skeleton.get("tables") or []) if isinstance(t, dict)]
    assert len(tables) == 4

    for name in table_names:
        t = next((x for x in tables if x.get("name") == name), None)
        assert t is not None
        schema = t.get("schema") or {}
        cols = schema.get("columns") or {}
        assert isinstance(cols, dict) and len(cols) > 0
