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
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.quality, pytest.mark.pure, pytest.mark.fast]



def _defaults_path() -> Path:
    root = Path(__file__).resolve().parents[3]
    path = root / "defaults.yaml"
    if path.exists():
        return path
    raise AssertionError("Missing defaults.yaml")
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-019", "FR-106", "FR-107")  # W28E-1806A semantic binding: audit logging coverage



def test_defaults_yaml_has_integrity_config() -> None:
    text = _defaults_path().read_text(encoding="utf-8")
    assert "integrity:" in text
    assert "interval_seconds" in text
    assert "hash_algorithm" in text
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-019")  # W28E-1806A semantic binding: audit logging coverage



def test_defaults_yaml_has_rotation_config() -> None:
    text = _defaults_path().read_text(encoding="utf-8")
    assert "rotation:" in text
    assert "max_bytes" in text
    assert "backup_count" in text
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-019")  # W28E-1806A semantic binding: audit logging coverage



def test_defaults_yaml_has_retention_config() -> None:
    text = _defaults_path().read_text(encoding="utf-8")
    assert "retention:" in text
    assert "hot_days" in text
    assert "cold_days" in text
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-019")  # W28E-1806A semantic binding: audit logging coverage



def test_audit_events_doc_exists() -> None:
    root = Path(__file__).resolve().parents[3]
    doc = root / "docs" / "AUDIT-EVENTS.md"
    assert doc.exists()
    assert doc.read_text(encoding="utf-8").strip()
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-019")  # W28E-1806A semantic binding: audit logging coverage


def test_no_free_form_web_auth_access_log_strings_remain() -> None:
    root = Path(__file__).resolve().parents[3]
    text = (root / "src" / "servers" / "web" / "web_server.py").read_text(encoding="utf-8")
    banned = [
        "LOGIN SUCCESS",
        "LOGIN FAILED",
        "LOGOUT -",
        "HOME ACCESS -",
        "HOME REDIRECT -",
        "ACCESS - UserID:",
    ]
    for marker in banned:
        assert marker not in text, f"Found free-form auth/access log marker: {marker}"
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-019")  # W28E-1806A semantic binding: audit logging coverage


def test_api_server_module_logger_uses_project_logger_helper() -> None:
    root = Path(__file__).resolve().parents[3]
    text = (root / "src" / "servers" / "api" / "api_server.py").read_text(encoding="utf-8")
    assert "logging.getLogger('sql_agent_server.api')" not in text
@pytest.mark.QT
@pytest.mark.mcp
@pytest.mark.req("NF-019")  # W28E-1806A semantic binding: audit logging coverage


def test_startup_scripts_pass_server_and_instance_ids_to_logging() -> None:
    root = Path(__file__).resolve().parents[3]
    for relative_path in (
        ("start_api_server.py"),
        ("start_web_server.py"),
        ("start_a2a_server.py"),
        ("start_mcp_server.py"),
    ):
        text = (root / relative_path).read_text(encoding="utf-8")
        assert "server_id=config.get('app.server_id'" in text
        assert "instance_id=config.get('log.instance_id'" in text
