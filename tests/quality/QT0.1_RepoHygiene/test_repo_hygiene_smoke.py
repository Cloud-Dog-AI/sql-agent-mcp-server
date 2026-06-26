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

"""QT0.1 - Repository hygiene smoke checks (documentation/layout only)."""

from pathlib import Path
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.quality, pytest.mark.pure, pytest.mark.fast]



REQUIRED_ROOT_FILES = [
    "README.md",
    "RULES.md",
    "CONTEXT-SUMMARY.md",
    "pyproject.toml",
    "defaults.yaml",
    ".env.example",
    ".gitignore",
]

REQUIRED_DOC_FILES = [
    "docs/REQUIREMENTS.md",
    "docs/ARCHITECTURE.md",
    "docs/TESTS.md",
    "docs/BUILD.md",
    "docs/DEPLOY.md",
    "docs/API-REFERENCE.md",
    "docs/ENV-REFERENCE.md",
]
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-013")  # W28E-1806A semantic binding: repository hygiene governance coverage


def test_required_root_files_exist():
    for rel in REQUIRED_ROOT_FILES:
        assert Path(rel).is_file(), f"Missing required root file: {rel}"
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-013")  # W28E-1806A semantic binding: repository hygiene governance coverage


def test_required_docs_exist():
    for rel in REQUIRED_DOC_FILES:
        p = Path(rel)
        assert p.is_file(), f"Missing required docs file: {rel}"
        assert p.stat().st_size > 0, f"Docs file is empty: {rel}"
import pytest

