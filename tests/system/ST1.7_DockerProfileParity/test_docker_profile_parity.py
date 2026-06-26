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
ST1.7 - Docker Profile Parity (Config-Only)

Purpose:
- Provide a fast, non-invasive way to validate that a "docker-like" env profile is complete
  and consistent before attempting to start servers.

RULES.md alignment:
- Requires --env (fails hard if missing).
- No server start/stop.
- No direct DB/LLM calls.
- No hardcoded credentials/URLs (only checks presence/types).
"""

# Covers: FR-81
# Covers: FR-82

from __future__ import annotations

from pathlib import Path

import pytest

from tests.conftest import resolve_env_file_path
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.docker, pytest.mark.llm, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]



class TestDockerProfileParity:
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("NF-015")  # W28E-1806A semantic binding: docker profile parity coverage
    def test_01_env_file_contains_no_ignored_prefixed_keys(self, pytestconfig, test_config):
        # Terraform examples sometimes include leading "_" which the config loader does not read.
        # This test catches that early so the local debug profile matches runtime behaviour.
        env_file = resolve_env_file_path(pytestconfig.getoption("--env"))
        if not env_file:
            pytest.fail("CRITICAL ERROR: --env parameter is REQUIRED.")
        p = Path(env_file)
        txt = p.read_text(encoding="utf-8", errors="replace")
        bad = []
        for line in txt.splitlines():
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            if raw.startswith("_CLOUD_DOG__"):
                bad.append(raw.split("=", 1)[0])
        assert not bad, f"Env file contains ignored keys (remove leading underscore): {bad}"
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("NF-015")  # W28E-1806A semantic binding: docker profile parity coverage

    def test_02_required_minimums_present(self, test_config):
        # Minimal runtime requirements for a TB3-like docker profile
        assert str((test_config.get("db.uri") or "")).strip(), "db.uri missing"
        assert str((test_config.get("llm.base_url") or "")).strip(), "llm.base_url missing"
        assert str((test_config.get("llm.model") or "")).strip(), "llm.model missing"

        # Security must be explicitly configured for realistic runs
        assert str((test_config.get("api_server.api_key") or "")).strip(), "api_server.api_key missing"
        assert str((test_config.get("web_server.password") or "")).strip(), "web_server.password missing"
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("NF-015")  # W28E-1806A semantic binding: docker profile parity coverage

    def test_03_expected_profile_shape(self, test_config):
        # Interface enables should be bool-coercible
        for key in (
            "api_server.enabled",
            "web_server.enabled",
            "mcp_server.enabled",
            "a2a_server.enabled",
        ):
            v = test_config.get(key)
            assert v is not None, f"{key} missing"

        # Cache folder should be configured (either explicit env or defaults.yaml)
        cachefolder = str((test_config.get("app.cachefolder") or "")).strip()
        assert cachefolder, "app.cachefolder missing"
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("NF-015")  # W28E-1806A semantic binding: docker profile parity coverage

    def test_04_prompt_files_exist(self, test_config):
        # Ensure prompt filenames resolve to real files in the repo (pre-flight check only).
        project_root = Path(__file__).resolve().parents[3]
        sys_prompt = str(test_config.get("agent.system_prompt_filename") or test_config.get("agent.system_prompt") or "").strip()
        refine_prompt = str(test_config.get("context.enhancement.refinement_prompt_filename") or "").strip()

        # system_prompt can be inline; only enforce existence if it's a filename-like path
        if sys_prompt and sys_prompt.endswith(".txt"):
            assert (project_root / sys_prompt).exists(), f"Missing agent system prompt file: {sys_prompt}"

        if refine_prompt:
            assert (project_root / refine_prompt).exists(), f"Missing refinement prompt file: {refine_prompt}"
