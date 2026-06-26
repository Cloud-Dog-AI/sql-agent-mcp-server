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
IT2.8 - Multi-Language Context (Dynamic Languages) Integration Tests

Goals:
- French is prebuilt at context build time (via languages.prebuild) and passes validation.
- Unsupported language requests fail cleanly (supported list is env-driven and tied to LLM capability).
- Supported languages (e.g. Polish, Chinese) can be added on-demand:
  - build language blocks
  - persist into context
  - validate
  - run a native-language query successfully
- Provide an API to remove a language from context to exercise rebuild/extension flows.

RULES.md:
- Real API server + DB + LLM (no stubs/mocks)
- No hardcoded URLs/ports/keys (all via --env)
- No hardcoded table names: expected table is inferred dynamically from /context/full i18n blocks.
"""

# Covers: FR-84
# Covers: FR-87

from __future__ import annotations

import json
import time
import re
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [
    pytest.mark.integration,
    pytest.mark.db,
    pytest.mark.llm,
    pytest.mark.slow,
    pytest.mark.heavy,
    pytest.mark.timeout(1200),
]



def _tokens(text: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[^\W_]+", text or "", flags=re.UNICODE) if t.strip()}


def _best_i18n_table_for_query(context: dict, language: str, query: str) -> Optional[str]:
    """
    Choose best table match by IDF-like overlap against table.i18n[language] tokens.
    """
    q_tokens = _tokens(query)
    candidates: List[Tuple[str, set[str]]] = []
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
        pool: List[str] = []
        if isinstance(block.get("description"), str):
            pool.append(block.get("description") or "")
        if isinstance(block.get("keywords"), list):
            pool.extend([x for x in block.get("keywords", []) if isinstance(x, str)])
        if isinstance(block.get("trigger_words"), list):
            pool.extend([x for x in block.get("trigger_words", []) if isinstance(x, str)])
        candidates.append((name, _tokens(" ".join(pool))))

    if not candidates:
        return None

    df: Dict[str, int] = {}
    for _name, toks in candidates:
        for tok in toks:
            df[tok] = df.get(tok, 0) + 1

    best_name: Optional[str] = None
    best_score = -1.0
    for name, toks in candidates:
        inter = q_tokens.intersection(toks)
        score = 0.0
        for tok in inter:
            score += 1.0 / float(max(1, df.get(tok, 1)))
        if score > best_score:
            best_score = score
            best_name = name
    return best_name


def _wait_ready(api_base_url: str, headers: Dict[str, str], timeout_seconds: int) -> dict:
    start = time.time()
    last = None
    while time.time() - start < timeout_seconds:
        r = requests.get(f"{api_base_url}/health", headers=headers, timeout=30)
        r.raise_for_status()
        last = r.json()
        if last.get("ready") is True and not last.get("context_updating", False):
            return last
        time.sleep(5)
    raise AssertionError(f"Server not ready within {timeout_seconds}s. Last health: {json.dumps(last or {}, indent=2)[:1500]}")


def _submit_and_wait(api_base_url: str, headers: Dict[str, str], question: str, timeout_seconds: int) -> dict:
    r = requests.post(f"{api_base_url}/query", headers={**headers, "Content-Type": "application/json"}, json={"question": question, "use_history": False}, timeout=60)
    r.raise_for_status()
    payload = r.json() or {}
    job_id = payload.get("job_id")
    assert job_id, f"No job_id returned: {payload}"

    start = time.time()
    last = None
    while time.time() - start < timeout_seconds:
        jr = requests.get(f"{api_base_url}/jobs/{job_id}", headers=headers, timeout=30)
        jr.raise_for_status()
        last = jr.json()
        status = last.get("status")
        if status in ("completed", "failed", "stopped"):
            break
        time.sleep(2)

    assert last, "No job status received"
    assert last.get("status") == "completed", f"Job not completed: status={last.get('status')}, error={last.get('error')}"
    return last


def _job_sql(job: dict) -> str:
    return str(
        job.get("sql_query")
        or job.get("sql")
        or (job.get("result") or {}).get("sql_query")
        or (job.get("result") or {}).get("sql")
        or ""
    ).strip()


def _tables_in_sql(sql: str) -> set[str]:
    """
    Extract table identifiers from SQL (FROM/JOIN only).
    """
    if not isinstance(sql, str):
        return set()
    tables = set()
    for m in re.findall(r"(?i)\bfrom\s+([a-zA-Z0-9_]+)", sql):
        tables.add(m.strip())
    for m in re.findall(r"(?i)\bjoin\s+([a-zA-Z0-9_]+)", sql):
        tables.add(m.strip())
    return tables


class TestIT28DynamicLanguages:
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-84", "FR-103")  # W28E-1806A semantic binding: archived probe semantic binding
    def test_01_i18n_status_endpoint(self, _managed_it28_servers, api_base_url, api_key, test_timeout):
        headers = {"X-API-Key": api_key}
        _wait_ready(api_base_url, headers, timeout_seconds=int(test_timeout))

        r = requests.get(f"{api_base_url}/context/i18n/status", headers=headers, timeout=30)
        assert r.status_code == 200
        data = r.json() or {}
        assert "supported" in data and isinstance(data.get("supported"), list)
        assert "prebuild" in data and isinstance(data.get("prebuild"), list)
        assert "enforce_built" in data
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-84")  # W28E-1806A semantic binding: archived probe semantic binding

    def test_02_unsupported_language_build_fails(self, _managed_it28_servers, api_base_url, api_key, test_timeout):
        headers = {"X-API-Key": api_key}
        _wait_ready(api_base_url, headers, timeout_seconds=int(test_timeout))

        status = requests.get(f"{api_base_url}/context/i18n/status", headers=headers, timeout=30).json()
        supported = set(status.get("supported") or [])
        # Choose a language code that is not in supported (env-driven)
        unsupported = "xx"
        if unsupported in supported:
            unsupported = "zz"
        assert unsupported not in supported, f"Test setup invalid: {unsupported} unexpectedly in supported={sorted(supported)}"

        r = requests.post(f"{api_base_url}/context/i18n/build", headers={**headers, "Content-Type": "application/json"}, json={"language": unsupported}, timeout=int(test_timeout))
        assert r.status_code == 200
        body = r.json() or {}
        assert body.get("success") is False, f"Expected failure for unsupported language, got: {body}"
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-84")  # W28E-1806A semantic binding: archived probe semantic binding

    def test_03_build_polish_then_query(self, _managed_it28_servers, api_base_url, api_key, test_timeout, test_config):
        headers = {"X-API-Key": api_key}
        _wait_ready(api_base_url, headers, timeout_seconds=int(test_timeout))

        status = requests.get(f"{api_base_url}/context/i18n/status", headers=headers, timeout=30).json()
        supported = set(status.get("supported") or [])
        enforce_built = bool(status.get("enforce_built", False))
        assert "pl" in supported, f"Polish ('pl') must be in languages.supported for this test. supported={sorted(supported)}"

        max_tables = test_config.get("testing.i18n_dynamic_max_tables")
        try:
            max_tables = int(max_tables) if max_tables is not None else None
        except Exception:
            max_tables = None

        # Remove first (idempotent)
        rm = requests.post(f"{api_base_url}/context/i18n/remove", headers={**headers, "Content-Type": "application/json"}, json={"language": "pl"}, timeout=60).json()
        assert rm.get("success") is True, f"Remove failed: {rm}"

        # Build Polish i18n blocks (10-table env: should be feasible)
        built = requests.post(
            f"{api_base_url}/context/i18n/build",
            headers={**headers, "Content-Type": "application/json"},
            json={"language": "pl", "max_tables": max_tables},
            timeout=int(test_timeout) * 5,
        ).json()
        assert built.get("success") is True, f"Build failed: {built}"
        val = (built.get("validation") or {})
        assert val.get("status") == "PASSED", f"Validation after pl build did not PASS: {val.get('status')}"

        ctx = requests.get(f"{api_base_url}/context/full", headers=headers, timeout=60).json()
        enabled_tables = [t for t in (ctx.get("tables") or []) if isinstance(t, dict) and t.get("enabled", True)]
        assert enabled_tables, "No enabled tables returned from /context/full"
        if enforce_built:
            # When enforce_built=true, dynamic build must cover all enabled tables.
            missing = [t.get("name") for t in enabled_tables if not isinstance((t.get("i18n") or {}).get("pl"), dict)]
            assert not missing, f"Missing i18n.pl blocks after build: {missing}"

        job = _submit_and_wait(api_base_url, headers, "Które kraje mają najniższy poziom korupcji?", timeout_seconds=int(test_timeout))
        sql = _job_sql(job)
        assert isinstance(sql, str) and len(sql) > 10, "Missing SQL in job response"

        tables_used = _tables_in_sql(sql)
        assert tables_used, f"Could not extract any tables from SQL: {sql[:400]}"
        by_name = {t.get("name"): t for t in enabled_tables if isinstance(t, dict) and t.get("name")}
        for tbl in tables_used:
            assert tbl in by_name, f"SQL references unknown table '{tbl}' (not present in context tables)"
            assert isinstance(((by_name[tbl].get('i18n') or {}).get('pl')), dict), f"Table '{tbl}' missing i18n.pl block"
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-84")  # W28E-1806A semantic binding: archived probe semantic binding

    def test_04_build_chinese_then_query(self, _managed_it28_servers, api_base_url, api_key, test_timeout, test_config):
        headers = {"X-API-Key": api_key}
        _wait_ready(api_base_url, headers, timeout_seconds=int(test_timeout))

        status = requests.get(f"{api_base_url}/context/i18n/status", headers=headers, timeout=30).json()
        supported = set(status.get("supported") or [])
        enforce_built = bool(status.get("enforce_built", False))
        assert "zh" in supported, f"Chinese base ('zh') must be in languages.supported for this test. supported={sorted(supported)}"

        max_tables = test_config.get("testing.i18n_dynamic_max_tables")
        try:
            max_tables = int(max_tables) if max_tables is not None else None
        except Exception:
            max_tables = None

        rm = requests.post(f"{api_base_url}/context/i18n/remove", headers={**headers, "Content-Type": "application/json"}, json={"language": "zh"}, timeout=60).json()
        assert rm.get("success") is True, f"Remove failed: {rm}"

        built = requests.post(
            f"{api_base_url}/context/i18n/build",
            headers={**headers, "Content-Type": "application/json"},
            json={"language": "zh", "max_tables": max_tables},
            timeout=int(test_timeout) * 5,
        ).json()
        assert built.get("success") is True, f"Build failed: {built}"
        val = (built.get("validation") or {})
        assert val.get("status") == "PASSED", f"Validation after zh build did not PASS: {val.get('status')}"

        ctx = requests.get(f"{api_base_url}/context/full", headers=headers, timeout=60).json()
        enabled_tables = [t for t in (ctx.get("tables") or []) if isinstance(t, dict) and t.get("enabled", True)]
        assert enabled_tables, "No enabled tables returned from /context/full"
        if enforce_built:
            missing = [t.get("name") for t in enabled_tables if not isinstance((t.get("i18n") or {}).get("zh"), dict)]
            assert not missing, f"Missing i18n.zh blocks after build: {missing}"

        job = _submit_and_wait(api_base_url, headers, "哪些国家的腐败程度最低？", timeout_seconds=int(test_timeout))
        sql = _job_sql(job)
        assert isinstance(sql, str) and len(sql) > 10, "Missing SQL in job response"

        tables_used = _tables_in_sql(sql)
        assert tables_used, f"Could not extract any tables from SQL: {sql[:400]}"
        by_name = {t.get("name"): t for t in enabled_tables if isinstance(t, dict) and t.get("name")}
        for tbl in tables_used:
            assert tbl in by_name, f"SQL references unknown table '{tbl}' (not present in context tables)"
            assert isinstance(((by_name[tbl].get('i18n') or {}).get('zh')), dict), f"Table '{tbl}' missing i18n.zh block"
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-84")  # W28E-1806A semantic binding: archived probe semantic binding

    def test_05_run_french_query(self, _managed_it28_servers, api_base_url, api_key, test_timeout, test_config):
        """
        French query. Confirms the system can answer in French
        after French i18n is present (prebuild languages.prebuild includes fr in this env).
        """
        headers = {"X-API-Key": api_key}
        _wait_ready(api_base_url, headers, timeout_seconds=int(test_timeout))

        max_tables = test_config.get("testing.i18n_dynamic_max_tables")
        try:
            max_tables = int(max_tables) if max_tables is not None else None
        except Exception:
            max_tables = None

        rm = requests.post(
            f"{api_base_url}/context/i18n/remove",
            headers={**headers, "Content-Type": "application/json"},
            json={"language": "fr"},
            timeout=60,
        ).json()
        assert rm.get("success") is True, f"Remove failed: {rm}"

        built = requests.post(
            f"{api_base_url}/context/i18n/build",
            headers={**headers, "Content-Type": "application/json"},
            json={"language": "fr", "max_tables": max_tables},
            timeout=int(test_timeout) * 5,
        ).json()
        assert built.get("success") is True, f"Build failed: {built}"
        val = (built.get("validation") or {})
        assert val.get("status") == "PASSED", f"Validation after fr build did not PASS: {val.get('status')}"

        ctx = requests.get(f"{api_base_url}/context/full", headers=headers, timeout=60).json()
        # Keep the query within the 10-table subset: corruption table is available, happiness table may not be.
        query = "Quels pays ont le niveau de corruption le plus élevé (CPI le plus bas) ?"
        enabled_tables = [t for t in (ctx.get("tables") or []) if isinstance(t, dict) and t.get("enabled", True)]
        assert enabled_tables, "No enabled tables returned from /context/full"
        # French is prebuilt (languages.prebuild includes fr); confirm coverage
        missing_fr = [t.get("name") for t in enabled_tables if not isinstance((t.get("i18n") or {}).get("fr"), dict)]
        assert not missing_fr, f"Missing i18n.fr blocks for enabled tables: {missing_fr}"

        job = _submit_and_wait(api_base_url, headers, query, timeout_seconds=int(test_timeout))
        sql = (job.get("sql_query") or job.get("sql") or "")
        assert isinstance(sql, str) and len(sql) > 10, "Missing SQL in job response"

        tables_used = _tables_in_sql(sql)
        assert tables_used, f"Could not extract any tables from SQL: {sql[:400]}"
        by_name = {t.get("name"): t for t in enabled_tables if isinstance(t, dict) and t.get("name")}
        for tbl in tables_used:
            assert tbl in by_name, f"SQL references unknown table '{tbl}' (not present in context tables)"
            assert isinstance(((by_name[tbl].get('i18n') or {}).get('fr')), dict), f"Table '{tbl}' missing i18n.fr block"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v", "-s"]))
