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

"""
UT2.5 - Field Name Validation (system_context.md)

Verify that generated system context content does NOT contain database field/column identifiers.

Related Requirements: R2.15
"""

import re

from src.context.markdown_generator import MarkdownGenerator
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.fast]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-094")



def test_system_context_markdown_contains_no_column_identifiers():
    """
    MarkdownGenerator must not include schema/field listings or any actual column names.
    """
    # Synthetic context with realistic *database-style* column identifiers.
    # Use underscore-style names to avoid accidental collisions with common English prose.
    column_names = ["entity_code", "time_period", "metric_value", "row_index"]
    context = {
        "database": {
            "temporal_join_requirements": {
                "table_a": {
                    # Must be generic (no column names)
                    "join_warning": "⚠️ TEMPORAL DATA: When joining temporal tables, include temporal alignment to prevent duplication."
                }
            }
        },
        "tables": [
            {
                "name": "table_a",
                "description": "A table with an explicit scale from 0 (worst) to 100 (best).",
                "keywords": ["example", "ranking"],
                "schema": {"columns": {c: {"type": "TEXT"} for c in column_names}},
            }
        ],
    }

    md = MarkdownGenerator().generate_all_tables(context)
    assert "## Tables" in md
    assert "### table_a" in md

    # Ensure none of the actual column identifiers appear as whole words.
    md_lower = md.lower()
    for col in column_names:
        pattern = r"\b" + re.escape(col.lower()) + r"\b"
        assert not re.search(pattern, md_lower), f"Found column identifier '{col}' in system context markdown"
