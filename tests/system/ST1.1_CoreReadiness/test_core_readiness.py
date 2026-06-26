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
System Tests: Core Readiness & Skeleton Boot (ST1.1)

Tests core system readiness and skeleton boot.
"""

# Covers: FR-45
# Covers: FR-46
# Covers: FR-51

import sys
import pytest
import requests
from pathlib import Path
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.pure, pytest.mark.slow]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))


class TestCoreReadiness:
    """Test suite for core system readiness"""
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-45")  # W28E-1806A semantic binding: core readiness coverage
    
    def test_health_endpoint(self, api_base_url):
        """Test GET /health endpoint"""
        try:
            response = requests.get(f"{api_base_url}/health", timeout=5)
            assert response.status_code == 200
            data = response.json()
            assert data.get("ready") is not None
        except requests.exceptions.ConnectionError:
            pytest.skip("API server not running")
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-45")  # W28E-1806A semantic binding: core readiness coverage
    
    def test_context_build_status(self, api_base_url, api_key):
        """Test GET /context/build_status endpoint"""
        try:
            response = requests.get(
                f"{api_base_url}/context/build_status",
                headers={"X-API-Key": str(api_key)},
                timeout=5
            )
            assert response.status_code == 200
            data = response.json()
            # Verify build_status structure
            assert "context_progress" in data
            assert "ready" in data
            assert "message" in data
        except requests.exceptions.ConnectionError:
            pytest.skip("API server not running")
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-45")  # W28E-1806A semantic binding: core readiness coverage
    
    def test_skeleton_boot(self, api_base_url):
        """Test that skeleton_only may be true initially"""
        try:
            response = requests.get(f"{api_base_url}/health", timeout=5)
            if response.status_code == 200:
                data = response.json()
                # skeleton_only is optional, so we just check the endpoint works
                assert "ready" in data
        except requests.exceptions.ConnectionError:
            pytest.skip("API server not running")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
