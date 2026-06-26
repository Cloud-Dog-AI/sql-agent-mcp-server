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
AT - Tool Calling Verification (W28A-967)

Verifies that the json-structured query flow actually executes tools
during Phase 2 (structured_context_search + field_details), rather than
the LLM guessing from training data or prompt contamination.

This test does NOT validate SQL correctness — only that the tool-calling
architecture is functioning as designed.
"""

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict

import pytest
import requests

# Preserve existing markers
_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_existing_pytestmark, list):
    _existing_pytestmark = [_existing_pytestmark]
pytestmark = _existing_pytestmark + [
    pytest.mark.application,
    pytest.mark.db,
    pytest.mark.slow,
]

project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from tests.application.AT1_SHARED_ASYNC_HELPER import (
    submit_query_async,
    wait_for_job_completion,
)
from tests.application.AT1_SHARED_VALIDATION import validate_tool_calling


def _wait_ready(api_base: str, api_key: str, timeout: float = 300.0) -> None:
    """Wait for the API to be ready with context loaded."""
    start = time.time()
    while time.time() - start < timeout:
        try:
            resp = requests.get(
                f"{api_base}/health",
                headers={"X-API-Key": api_key},
                timeout=10,
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("ready"):
                    return
        except Exception:
            pass
        time.sleep(2)
    pytest.fail(f"API not ready after {timeout}s")


def _check_context_enrichment(api_base: str, api_key: str) -> Dict[str, Any]:
    """Check context enrichment status and return summary."""
    try:
        resp = requests.get(
            f"{api_base}/context/full",
            headers={"X-API-Key": api_key},
            timeout=30,
        )
        if resp.status_code != 200:
            return {"error": f"HTTP {resp.status_code}", "enriched": 0, "total": 0}

        ctx = resp.json()
        tables = ctx.get("tables", [])
        if isinstance(tables, dict):
            tables = list(tables.values())

        enriched = 0
        for t in tables:
            desc = t.get("description", "")
            kw = t.get("keywords", [])
            if len(desc) > 200 and len(kw) >= 5:
                enriched += 1

        return {
            "total": len(tables),
            "enriched": enriched,
            "skeleton_only": ctx.get("skeleton_only", False),
        }
    except Exception as exc:
        return {"error": str(exc), "enriched": 0, "total": 0}


@pytest.fixture(scope="module")
def ready_api(api_base_url, api_key, test_timeout):
    """Ensure API is ready before running tool-calling tests."""
    _wait_ready(api_base_url, api_key, timeout=float(test_timeout))
    return api_base_url


class TestToolCallingVerification:
    """Verify the json-structured query flow makes real tool calls."""
    @pytest.mark.AT
    @pytest.mark.mcp
    @pytest.mark.req("FR-097")

    def test_context_has_enrichment(self, ready_api, api_key):
        """Pre-check: context should have enriched metadata for tools to return useful data."""
        summary = _check_context_enrichment(ready_api, api_key)
        total = summary.get("total", 0)
        enriched = summary.get("enriched", 0)
        print(f"\n  Context: {enriched}/{total} tables enriched")

        assert total > 0, "No tables in context — service not configured"
        # Warn but don't fail if context is partially enriched
        if enriched == 0:
            pytest.skip(
                f"Context is skeleton-only ({total} tables, 0 enriched). "
                "Tool-calling test results may be unreliable."
            )
    @pytest.mark.AT
    @pytest.mark.mcp
    @pytest.mark.req("FR-097")

    @pytest.mark.asyncio
    async def test_query_makes_tool_calls(
        self, ready_api, api_key, test_timeout
    ):
        """Submit a query and verify that tool calls were made in Phase 2."""
        question = "Which countries have the highest levels of corruption?"

        # Submit query
        job = await submit_query_async(
            question=question,
            api_base_url=ready_api,
            api_key=api_key,
            timeout=60,
        )
        assert job.get("success"), f"Query submission failed: {job.get('error', job)}"
        job_id = job["job_id"]
        print(f"\n  Submitted: {job_id}")

        # Wait for completion
        result = await wait_for_job_completion(
            job_id=job_id,
            api_base_url=ready_api,
            api_key=api_key,
            max_wait=int(test_timeout),
            poll_interval=3,
        )
        assert result.get("status") == "completed", (
            f"Job did not complete: status={result.get('status')}, "
            f"error={result.get('error', 'none')}"
        )

        # Validate tool calling
        thinking = result.get("thinking", "")
        tc = validate_tool_calling(thinking)

        assert tc["has_phase2_section"], (
            "Response missing 'PHASE 2 - TOOL EXECUTION' section. "
            "The json-structured flow did not execute Phase 2."
        )
        assert tc["structured_context_search_called"] or "search_keywords" in thinking, (
            "No evidence of structured_context_search or search_keywords call. "
            "The LLM may have generated SQL without using tools."
        )
        assert tc["field_details_called"], (
            "No evidence of field_details injection. "
            "SQL generation had no schema detail from tools."
        )
        assert tc["tool_results_count"] >= 2, (
            f"Expected at least 2 tool results (search + field_details), "
            f"got {tc['tool_results_count']}"
        )
        assert tc["tool_calling_valid"], "Tool calling validation failed"
    @pytest.mark.AT
    @pytest.mark.mcp
    @pytest.mark.req("FR-097")

    @pytest.mark.asyncio
    async def test_tool_results_contain_table_data(
        self, ready_api, api_key, test_timeout
    ):
        """Verify tool results actually contain table/field information."""
        question = "Compare happiness scores between countries"

        job = await submit_query_async(
            question=question,
            api_base_url=ready_api,
            api_key=api_key,
            timeout=60,
        )
        assert job.get("success"), f"Query submission failed: {job.get('error', job)}"
        job_id = job["job_id"]

        result = await wait_for_job_completion(
            job_id=job_id,
            api_base_url=ready_api,
            api_key=api_key,
            max_wait=int(test_timeout),
            poll_interval=3,
        )
        assert result.get("status") == "completed", (
            f"Job {job_id}: status={result.get('status')}"
        )

        thinking = result.get("thinking", "")

        # Extract Phase 2 tool results
        phase2_start = thinking.find("PHASE 2 - TOOL EXECUTION")
        phase3_start = thinking.find("PHASE 3")
        assert phase2_start >= 0, "No Phase 2 section in thinking"
        assert phase3_start > phase2_start, "No Phase 3 section after Phase 2"

        phase2_text = thinking[phase2_start:phase3_start]

        # Verify structured_context_search returned tables
        assert "tables" in phase2_text, (
            "Phase 2 tool results do not contain 'tables' — "
            "structured_context_search returned no data"
        )

        # Verify field_details were injected for at least one table
        tc = validate_tool_calling(thinking)
        assert len(tc["field_details_tables"]) >= 1, (
            "No field_details injected for any table. "
            "Phase 2 did not provide schema details to the LLM."
        )

        # Verify the SQL (if present) references tables found by tools
        sql = result.get("sql_query", "") or result.get("sql", "")
        if sql and tc["field_details_tables"]:
            sql_lower = sql.lower()
            tables_in_sql = [
                t for t in tc["field_details_tables"] if t.lower() in sql_lower
            ]
            print(
                f"  Tables from tools referenced in SQL: {tables_in_sql} "
                f"(of {tc['field_details_tables']})"
            )
            assert tables_in_sql, (
                f"SQL does not reference any tables from field_details: "
                f"tools found {tc['field_details_tables']}, SQL: {sql[:200]}"
            )
