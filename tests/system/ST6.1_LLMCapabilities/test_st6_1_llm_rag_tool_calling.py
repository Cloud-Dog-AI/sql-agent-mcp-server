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
ST6.1 (pytest) - LLM RAG/tool-calling smoke via API (RULES-aligned)

Scope:
- Uses REAL API server (/query + /jobs) with configured LLM provider/model.
- Ensures the LLM performs tool-calling (via thinking evidence) before SQL generation.

Notes:
- No hardcoded URLs/keys/models/timeouts: everything comes from --env via test_config.
- Prompts/questions are configuration-driven and checked against real context to ensure no table/column names.
"""

from __future__ import annotations

from tests.llm_smoke_helpers import run_smoke_questions
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")



def test_st6_1_llm_rag_tool_calling_smoke_via_api(_managed_servers, api_base_url, api_key, test_config):
    run_smoke_questions(api_base_url, api_key, test_config, config_prefix="test.llm.smoke")
