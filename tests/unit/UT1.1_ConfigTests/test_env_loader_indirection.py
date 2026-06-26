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

"""
Unit Tests: Env loader indirection support (UT1.1)

Validates LOCAL_DOCKER_SOURCE_ENV handling for server startup code paths.
"""

from __future__ import annotations

import os
from pathlib import Path

from src.utils.env_loader import MultiEnvLoader
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.docker, pytest.mark.db, pytest.mark.fast, pytest.mark.heavy]



def _write(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_load_multiple_env_files_expands_local_docker_source_env(tmp_path, monkeypatch):
    """Control env file should load source env values first, then override them."""
    source = tmp_path / "env-source"
    control = tmp_path / "env-control"
    _write(source, "CLOUD_DOG__DB__URI=mysql://example/db\nCLOUD_DOG__APP__SERVER_NAME=from_source\n")
    _write(
        control,
        "LOCAL_DOCKER_SOURCE_ENV=env-source\nCLOUD_DOG__APP__SERVER_NAME=from_control\n",
    )

    monkeypatch.delenv("CLOUD_DOG__DB__URI", raising=False)
    monkeypatch.delenv("CLOUD_DOG__APP__SERVER_NAME", raising=False)

    loader = MultiEnvLoader()
    assert loader.load_multiple_env_files([str(control)]) is True
    assert loader.loaded_vars["CLOUD_DOG__DB__URI"] == "mysql://example/db"
    # Control file must override source file value.
    assert loader.loaded_vars["CLOUD_DOG__APP__SERVER_NAME"] == "from_control"
    assert str(source) in loader.loaded_files
    assert str(control) in loader.loaded_files
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_os_environment_has_highest_precedence_over_env_files(tmp_path, monkeypatch):
    """Loader state must not mutate existing OS env values."""
    source = tmp_path / "env-source"
    control = tmp_path / "env-control"
    _write(source, "CLOUD_DOG__APP__SERVER_NAME=from_source\n")
    _write(control, "LOCAL_DOCKER_SOURCE_ENV=env-source\nCLOUD_DOG__APP__SERVER_NAME=from_control\n")

    monkeypatch.setenv("CLOUD_DOG__APP__SERVER_NAME", "from_os")

    loader = MultiEnvLoader()
    assert loader.load_multiple_env_files([str(control)]) is True
    assert loader.loaded_vars["CLOUD_DOG__APP__SERVER_NAME"] == "from_control"
    assert os.environ["CLOUD_DOG__APP__SERVER_NAME"] == "from_os"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_local_docker_source_env_missing_target_keeps_control_file(tmp_path, monkeypatch):
    """Missing source target should not block loading the control file itself."""
    control = tmp_path / "env-control"
    _write(control, "LOCAL_DOCKER_SOURCE_ENV=missing-profile\nCLOUD_DOG__API_SERVER__PORT=8040\n")

    monkeypatch.delenv("CLOUD_DOG__API_SERVER__PORT", raising=False)

    loader = MultiEnvLoader()
    assert loader.load_multiple_env_files([str(control)]) is True
    assert loader.loaded_vars["CLOUD_DOG__API_SERVER__PORT"] == "8040"
    assert str(control) in loader.loaded_files
