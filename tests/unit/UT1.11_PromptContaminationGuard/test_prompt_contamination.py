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
UT1.11 — Prompt Contamination Guard

Ensures that prompt files and system_context.md do NOT contain any
database-specific field names, table names, or domain terms from the
test database.

LLMs MUST call their tools (search_keywords, field_details, relationships)
to discover schema at runtime. Embedding names in prompts short-circuits
tool usage and creates prompts that only work for one database.

Related Requirements: AGENT-LESSONS §2.11
Related Tests: UT1.11
"""

import re
from pathlib import Path

import pytest

# Covers: AGENT-LESSONS §2.11
pytestmark = [pytest.mark.unit]

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent

# Known test-database-specific terms that MUST NOT appear in prompts.
# These are actual table/column names from the sql-agent test database.
# Generic terms like "table", "column", "metric" are allowed.
DENY_LIST = [
    r"corruption_perceptions?_index",
    r"corruption_perception_index",
    r"world_happiness_index",
    r"happiness_score",
    r"annual_vacation_days",
    r"cancer_incidence",
    r"average_sleep_duration",
    r"pm2_5",
    r"freedom_house",
    r"wb_findex",
    r"aon_medical",
    r"sugar_and_sweeteners",
    r"obesity_rate",
    r"healthy_life_expectancy",
    r"political_rights",
    r"civil_liberties",
    r"environmental_vulnerability",
    r"financial_inclusion",
]

# Compile into a single pattern (case-insensitive)
DENY_PATTERN = re.compile("|".join(DENY_LIST), re.IGNORECASE)

# Domain-specific query examples that embed test-case assumptions
DOMAIN_DENY_LIST = [
    r"most corrupt",
    r"highest happiness",
    r"lowest corruption",
    r"obesity rates",
    r"vacation days",
]
DOMAIN_DENY_PATTERN = re.compile("|".join(DOMAIN_DENY_LIST), re.IGNORECASE)


def _collect_prompt_files() -> list[Path]:
    """Collect all .txt prompt files from the prompts directory."""
    prompts_dir = PROJECT_ROOT / "prompts"
    if not prompts_dir.exists():
        return []
    files = list(prompts_dir.rglob("*.txt"))
    return sorted(files)


def _collect_system_context_files() -> list[Path]:
    """Collect system_context.md files from cache directories."""
    files = []
    for pattern in ["cache/*/system_context.md", "working/*/system_context.md"]:
        files.extend(PROJECT_ROOT.glob(pattern))
    return sorted(files)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_prompt_files_no_schema_contamination():
    """All prompt .txt files must be free of database-specific terms."""
    prompt_files = _collect_prompt_files()
    assert prompt_files, "No prompt files found in prompts/ directory"

    violations = []
    for filepath in prompt_files:
        # Skip README files
        if filepath.name.lower().startswith("readme"):
            continue
        content = filepath.read_text(encoding="utf-8")
        for line_num, line in enumerate(content.splitlines(), 1):
            match = DENY_PATTERN.search(line)
            if match:
                rel_path = filepath.relative_to(PROJECT_ROOT)
                violations.append(
                    f"  {rel_path}:{line_num}: found '{match.group()}' in: {line.strip()[:120]}"
                )

    if violations:
        msg = (
            f"PROMPT CONTAMINATION DETECTED — {len(violations)} violation(s).\n"
            "Prompts MUST NOT contain database-specific field/table names "
            "(AGENT-LESSONS §2.11).\n"
            "LLMs must call tools to discover schema at runtime.\n\n"
            + "\n".join(violations)
        )
        pytest.fail(msg)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_prompt_files_no_domain_query_contamination():
    """Prompt files must not embed domain-specific query examples as instructions."""
    prompt_files = _collect_prompt_files()
    assert prompt_files, "No prompt files found"

    violations = []
    for filepath in prompt_files:
        if filepath.name.lower().startswith("readme"):
            continue
        content = filepath.read_text(encoding="utf-8")
        for line_num, line in enumerate(content.splitlines(), 1):
            match = DOMAIN_DENY_PATTERN.search(line)
            if match:
                rel_path = filepath.relative_to(PROJECT_ROOT)
                violations.append(
                    f"  {rel_path}:{line_num}: found '{match.group()}' in: {line.strip()[:120]}"
                )

    if violations:
        msg = (
            f"DOMAIN QUERY CONTAMINATION DETECTED — {len(violations)} violation(s).\n"
            "Prompts MUST NOT embed domain-specific query examples as instructions "
            "(AGENT-LESSONS §2.11).\n\n"
            + "\n".join(violations)
        )
        pytest.fail(msg)
