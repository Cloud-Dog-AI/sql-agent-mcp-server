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

"""QT1.1/QT1.2/QT1.3 - Quality and compliance checks."""

from __future__ import annotations

from pathlib import Path
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.quality, pytest.mark.db, pytest.mark.fast]


PUBLIC_FILES = [
    Path("README.md"),
    Path("REQUIREMENTS.md"),
    Path("RULES.md"),
    Path("CONTEXT-SUMMARY.md"),
    Path("docs/REQUIREMENTS.md"),
    Path("docs/ARCHITECTURE.md"),
    Path("docs/TESTS.md"),
    Path("docs/BUILD.md"),
    Path("docs/DEPLOY.md"),
    Path("docs/API-REFERENCE.md"),
    Path("docs/ENV-REFERENCE.md"),
    *Path("tests").glob("env-*"),
    Path(".env.example"),
    Path("defaults.yaml"),
]



def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-003")  # W28E-1806A semantic binding: security compliance coverage



def test_qt1_1_no_secrets_in_public_docs_and_examples():
    forbidden_fragments = [
        "RiverTableOrange",
        "mysql://transparentborders",
        "BEGIN PRIVATE KEY",
        "vault token",
        "AWS_SECRET_ACCESS_KEY=",
    ]

    offenders: list[str] = []
    for path in PUBLIC_FILES:
        if not path.exists() or not path.is_file():
            continue
        text = _read_text(path)
        for fragment in forbidden_fragments:
            if fragment in text:
                offenders.append(f"{path}: {fragment}")

    assert not offenders, "Public docs/examples expose secret-like content:\n" + "\n".join(offenders)
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-003")  # W28E-1806A semantic binding: security compliance coverage



def test_qt1_2_log_endpoints_use_whitelist_not_user_path_concatenation():
    source = _read_text(Path("start_api_server.py"))

    assert 'log_paths = {' in source
    assert 'log_paths.get(str(log_type).lower())' in source
    assert 'Unknown log type' in source

    disallowed = [
        "open(log_type",
        "Path(log_type",
        "open(request.query_params.get('type')",
    ]
    for marker in disallowed:
        assert marker not in source
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-003")  # W28E-1806A semantic binding: security compliance coverage



def test_qt1_3_uk_english_compliance_in_public_strings():
    forbidden_us_spellings = [
        " color ",
        " colors ",
        " optimize ",
        " optimized ",
        " behavior ",
        " authorization ",
    ]

    offenders: list[str] = []
    for path in PUBLIC_FILES:
        if not path.exists() or not path.is_file():
            continue
        text = f" {_read_text(path).lower()} "
        for token in forbidden_us_spellings:
            if token in text:
                offenders.append(f"{path}: {token.strip()}")

    assert not offenders, "US spelling found in user-facing/public files:\n" + "\n".join(offenders)
