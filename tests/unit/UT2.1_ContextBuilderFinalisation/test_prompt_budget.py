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
Unit tests for table enhancement prompt budgeting and structure.
"""

import sys
from pathlib import Path
from unittest.mock import Mock, patch
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]



# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from src.context.context_enhancer import ContextEnhancer


class TestPromptBudgeting:
    """Validate prompt sizing and structure for table enhancement."""

    def _make_enhancer(self, *, num_ctx: int, num_predict: int):
        llm_config = {"base_url": "http://example.com", "model": "test-model"}
        enhancement_config = {
            "num_ctx": num_ctx,
            "num_predict": num_predict,
            "llm_target_description_chars": 300,
            "sample_rows": 3,
        }
        with patch("src.context.context_enhancer.get_config") as mock_get_config:
            mock_get_config.return_value = {
                "context.enhancement.gap_filling.llm_only": True,
                "llm.retry_count": 0,
                "llm.retry_delay": 0,
                "llm.model": "test-model",
                "llm.base_url": "http://example.com",
            }
            return ContextEnhancer(llm_config=llm_config, enhancement_config=enhancement_config, logger=Mock())
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_prompt_excludes_extra_column_metadata(self):
        enhancer = self._make_enhancer(num_ctx=4096, num_predict=1024)
        schema = {
            "columns": [
                {"name": "country", "type": "VARCHAR", "stats": {"min": "A", "max": "Z"}},
                {"name": "year", "type": "INT", "notes": "extra info"},
            ]
        }
        prompt = enhancer._build_table_enhancement_prompt(
            table_name="test_table",
            schema=schema,
            sample_data=[{"country": "A", "year": 2020}],
            general_description="",
            metadata_text="",
            table_metadata={"description": "Test metadata"},
            all_table_names=["test_table"],
        )
        assert "stats" not in prompt
        assert "notes" not in prompt
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_prompt_has_single_other_tables_block(self):
        enhancer = self._make_enhancer(num_ctx=4096, num_predict=1024)
        schema = {"columns": [{"name": "country", "type": "VARCHAR"}]}
        prompt = enhancer._build_table_enhancement_prompt(
            table_name="table_a",
            schema=schema,
            sample_data=[{"country": "A"}],
            general_description="",
            metadata_text="",
            table_metadata={},
            all_table_names=["table_a", "table_b", "table_c"],
        )
        assert prompt.count("OTHER TABLES IN DATABASE") <= 1
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_prompt_budget_respected(self):
        enhancer = self._make_enhancer(num_ctx=8192, num_predict=1024)
        schema = {"columns": [{"name": f"col_{i}", "type": "VARCHAR"} for i in range(12)]}
        sample_data = [{"col_0": "A", "col_1": "B"}]
        general_description = "General context " * 200
        metadata_text = "Global metadata " * 200
        prompt = enhancer._build_table_enhancement_prompt(
            table_name="budget_table",
            schema=schema,
            sample_data=sample_data,
            general_description=general_description,
            metadata_text=metadata_text,
            table_metadata={"description": "Table metadata"},
            all_table_names=[f"table_{i}" for i in range(20)],
        )
        max_prompt_tokens = max(1, int(enhancer.num_ctx) - int(enhancer.num_predict))
        assert enhancer._estimate_tokens(prompt) <= max_prompt_tokens
