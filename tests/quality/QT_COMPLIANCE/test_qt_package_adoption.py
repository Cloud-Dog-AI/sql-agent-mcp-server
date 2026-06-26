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

"""W28A-144 QT2.2 platform package adoption baseline checks."""

from __future__ import annotations

from pathlib import Path
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.quality, pytest.mark.pure, pytest.mark.fast]


PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _src_text() -> str:
    src_root = PROJECT_ROOT / "src"
    if not src_root.exists():
        return ""
    return "\n".join(
        _read(path)
        for path in sorted(src_root.rglob("*.py"))
        if "__pycache__" not in path.parts and ".venv" not in path.parts
    )
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-013")  # W28E-1806A semantic binding: platform package adoption coverage


def test_qt2_2_platform_packages_adopted() -> None:
    src_text = _src_text()
    required_import_signals = [
        "cloud_dog_config",
        "cloud_dog_logging",
        "cloud_dog_api_kit",
        "cloud_dog_idam",
    ]
    missing = [name for name in required_import_signals if name not in src_text]
    assert not missing, "QT2.2 failed: missing platform package usage in src/: " + ", ".join(missing)
import pytest

