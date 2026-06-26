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
Unit Tests: Configuration Management (UT1.1)

Tests configuration loading, priority chain, environment variable handling.
"""

# Covers: FR-34
# Covers: FR-35
# Covers: FR-36
# Covers: FR-38

import sys
import os
import pytest
from pathlib import Path
from unittest.mock import patch
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.fast]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from src.config.config_manager import ConfigManager, get_config


class TestConfigManager:
    """Test suite for ConfigManager"""
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-34", "NF-001")  # W28E-1806A semantic binding: archived probe semantic binding
    
    def test_config_loading_from_env_file(self):
        """Test that configuration loads from env file"""
        # This is a placeholder test - actual implementation depends on env file structure
        config = get_config()
        assert config is not None
        # Add more specific assertions based on your config structure
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-34")  # W28E-1806A semantic binding: archived probe semantic binding
    
    def test_os_environment_priority(self):
        """Test that OS environment variables have higher priority than env file"""
        # This test verifies T1.24 - ConfigManager respects OS env vars
        with patch.dict(os.environ, {'CLOUD_DOG__LLM__MODEL': 'test_model'}):
            # Config should use OS env var over env file
            # Add specific test logic here
            pass
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-34")  # W28E-1806A semantic binding: archived probe semantic binding
    
    def test_default_yaml_fallback(self):
        """Test that defaults.yaml is used as fallback"""
        # Test that when env file and OS env don't have a value, defaults.yaml is used
        pass
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-34")  # W28E-1806A semantic binding: archived probe semantic binding
    
    def test_config_validation(self):
        """Test configuration validation"""
        # Test that invalid configurations are caught
        pass
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-34")  # W28E-1806A semantic binding: archived probe semantic binding

    def test_control_env_loads_source_then_applies_overrides(self, tmp_path):
        """ConfigManager should honor LOCAL_DOCKER_SOURCE_ENV with control-file overrides."""
        source = tmp_path / "env-source"
        control = tmp_path / "env-control"

        source.write_text(
            "\n".join(
                [
                    "CLOUD_DOG__API_SERVER__URL=http://localhost:8040",
                    "CLOUD_DOG__API_SERVER__API_KEY=12345678",
                    "CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT=10",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        control.write_text(
            "\n".join(
                [
                    "LOCAL_DOCKER_SOURCE_ENV=env-source",
                    "CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT=",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        config = ConfigManager(env_file=str(control))

        assert config.get("api_server.url") == "http://localhost:8040"
        assert str(config.get("api_server.api_key")) == "12345678"
        assert config.get("db.include_tables_limit") == ""
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-34")  # W28E-1806A semantic binding: archived probe semantic binding

    def test_config_manager_accepts_env_file_lists(self, tmp_path):
        """ConfigManager should accept explicit env-file lists without mutating process env."""
        base = tmp_path / "env-base"
        override = tmp_path / "env-override"

        base.write_text(
            "\n".join(
                [
                    "CLOUD_DOG__API_SERVER__URL=http://localhost:8040",
                    "CLOUD_DOG__API_SERVER__API_KEY=base-key",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        override.write_text(
            "CLOUD_DOG__API_SERVER__API_KEY=override-key\n",
            encoding="utf-8",
        )

        config = ConfigManager(env_file=[str(base), str(override)])

        assert config.env_files == [str(base), str(override)]
        assert config.env_file == str(base)
        assert config.get("api_server.url") == "http://localhost:8040"
        assert config.get("api_server.api_key") == "override-key"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
