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
AT2.3 - Web UI Data Context (RULES-aligned)

Validates via Web UI proxy:
- Context summary + full context retrieval
- Context validation endpoints
- Tables listing
- i18n status endpoint
"""

# Covers: FR-55
# Covers: FR-60

from tests.application.AT2_SHARED_WEB_HELPER import login_webui_json
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.slow]
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-55", "FR-91", "FR-92", "FR-93", "FR-94", "FR-95")  # W28E-1806A semantic binding: archived probe semantic binding



def test_context_summary_and_full_context_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    summary = session.client.get(f"{web_base_url}/api/v1/context")
    assert summary.status_code == 200, summary.text[:200]
    summary_payload = summary.json() or {}
    assert "tables" in summary_payload

    full = session.client.get(f"{web_base_url}/api/v1/context/full")
    assert full.status_code == 200, full.text[:200]
    full_payload = full.json() or {}
    assert "database" in full_payload
    assert isinstance(full_payload.get("tables"), list)
    assert len(full_payload.get("tables") or []) > 0

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-55")  # W28E-1806A semantic binding: archived probe semantic binding


def test_context_validation_endpoints_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    r_all = session.client.get(f"{web_base_url}/api/v1/context/validate")
    assert r_all.status_code == 200, r_all.text[:200]
    payload = r_all.json() or {}
    assert "status" in payload

    ctx = session.client.get(f"{web_base_url}/api/v1/context/full").json() or {}
    tables = [t for t in (ctx.get("tables") or []) if isinstance(t, dict) and t.get("enabled", True)]
    assert tables
    table_name = tables[0].get("name")
    assert table_name

    r_table = session.client.get(f"{web_base_url}/api/v1/context/validate/{table_name}")
    assert r_table.status_code == 200, r_table.text[:200]
    payload2 = r_table.json() or {}
    assert "status" in payload2

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-55")  # W28E-1806A semantic binding: archived probe semantic binding


def test_tables_listing_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    r = session.client.get(f"{web_base_url}/api/v1/tables")
    assert r.status_code == 200, r.text[:200]
    payload = r.json() or {}
    assert payload.get("success") is True
    assert isinstance(payload.get("tables"), list)
    assert len(payload.get("tables") or []) > 0

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-55")  # W28E-1806A semantic binding: archived probe semantic binding


def test_i18n_status_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    r = session.client.get(f"{web_base_url}/api/v1/context/i18n/status")
    assert r.status_code == 200, r.text[:200]
    payload = r.json() or {}
    assert "error" not in payload

    session.client.close()
