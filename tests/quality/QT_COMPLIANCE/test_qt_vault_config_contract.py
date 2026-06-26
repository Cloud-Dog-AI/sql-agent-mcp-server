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

"""W28A-144 QT2.3 Vault config contract baseline checks."""

from __future__ import annotations

from pathlib import Path
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.quality, pytest.mark.mcp, pytest.mark.fast]


PROJECT_ROOT = Path(__file__).resolve().parents[3]


SENSITIVE_CONFIG_KEYS = {
    "api_key",
    "password",
    "secret",
    "access_key",
    "private_key",
    "auth_key",
    "bearer_token",
    "a2a_proxy_api_key",
    "mcp_proxy_api_key",
}


def _is_placeholder(value: str) -> bool:
    cleaned = value.strip().strip('"').strip("'")
    return cleaned.lower() in {
        "",
        "changeme",
        "change-me",
        "example",
        "placeholder",
        "your-key",
        "test",
        "test-key",
        "test-api-key",
        "null",
        "~",
    }


def _scan_yaml(path: Path) -> list[str]:
    violations: list[str] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        norm_key = key.strip().lower()
        if norm_key not in SENSITIVE_CONFIG_KEYS:
            continue
        val = value.split("#", 1)[0].strip().strip('"').strip("'")
        if not val or val.startswith("${vault.") or _is_placeholder(val):
            continue
        violations.append(f"{path.name}:{line_no}:{key.strip()}")
    return violations
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-003")  # W28E-1806A semantic binding: vault configuration security coverage


def test_qt2_3_defaults_config_use_vault_expressions() -> None:
    violations: list[str] = []
    for name in ("defaults.yaml", "config.yaml"):
        path = PROJECT_ROOT / name
        if path.exists():
            violations.extend(_scan_yaml(path))
    assert not violations, "QT2.3 failed: sensitive config keys without vault refs:\n" + "\n".join(violations)
import pytest

