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

"""Integration test: table enrichment with 3 tables (env-driven; no skips)."""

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
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")



def test_table_enrichment_builds_minimum_metadata_for_3_tables(it26_context_builder_factory, it26_pick_tables, tmp_path):
    table_names = it26_pick_tables(3)
    cb = it26_context_builder_factory(tmp_path, table_names)

    context = cb.build_context(force_rebuild=True)
    assert isinstance(context, dict)
    tables = context.get("tables") or []
    assert len([t for t in tables if isinstance(t, dict)]) == 3

    for name in table_names:
        t = next((x for x in tables if isinstance(x, dict) and x.get("name") == name), None)
        assert t is not None
        description = str(t.get("description") or "")
        keywords = t.get("keywords") or []
        trigger_words = t.get("trigger_words") or []

        assert len(description) >= 50
        assert isinstance(keywords, list) and len(keywords) >= 5
        assert isinstance(trigger_words, list) and len(trigger_words) >= 5
        assert len(keywords) == len({str(k).lower() for k in keywords})
        assert len(trigger_words) == len({str(tw).lower() for tw in trigger_words})
