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

"""W28A-144 QT2.4 migration completeness baseline checks."""

from __future__ import annotations

from pathlib import Path
import re

import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.quality, pytest.mark.db, pytest.mark.fast]

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _src_files() -> list[Path]:
    src_root = PROJECT_ROOT / "src"
    if not src_root.exists():
        return []
    return sorted(
        p for p in src_root.rglob("*.py") if "__pycache__" not in p.parts and ".venv" not in p.parts
    )
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-013")  # W28E-1806A semantic binding: migration documentation coverage


def test_qt2_4_no_obvious_bespoke_platform_bypasses() -> None:
    """Guard only critical anti-patterns that are never acceptable."""

    patterns = {
        # Unsafe loader (SafeLoader must be explicit).
        "unsafe_yaml_load": re.compile(r"\byaml\.load\s*\("),
        # Hardcoded fallback secrets in getenv default value.
        "hardcoded_secret_default": re.compile(
            r"os\.getenv\(\s*['\"][A-Z0-9_]*(?:PASSWORD|SECRET|API_KEY|ACCESS_KEY|PRIVATE_KEY)['\"]\s*,\s*['\"][^'\"]+['\"]\s*\)"
        ),
    }

    violations: list[str] = []
    for path in _src_files():
        rel = path.relative_to(PROJECT_ROOT).as_posix()
        for line_no, line in enumerate(_read(path).splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            for name, regex in patterns.items():
                if regex.search(line):
                    violations.append(f"{name}: {rel}:{line_no}: {stripped}")

    assert not violations, "QT2.4 failed: bespoke migration leftovers detected:\n" + "\n".join(violations)
