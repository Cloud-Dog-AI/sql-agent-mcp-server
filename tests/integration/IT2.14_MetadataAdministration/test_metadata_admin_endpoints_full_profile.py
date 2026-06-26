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
IT2.14 (Full profile) - Metadata Administration (API)

This file is intentionally minimal:
- It only runs when the env is configured for a full table build (no include_tables_limit cap).
- The detailed functional coverage lives in `test_metadata_admin_endpoints.py`.

Rationale:
- During development, we run IT2.14 against a small deterministic subset (e.g. 10 tables).
- Once stable, we can run the same functional suite against the full profile by using an env
  file with `CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT=0` (or unset).
"""

import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.slow]
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")



def test_full_profile_selected(test_config):
    """
    Guardrail: only run this file when the env is configured for a full profile.
    """
    try:
        limit = int(test_config.get("db.include_tables_limit", 0) or 0)
    except Exception:
        limit = 0
    if limit and limit > 0:
        pytest.skip("Subset profile configured via db.include_tables_limit; full-profile suite skipped")
