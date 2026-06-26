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
IT2.6 Local Context Generation (RULES-aligned; env-driven; no skips)

Build a small local context using production code paths (ContextBuilder + ContextStore)
and validate it using ContextValidator.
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



def test_local_context_build_and_validate(it26_context_builder_factory, it26_pick_tables, tmp_path, test_config):
    table_names = it26_pick_tables(2)
    cb = it26_context_builder_factory(tmp_path, table_names)

    ctx = cb.build_context(force_rebuild=True)
    assert isinstance(ctx, dict)

    store = getattr(cb, "_context_store", None)
    assert store is not None, "ContextBuilder must use ContextStore as the IO boundary"
    assert store.paths.context_json.exists(), "context.json must be persisted"
    assert store.paths.system_context_md.exists(), "system_context.md must be persisted"

    from src.validation.context_validator import ContextValidator

    validator = ContextValidator(config=test_config, logger=None)
    result = validator.validate_context(
        context_path=str(store.paths.context_json),
        system_context_path=str(store.paths.system_context_md),
    )
    assert (result or {}).get("status") == "PASSED"
    assert (result.get("errors") or []) == []
    assert (result.get("warnings") or []) == []
