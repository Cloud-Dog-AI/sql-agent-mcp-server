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
Unit Tests: pytest env resolution behavior (UT1.1)

Ensures pytest-side env selection preserves control profiles so per-suite
overrides in files like tests/env-AT are not silently discarded.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.conftest import resolve_env_file_path


_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.fast]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_resolve_env_file_path_preserves_control_profile(tmp_path: Path):
    source = tmp_path / "env-source"
    control = tmp_path / "env-control"

    source.write_text("CLOUD_DOG__DB__URI=mysql://example/db\n", encoding="utf-8")
    control.write_text(
        "LOCAL_DOCKER_SOURCE_ENV=env-source\n"
        "CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT=\n",
        encoding="utf-8",
    )

    assert resolve_env_file_path(str(control)) == str(control)
