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
Integration test: Gap filling persistence (env-driven; no skips).

Verifies that running a local context build results in a persisted `context.json`
whose tables meet minimum keyword/trigger_words thresholds, and that the in-memory
context matches what is written to disk.
"""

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



def test_gap_filling_persists_context_and_updates_in_memory(
    it26_context_builder_factory, it26_pick_tables, it26_config, tmp_path
):
    table_names = it26_pick_tables(3)
    cb = it26_context_builder_factory(tmp_path, table_names)

    context = cb.build_context(force_rebuild=True)
    assert isinstance(context, dict)

    # Load persisted context via the single IO boundary (ContextStore).
    store = getattr(cb, "_context_store", None)
    assert store is not None, "ContextBuilder must use ContextStore as the IO boundary"
    persisted = store.load_context_from_disk()
    assert isinstance(persisted, dict), "context.json must be written and readable"

    min_kw = int(it26_config.get("context.enhancement.gap_filling.min_keywords") or 5)
    min_tw = int(it26_config.get("context.enhancement.gap_filling.min_trigger_words") or 5)

    persisted_tables = [t for t in (persisted.get("tables") or []) if isinstance(t, dict)]
    assert len(persisted_tables) == 3

    for t in persisted_tables:
        name = t.get("name")
        keywords = t.get("keywords") or []
        trigger_words = t.get("trigger_words") or []
        assert len(keywords) >= min_kw, f"{name}: expected >= {min_kw} keywords, got {len(keywords)}"
        assert len(trigger_words) >= min_tw, f"{name}: expected >= {min_tw} trigger_words, got {len(trigger_words)}"

    # In-memory should match persisted (at least for selected table names).
    in_mem_tables = [t for t in (context.get("tables") or []) if isinstance(t, dict)]
    assert {t.get("name") for t in in_mem_tables} == {t.get("name") for t in persisted_tables}
