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
ST6.2 (pytest) - Table-count profile validation via API (RULES-aligned)

Goal:
- Validate that the active context table_count matches the configuration-driven
  profile expectations for the running server.

Approach:
- Call GET /context/full and compare table_count to the expected configuration list.

Config:
- Uses --env (required) for all values.
- Requires config keys:
  - test.llm.smoke.expected_table_counts
  - test.llm.smoke.context_timeout
"""

from __future__ import annotations

from tests.llm_smoke_helpers import assert_context_table_count_matches
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")



def test_st6_2_table_count_profile_via_api(_managed_servers, api_base_url, api_key, test_config):
    assert_context_table_count_matches(
        api_base_url,
        api_key,
        test_config,
        config_key="test.llm.smoke.expected_table_counts",
        context_timeout_key="test.llm.smoke.context_timeout",
    )
