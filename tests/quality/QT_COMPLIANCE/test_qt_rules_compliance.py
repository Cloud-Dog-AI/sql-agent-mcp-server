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

"""W28A-144 QT2.1 RULES.md compliance baseline checks."""

from __future__ import annotations

from pathlib import Path
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.quality, pytest.mark.pure, pytest.mark.fast]


PROJECT_ROOT = Path(__file__).resolve().parents[3]
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-013")  # W28E-1806A semantic binding: rules compliance coverage


def test_qt2_1_rules_md_exists_and_has_core_sections() -> None:
    rules_path = PROJECT_ROOT / "RULES.md"
    assert rules_path.exists(), "QT2.1 failed: RULES.md missing"
    text = rules_path.read_text(encoding="utf-8", errors="ignore").lower()
    required_signals = ["environment", "testing", "hardcoded", "credential", "server"]
    missing = [token for token in required_signals if token not in text]
    assert not missing, "QT2.1 failed: RULES.md missing rule signals: " + ", ".join(missing)
import pytest

