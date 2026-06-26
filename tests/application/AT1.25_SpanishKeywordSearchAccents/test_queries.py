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
**************************************************
License: Apache 2.0
Ownership: Cloud Dog
Description: AT1.25 - Spanish keyword search (accent/diacritic handling)

Purpose:
- Validate that context keyword search works for Spanish terms with diacritics (e.g. "corrupción").
- Uses API endpoints only and validates the API contract.

Rules compliance:
- 100% real system (API server + context loaded)
- Zero hardcoded URLs/ports/API keys/timeouts (all via --env fixtures)
- No hardcoded table names: expected table is inferred dynamically from /context/full i18n blocks.
**************************************************
"""

import sys
import re
from pathlib import Path
from typing import Dict, List, Optional

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.slow]



# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[^\W_]+", text or "", flags=re.UNICODE) if t.strip()}


def _rank_i18n_tables_for_query(context: dict, language: str, query: str) -> List[tuple[str, float]]:
    q_tokens = _tokens(query)
    candidates: List[tuple[str, set[str]]] = []

    for t in (context.get("tables") or []):
        if not isinstance(t, dict) or not t.get("enabled", True):
            continue
        name = t.get("name")
        if not name:
            continue

        i18n = t.get("i18n") or {}
        block = i18n.get(language) if isinstance(i18n, dict) else None
        if not isinstance(block, dict):
            continue

        pool_parts: List[str] = []
        if isinstance(block.get("description"), str):
            pool_parts.append(block.get("description") or "")
        if isinstance(block.get("keywords"), list):
            pool_parts.extend([x for x in block.get("keywords", []) if isinstance(x, str)])
        if isinstance(block.get("trigger_words"), list):
            pool_parts.extend([x for x in block.get("trigger_words", []) if isinstance(x, str)])

        pool_tokens = _tokens(" ".join(pool_parts))
        candidates.append((str(name), pool_tokens))

    if not candidates:
        return []

    # Document frequency across tables
    df: Dict[str, int] = {}
    for _name, toks in candidates:
        for tok in toks:
            df[tok] = df.get(tok, 0) + 1

    ranked: List[tuple[str, float]] = []
    for name, toks in candidates:
        inter = q_tokens.intersection(toks)
        score = 0.0
        for tok in inter:
            denom = df.get(tok, 1)
            score += 1.0 / float(max(1, denom))
        ranked.append((name, score))

    ranked.sort(key=lambda x: x[1], reverse=True)
    return ranked


def _choose_expected_table(context: dict, language: str, query: str) -> Optional[str]:
    ranked = _rank_i18n_tables_for_query(context, language=language, query=query)
    if not ranked:
        ranked = []

    wants_corruption = any(tok.startswith("corrup") for tok in _tokens(query))
    if not wants_corruption:
        return ranked[0][0] if ranked else None

    # Prefer a table whose schema exposes corruption/CPI-like columns (dynamic; no hardcoding).
    cols_map: Dict[str, List[str]] = {}
    for t in (context.get("tables") or []):
        if not isinstance(t, dict):
            continue
        name = t.get("name")
        if not name:
            continue
        cols = t.get("columns") or (t.get("schema") or {}).get("columns") or {}
        if isinstance(cols, dict):
            cols_map[str(name)] = [str(c) for c in cols.keys()]

    def _looks_like_corruption_table(table_name: str) -> bool:
        cols = [c.lower() for c in cols_map.get(table_name, [])]
        return any("corruption" in c for c in cols) or any(c in ("cpi", "cpi_score") for c in cols)

    for name, _score in ranked[:10]:
        if _looks_like_corruption_table(name):
            return name

    # Fallback: pick any table that exposes corruption-like columns
    for name in cols_map.keys():
        if _looks_like_corruption_table(name):
            return name

    return ranked[0][0] if ranked else None
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


def test_spanish_accent_keyword_search_finds_expected_table(test_config, api_base_url, api_key, test_timeout):
    """
    Validate that searching for an accented Spanish keyword returns relevant tables,
    and specifically includes the dynamically inferred corruption-related table.
    """
    print("\n" + "=" * 80)
    print("AT1.25 - Spanish Keyword Search (Accents)")
    print("=" * 80)

    api_timeout = test_config.get("api_server.request_timeout") or test_timeout
    api_timeout = int(api_timeout)

    # Infer expected table from /context/full i18n (no hardcoded table names)
    ctx = requests.get(
        f"{api_base_url}/context/full",
        headers={"X-API-Key": api_key},
        timeout=api_timeout,
    ).json() or {}

    query = "corrupción"
    language = "es"
    expected_table = _choose_expected_table(ctx, language=language, query=query)
    assert expected_table, "Could not infer expected table from context i18n blocks"
    print(f"Expected table (i18n-derived): {expected_table}")

    # Call API-only endpoint that exercises ContextQueryTool keyword search
    resp = requests.post(
        f"{api_base_url}/test/query_context_search",
        headers={"X-API-Key": api_key},
        json={"search_term": query, "query_type": "search_keywords"},
        timeout=api_timeout,
    )
    assert resp.status_code == 200, f"Expected 200 OK, got {resp.status_code}: {resp.text[:400]}"
    payload = resp.json() or {}
    assert payload.get("success") is True, f"Search endpoint failed: {payload}"

    tables_found = payload.get("tables_found") or []
    assert isinstance(tables_found, list), f"Expected tables_found to be list, got: {type(tables_found)}"
    assert len(tables_found) > 0, "Expected at least 1 table found for accented Spanish search term"

    result_text = payload.get("result") or ""
    assert isinstance(result_text, str) and result_text.strip(), "Expected non-empty result text"
    assert "No tables found matching" not in result_text, f"Unexpected empty search result: {result_text[:200]}"

    assert expected_table in tables_found, (
        f"Expected inferred table '{expected_table}' in tables_found for '{query}'. "
        f"Got: {tables_found}"
    )

    print(f"✅ tables_found: {tables_found}")
    print("\n✅ TEST PASSED")


if __name__ == "__main__":
    # No hardcoded env file: caller must provide --env (tests fail hard without it).
    pytest.main([__file__, "-v", "-s", *sys.argv[1:]])
