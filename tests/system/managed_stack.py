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

"""Shared helpers for self-managed system-test stack control."""

from __future__ import annotations

from pathlib import Path
import subprocess
from tests.integration.managed_stack_helper import is_externally_managed_local_env
from typing import Optional


def normalise_env_option(raw_env: object) -> str:
    if raw_env is None:
        return ""
    if isinstance(raw_env, (list, tuple)):
        for item in raw_env:
            text = str(item or "").strip()
            if text:
                return text.split(",", 1)[0].strip()
        return ""
    text = str(raw_env or "").strip()
    if not text:
        return ""
    return text.split(",", 1)[0].strip()


def resolve_control_env_file(raw_env: object) -> str:
    selected = normalise_env_option(raw_env)
    if not selected:
        return ""

    env_path = Path(selected)
    if not env_path.exists():
        return ""

    # Preserve the original wrapper env. server_control.sh resolves
    # LOCAL_DOCKER_SOURCE_ENV itself and keeps the explicit env chain intact.
    return str(env_path)


def _read_env_file(env_file: str) -> dict[str, str]:
    values: dict[str, str] = {}
    path = Path(env_file)
    if not path.exists():
        return values

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def resolve_env_setting(env_file: str, key: str) -> Optional[str]:
    """
    Resolve an env setting through the wrapper chain used by LOCAL_DOCKER_SOURCE_ENV.
    Values in the selected wrapper env override values in the source env.
    """
    seen: set[Path] = set()

    def _resolve(path_str: str) -> Optional[str]:
        path = Path(path_str)
        if path in seen or not path.exists():
            return None
        seen.add(path)

        values = _read_env_file(str(path))
        if key in values and values[key] != "":
            return values[key]

        source_env = values.get("LOCAL_DOCKER_SOURCE_ENV", "").strip()
        if source_env:
            return _resolve(source_env)
        return None

    return _resolve(env_file)


def control_timeout_seconds(test_timeout: float) -> float:
    return max(300.0, min(float(test_timeout), 1800.0))


def run_control(
    env_file: str,
    action: str,
    *,
    control_env: dict[str, str],
    timeout_seconds: float = 300.0,
) -> subprocess.CompletedProcess:
    if action in {"force-stop-all", "start-all"} and is_externally_managed_local_env(
        resolved_env_file=env_file,
    ):
        return subprocess.CompletedProcess(
            ["./server_control.sh", "--env", env_file, action],
            0,
            "",
            "",
        )

    return subprocess.run(
        ["./server_control.sh", "--env", env_file, action],
        capture_output=True,
        text=True,
        env=control_env,
        timeout=timeout_seconds,
    )
