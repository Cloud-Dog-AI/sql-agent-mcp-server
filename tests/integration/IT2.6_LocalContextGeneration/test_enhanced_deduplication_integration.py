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
IT2.6.5 - Enhanced Deduplication Integration Tests

Integration scope:
- Validate deduplication outcomes on a locally built production context:
  - No duplicate keywords across enabled tables
  - No duplicate trigger_words across enabled tables
  - No same-table duplicates (case-insensitive)
  - Context validation passes (0 errors, 0 warnings)

RULES.md alignment:
- Uses production code paths (`ContextBuilder` + `ContextStore` + `ContextValidator`)
- Env-driven only (no hardcoded URL/port/key assumptions)
- No external live API dependency inside the local-context generation suite
"""

from __future__ import annotations

from collections import defaultdict

import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [
    pytest.mark.integration,
    pytest.mark.db,
    pytest.mark.llm,
    pytest.mark.slow,
    pytest.mark.heavy,
]


def _norm_list(value) -> list[str]:
    out = []
    for item in value or []:
        if isinstance(item, str):
            normalised = item.strip().lower()
            if normalised:
                out.append(normalised)
    return out


def _build_local_context(it26_context_builder_factory, it26_pick_tables, tmp_path):
    table_names = it26_pick_tables(4)
    context_builder = it26_context_builder_factory(tmp_path, table_names)
    context = context_builder.build_context(force_rebuild=True)
    store = getattr(context_builder, "_context_store", None)
    assert store is not None, "ContextBuilder must use ContextStore as the IO boundary"
    return context_builder, context, store
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_01_context_validate_passes(it26_context_builder_factory, it26_pick_tables, tmp_path, test_config):
    _, _, store = _build_local_context(it26_context_builder_factory, it26_pick_tables, tmp_path)

    from src.validation.context_validator import ContextValidator

    validator = ContextValidator(config=test_config, logger=None)
    result = validator.validate_context(
        context_path=str(store.paths.context_json),
        system_context_path=str(store.paths.system_context_md),
    )

    assert (result or {}).get("status") == "PASSED", f"Validation status not PASSED: {result}"
    assert (result.get("errors") or []) == [], f"Validation errors present: {result.get('errors')}"
    assert (result.get("warnings") or []) == [], f"Validation warnings present: {result.get('warnings')}"
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_02_no_cross_table_duplicate_keywords_or_triggers(it26_context_builder_factory, it26_pick_tables, tmp_path):
    _, context, _ = _build_local_context(it26_context_builder_factory, it26_pick_tables, tmp_path)

    tables = [table for table in (context.get("tables") or []) if isinstance(table, dict) and table.get("enabled", True)]
    assert tables, "No enabled tables returned from local context build"

    keyword_map = defaultdict(set)
    trigger_map = defaultdict(set)

    for table in tables:
        name = table.get("name")
        assert isinstance(name, str) and name.strip(), f"Invalid table name: {name}"

        keywords = _norm_list(table.get("keywords"))
        trigger_words = _norm_list(table.get("trigger_words"))

        assert len(keywords) == len(set(keywords)), f"Same-table duplicate keywords in {name}"
        assert len(trigger_words) == len(set(trigger_words)), f"Same-table duplicate trigger_words in {name}"

        for keyword in keywords:
            keyword_map[keyword].add(name)
        for trigger in trigger_words:
            trigger_map[trigger].add(name)

    dup_keywords = {keyword: sorted(tables) for keyword, tables in keyword_map.items() if len(tables) > 1}
    dup_triggers = {trigger: sorted(tables) for trigger, tables in trigger_map.items() if len(tables) > 1}

    assert dup_keywords == {}, f"Duplicate keywords across tables detected: {list(dup_keywords.items())[:10]}"
    assert dup_triggers == {}, f"Duplicate trigger_words across tables detected: {list(dup_triggers.items())[:10]}"
