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
UT1.6 - LlamaIndex Basic (smoke)

CRITICAL:
- Must not execute network calls at import time (pytest collection safety).
- Must use configuration from --env (no hardcoded URLs/models).
"""

import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")



def test_llamaindex_ollama_smoke(test_config):
    """
    Smoke test that LlamaIndex + Ollama client can be instantiated from config.

    NOTE: This does not run a full end-to-end query; it validates wiring and avoids
    long-running external calls during the unit test phase.
    """
    try:
        from llama_index.llms.ollama import Ollama  # type: ignore
    except Exception:
        pytest.skip("llama-index Ollama integration not installed")

    model = test_config.get("llm.model")
    base_url = test_config.get("llm.base_url")
    timeout = test_config.get("llm.query_timeout", 120)

    if not model or not base_url:
        pytest.skip("llm.model or llm.base_url not configured in --env")

    llm = Ollama(
        model=str(model),
        base_url=str(base_url),
        request_timeout=float(timeout),
        temperature=0.0,
    )
    assert llm is not None
