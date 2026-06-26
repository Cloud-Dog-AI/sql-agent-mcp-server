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
AT5.3 - LLM capabilities smoke (generic, RULES-aligned)

Scope:
- Uses REAL API endpoints only.
- Uses configuration-driven questions and thresholds.
- Ensures prompts do not contain real table/column names from context.
"""

from __future__ import annotations

from tests.llm_smoke_helpers import run_smoke_questions_with_values, require_config_value, parse_list_value
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")



def test_at5_3_llm_smoke_generic_via_api(api_base_url, api_key, test_config):
    templates = parse_list_value(
        require_config_value(test_config, "test.at5.query_templates"),
        "test.at5.query_templates",
    )
    country_a = str(require_config_value(test_config, "test.at5.country_a")).strip()
    country_b = str(require_config_value(test_config, "test.at5.country_b")).strip()
    metric_hint = str(require_config_value(test_config, "test.at5.metric_hint")).strip()

    questions = []
    for tmpl in templates:
        q = (
            tmpl.replace("{{country_a}}", country_a)
            .replace("{{country_b}}", country_b)
            .replace("{{metric_hint}}", metric_hint)
        )
        questions.append(q)

    run_smoke_questions_with_values(api_base_url, api_key, test_config, config_prefix="test.at5", questions=questions)
