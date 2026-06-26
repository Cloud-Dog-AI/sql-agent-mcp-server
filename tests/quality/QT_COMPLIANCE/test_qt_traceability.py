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

"""W28A-144 QT2.5 traceability baseline checks."""

from __future__ import annotations

from pathlib import Path
import re
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.quality, pytest.mark.pure, pytest.mark.fast]


PROJECT_ROOT = Path(__file__).resolve().parents[3]
REQ_RE = re.compile(r"\b(?:FR|NFR)-?\d+(?:\.\d+)?\b|\bR-DB-\d+\b", re.I)


def _tests_doc() -> Path:
    root = PROJECT_ROOT / "TESTS.md"
    docs = PROJECT_ROOT / "docs" / "TESTS.md"
    if root.exists():
        return root
    return docs
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-013")  # W28E-1806A semantic binding: traceability governance coverage


def test_qt2_5_tests_doc_has_traceability_column_and_ids() -> None:
    tests_path = _tests_doc()
    assert tests_path.exists(), "QT2.5 failed: TESTS.md missing"
    text = tests_path.read_text(encoding="utf-8", errors="ignore")
    assert "Traces To" in text or "Trace" in text, "QT2.5 failed: missing Traces To column in TESTS.md"
    assert REQ_RE.search(text), "QT2.5 failed: no requirement IDs found in TESTS.md"
import pytest

