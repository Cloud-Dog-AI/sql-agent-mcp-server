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
IT2.7 Context Integrity Tests - Configuration

Handles --env parameter for all IT2.7 tests.
CRITICAL: Tests MUST be run with --env parameter.

Usage:
    pytest --env private/env-test-it27 tests/integration/IT2.7_ContextIntegrity/
"""

import os
from pathlib import Path
import subprocess
import time

import pytest
import requests

from tests.conftest import resolve_env_file_path
from src.config.config_manager import get_config


def pytest_addoption(parser):
    """Add --env command line option (if not already added)"""
    # Check if --env already exists (may be added by root conftest)
    try:
        parser.addoption(
            "--env",
            action="store",
            default=None,
            help="Environment file path (REQUIRED). Example: --env private/env-test-it27"
        )
    except ValueError:
        # --env already added by another conftest, skip
        pass


@pytest.fixture(scope="session")
def env_file(request):
    """
    Get environment file from --env parameter.

    FAILS HARD if --env not provided (per CURSOR-RULES.md and TEST-SCRIPT.md).
    """
    env = resolve_env_file_path(request.config.getoption("--env"))
    if not env:
        pytest.fail(
            "\n\n"
            + "="*80 + "\n"
            + "CRITICAL ERROR: --env parameter is REQUIRED\n"
            + "="*80 + "\n"
            + "All IT2.7 tests MUST be run with --env parameter.\n\n"
            + "Usage:\n"
            + "  pytest --env private/env-test-it27 tests/integration/IT2.7_ContextIntegrity/\n\n"
            + "This ensures:\n"
            + "  - No hardcoded values\n"
            + "  - Tests work in ANY environment\n"
            + "  - 100% compliance with CURSOR-RULES.md Rule 15\n"
            + "  - 100% compliance with TEST-SCRIPT.md requirements\n"
            + "="*80
        )
    return env


@pytest.fixture(scope="session", autouse=True)
def managed_it27_api(env_file, tmp_path_factory):
    """
    Start the API server for IT2.7 from the selected env profile.

    These integrity tests assume a live API on the configured localhost port,
    so make that contract explicit instead of relying on ambient state from
    previously executed integration files.
    """
    project_root = Path(__file__).resolve().parents[3]
    config = get_config(env_file=env_file)
    api_url = str(config.get("api_server", {}).get("url") or "").rstrip("/")
    if not api_url:
        pytest.fail("CRITICAL ERROR: api_server.url not configured for IT2.7")

    control_env = dict(os.environ)
    control_env["CLOUD_DOG_SERVER_PID_DIR"] = str(tmp_path_factory.mktemp("it27-pids"))

    subprocess.run(
        ["./server_control.sh", "--env", env_file, "force-stop", "api"],
        capture_output=True,
        text=True,
        cwd=project_root,
        env=control_env,
    )
    started = subprocess.run(
        ["./server_control.sh", "--env", env_file, "start", "api"],
        capture_output=True,
        text=True,
        cwd=project_root,
        env=control_env,
        timeout=300,
    )
    if started.returncode != 0:
        pytest.fail(
            "IT2.7 API startup failed:\n"
            f"STDOUT:\n{started.stdout}\n"
            f"STDERR:\n{started.stderr}"
        )

    deadline = time.time() + 120
    last_error = None
    while time.time() < deadline:
        try:
            response = requests.get(f"{api_url}/health", timeout=10)
            if response.status_code == 200:
                break
        except requests.RequestException as exc:
            last_error = exc
        time.sleep(2)
    else:
        pytest.fail(f"IT2.7 API did not become healthy at {api_url}/health: {last_error}")

    try:
        yield
    finally:
        subprocess.run(
            ["./server_control.sh", "--env", env_file, "force-stop", "api"],
            capture_output=True,
            text=True,
            cwd=project_root,
            env=control_env,
        )
