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
AT2.1 - Web UI Query Interface (RULES-aligned)

Validates:
- Web UI dashboard loads after login
- Web UI uses API proxy routes (no direct API base URL in HTML)
- Query submit via Web proxy and formatted result retrieval (json/table/markdown/csv)
"""

import pytest

from tests.application.AT2_SHARED_WEB_HELPER import (
    assert_uses_relative_api_paths,
    login_webui_json,
    parse_json_result_payload,
    wait_for_job_completed_via_web_proxy,
)

# Covers: FR-52
# Covers: FR-53

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.mcp, pytest.mark.slow]
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-53", "FR-88", "FR-89")  # W28E-1806A semantic binding: web UI query workflow coverage



def test_dashboard_html_contains_required_panels(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    r = session.client.get(f"{web_base_url}/home")
    assert r.status_code == 200
    html = r.text

    # Proxy requirement: browser should call relative /api/v1/* routes
    assert_uses_relative_api_paths(html)

    # The current WebUI is a runtime-configured SPA shell. The server-delivered
    # HTML should expose the root mount point and runtime config bootstrap,
    # while dashboard functionality is verified through proxied API surfaces.
    lowered = html.lower()
    assert '<div id="root"' in lowered
    assert "/runtime-config.js" in lowered

    status = session.client.get(f"{web_base_url}/api/v1/status")
    assert status.status_code == 200, status.text[:200]

    jobs = session.client.get(f"{web_base_url}/api/v1/jobs?limit=1")
    assert jobs.status_code == 200, jobs.text[:200]

    context = session.client.get(f"{web_base_url}/api/v1/context/full")
    assert context.status_code == 200, context.text[:200]
    assert isinstance((context.json() or {}).get("tables"), list)

    spec = session.client.get(f"{web_base_url}/openapi.json")
    assert spec.status_code == 200, spec.text[:200]

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-53")  # W28E-1806A semantic binding: web UI query workflow coverage


@pytest.mark.asyncio
async def test_query_submit_and_result_formats_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    # Dynamically select a suitable table/columns from context to avoid hardcoding.
    ctx_resp = session.client.get(f"{web_base_url}/api/v1/context/full")
    assert ctx_resp.status_code == 200, ctx_resp.text[:200]
    ctx = ctx_resp.json() or {}
    tables = [t for t in (ctx.get("tables") or []) if isinstance(t, dict) and t.get("enabled", True)]
    assert tables, "No enabled tables found in context"

    chosen = None

    def _extract_columns(table: dict) -> tuple[list[str], dict]:
        cols = (table.get("schema") or {}).get("columns") or {}
        col_names = []
        col_types = {}
        if isinstance(cols, dict):
            for k, v in cols.items():
                name = str(k or "").strip()
                if not name:
                    continue
                col_names.append(name)
                if isinstance(v, dict):
                    col_types[name] = str(v.get("type") or "")
        elif isinstance(cols, list):
            for c in cols:
                if not isinstance(c, dict):
                    continue
                name = str(c.get("name") or "").strip()
                if not name:
                    continue
                col_names.append(name)
                col_types[name] = str(c.get("type") or "")
        return col_names, col_types

    def _is_numeric_type(tname: str) -> bool:
        tl = (tname or "").lower()
        return any(
            tl.startswith(prefix)
            for prefix in ("int", "integer", "bigint", "smallint", "tinyint", "float", "double", "decimal", "numeric", "real")
        )

    # Prefer stable, high-signal tables if available (reduces "Cannot Answer" flakiness).
    preferred = [
        ("gallup_world_happiness_index", "country_name", "world_happiness_index"),
        ("corruption_perceptions_index", "country_name", "corruption_perception_index"),
        ("who_obesity", "country_name", "percent_of_population_that_are_obese_bmi_gt_30_for_both"),
        ("annual_vacation_days", "country_name", "legally_required_minimum_paid_vacation_days_per_year"),
        ("freedom_house_indices", "country_name", "fh_aggregate_political_civil_score"),
    ]
    table_by_name = {str(t.get("name") or ""): t for t in tables}
    for tname, ccol, mcol in preferred:
        t = table_by_name.get(tname)
        if not t:
            continue
        col_names, col_types = _extract_columns(t)
        if ccol in col_names and mcol in col_names:
            chosen = (tname, ccol, mcol, col_names)
            break

    if not chosen:
        for t in tables:
            col_names, col_types = _extract_columns(t)
            if not col_names:
                continue
            # Find a likely country label column
            country_col = next(
                (
                    c for c in col_names
                    if ("country" in c.lower() or c.lower() in ("name", "country_name"))
                    and c.lower() not in ("row_index",)
                ),
                None,
            )
            numeric_col = next(
                (
                    c for c in col_names
                    if _is_numeric_type(col_types.get(c, "")) and c.lower() not in ("row_index", "year")
                ),
                None,
            )
            if country_col and numeric_col:
                chosen = (t.get("name"), country_col, numeric_col, col_names)
                break

    assert chosen, "Could not find a suitable table with country + numeric metric column"
    table_name, country_col, metric_col, col_names = chosen
    has_year = any(c.lower() == "year" for c in col_names)

    def _build_question(strict: bool) -> str:
        if strict:
            prefix = (
                f"STRICT: Use ONLY the table `{table_name}` (exact spelling; do not rename). "
                f"KEYWORDS: {table_name}, {country_col}, {metric_col}. "
                f"Columns: `{country_col}`, `{metric_col}`" + (", `year`." if has_year else ". ")
            )
            if has_year:
                return (
                    f"{prefix} In SQL terms: SELECT `{country_col}`, `{metric_col}` "
                    f"FROM `{table_name}` WHERE year = (SELECT MAX(year) FROM `{table_name}`) "
                    f"ORDER BY `{metric_col}` DESC LIMIT 5."
                )
            return (
                f"{prefix} In SQL terms: SELECT `{country_col}`, `{metric_col}` "
                f"FROM `{table_name}` ORDER BY `{metric_col}` DESC LIMIT 5."
            )
        if has_year:
            return (
                f"KEYWORDS: {table_name}, {country_col}, {metric_col}. "
                f"Using {table_name}, select {country_col} and {metric_col}. "
                f"Filter to the latest year (MAX(year)). "
                f"Order by {metric_col} DESC and limit 5."
            )
        return (
            f"KEYWORDS: {table_name}, {country_col}, {metric_col}. "
            f"Using {table_name}, select {country_col} and {metric_col}. "
            f"Order by {metric_col} DESC and limit 5."
        )

    question = _build_question(strict=False)

    def _submit_and_wait(q: str) -> tuple[str, dict]:
        submit = session.client.post(
            f"{web_base_url}/api/v1/query",
            json={"question": q, "use_history": False},
            headers={"Content-Type": "application/json"},
        )
        assert submit.status_code in (200, 201), submit.text[:300]
        submission = submit.json() or {}
        assert "job_id" in submission and isinstance(submission["job_id"], str)
        job_id = submission["job_id"]
        assert job_id.startswith("JOB-")

        job = wait_for_job_completed_via_web_proxy(
            session=session,
            web_base_url=web_base_url,
            job_id=job_id,
            timeout_seconds=float(test_timeout),
        )
        assert job.get("status") == "completed", f"Job not completed: {job}"
        return job_id, job

    job_id, job = _submit_and_wait(question)

    # If the model couldn't find the exact table, retry once with strict guidance.
    answer_text = (job.get("answer") or "").strip()
    data_rows = job.get("data") or []
    if answer_text.lower().startswith("cannot answer") or not data_rows:
        job_id, job = _submit_and_wait(_build_question(strict=True))

    for fmt in ["json", "table", "markdown", "csv"]:
        r = session.client.get(f"{web_base_url}/api/v1/jobs/{job_id}/result?format={fmt}")
        assert r.status_code == 200, f"{fmt} result failed: {r.status_code} {r.text[:200]}"
        payload = r.json() or {}
        assert payload.get("job_id") == job_id
        assert payload.get("format") == fmt
        assert isinstance(payload.get("result"), str) and len(payload["result"]) > 10

        if fmt == "json":
            parsed = parse_json_result_payload(payload["result"])
            assert parsed, "Expected non-empty JSON result"
        elif fmt == "table":
            assert "┌" in payload["result"] or "Query Results" in payload["result"]
            assert "SELECT" not in payload["result"].upper()
        elif fmt == "markdown":
            assert "|" in payload["result"]
            assert "SELECT" not in payload["result"].upper()
        elif fmt == "csv":
            assert "\n" in payload["result"]
            assert "," in payload["result"]

    session.client.close()
