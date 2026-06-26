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

"""W28A-144 QT2.6 secrets separation checks."""

from __future__ import annotations

from pathlib import Path
import re
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.quality, pytest.mark.pure, pytest.mark.fast]

# Match real credential key markers while avoiding broad false positives (e.g., *_TOKENS).
SECRET_KEY_RE = re.compile(
    r"(^|_)(PASSWORD|SECRET|API_KEY|ACCESS_KEY|PRIVATE_KEY|AUTH_KEY|BEARER_TOKEN)(_|$)",
    re.I,
)
ASSIGNMENT_RE = re.compile(
    r"\b(?:password|secret|api[_-]?key|access[_-]?key|private[_-]?key|bearer[_-]?token)\b\s*=\s*['\"][^'\"]{3,}['\"]",
    re.I,
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _iter_py(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted(
        p for p in root.rglob("*.py") if "__pycache__" not in p.parts and ".venv" not in p.parts
    )


def _iter_env_files() -> list[Path]:
    paths: list[Path] = []
    for pattern in ("env", "env-example", "env*", "*.env", "env-*", "*.env-*", "tests/env-*", "private/env*"):
        paths.extend(PROJECT_ROOT.glob(pattern))
    unique = sorted({path.resolve() for path in paths if path.is_file()})
    return [Path(path) for path in unique]


def _is_placeholder(value: str) -> bool:
    cleaned = value.strip().strip('"').strip("'")
    if not cleaned:
        return True
    placeholders = {
        "changeme",
        "change-me",
        "example",
        "placeholder",
        "your-key",
        "your_token_here",
        "set-me",
        "dummy",
        "none",
        "null",
        "~",
        "test",
        "test-key",
        "test-api-key",
        "password",
        "admin",
    }
    return cleaned.lower() in placeholders
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-003")  # W28E-1806A semantic binding: secrets separation coverage


def test_qt2_6_no_hardcoded_secrets_in_source() -> None:
    """Ensure sensitive literals are not hardcoded in src/ Python modules."""
    violations: list[str] = []
    for path in _iter_py(PROJECT_ROOT / "src"):
        rel = path.relative_to(PROJECT_ROOT).as_posix()
        for line_no, line in enumerate(_read(path).splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if "os.getenv(" in line or "os.environ" in line or "${vault." in line:
                continue
            if ASSIGNMENT_RE.search(line):
                violations.append(f"{rel}:{line_no}: {stripped}")
    assert not violations, "QT2.6 hardcoded source secret assignments:\n" + "\n".join(violations)
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-003")  # W28E-1806A semantic binding: secrets separation coverage


def test_qt2_6_sensitive_env_values_use_vault_or_scoped_files() -> None:
    """Check sensitive env values are in Vault expressions or approved env scopes."""
    violations: list[str] = []
    for env_path in _iter_env_files():
        rel = env_path.relative_to(PROJECT_ROOT).as_posix()
        for line_no, line in enumerate(_read(env_path).splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            if not SECRET_KEY_RE.search(key):
                continue
            clean_value = value.split("#", 1)[0].strip().strip('"').strip("'")
            if not clean_value or clean_value.startswith("${vault.") or _is_placeholder(clean_value):
                continue

            in_test_env = rel.startswith("tests/env-")
            in_private_env = rel.startswith("private/env")
            in_repo_example = rel in {"env", "env-example"}
            if in_test_env or in_private_env or in_repo_example:
                continue
            violations.append(f"{rel}:{line_no}: {key} has non-vault sensitive value")

    assert not violations, "QT2.6 env-value separation violations:\n" + "\n".join(violations)
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-003")  # W28E-1806A semantic binding: secrets separation coverage


def test_qt2_6_defaults_config_do_not_embed_plain_secrets() -> None:
    """Check defaults/config YAML for plaintext sensitive values."""
    violations: list[str] = []
    for rel in ("defaults.yaml", "config.yaml"):
        path = PROJECT_ROOT / rel
        if not path.exists():
            continue
        for line_no, line in enumerate(_read(path).splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or ":" not in stripped:
                continue
            key, value = stripped.split(":", 1)
            norm_key = key.strip().lower()
            if norm_key not in {
                "api_key",
                "password",
                "secret",
                "access_key",
                "private_key",
                "auth_key",
                "bearer_token",
                "a2a_proxy_api_key",
                "mcp_proxy_api_key",
            }:
                continue
            val = value.split("#", 1)[0].strip().strip('"').strip("'")
            if not val or val.startswith("${vault.") or val in {"null", "~"} or _is_placeholder(val):
                continue
            violations.append(f"{rel}:{line_no}: {key.strip()} has plaintext value")

    assert not violations, "QT2.6 defaults/config plaintext secret violations:\n" + "\n".join(violations)
