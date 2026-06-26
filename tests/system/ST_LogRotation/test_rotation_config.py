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

from __future__ import annotations

from pathlib import Path
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.pure, pytest.mark.slow]



def _defaults_path() -> Path:
    root = Path(__file__).resolve().parents[3]
    path = root / "defaults.yaml"
    if path.exists():
        return path
    raise AssertionError("Missing defaults.yaml")
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")



def test_rotation_handler_configured() -> None:
    text = _defaults_path().read_text(encoding="utf-8")
    assert "rotation:" in text
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")



def test_rotation_parameters_from_config() -> None:
    text = _defaults_path().read_text(encoding="utf-8")
    assert "max_bytes" in text
    assert "backup_count" in text
    assert "compress" in text
