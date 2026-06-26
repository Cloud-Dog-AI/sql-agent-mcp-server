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

import logging

from src.tools.measurement_terms_manager import MeasurementTermsManager
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]



class _FakeLLMService:
    def __init__(self, response_text):
        self.response_text = response_text
        self.calls = []

    def call_llm(self, **kwargs):
        self.calls.append(kwargs)
        return self.response_text


def _base_config(tmp_path):
    return {
        "llm.base_url": "https://example.invalid",
        "llm.model": "test-model",
        "llm.query_timeout": 45,
        "app.cachefolder": str(tmp_path / "cache"),
        "context.cache_dir": str(tmp_path / "cache"),
        "search.language": "en",
    }
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_generate_terms_uses_injected_llm_service(tmp_path):
    fake = _FakeLLMService('["total","promedio","suma"]')
    manager = MeasurementTermsManager(
        _base_config(tmp_path),
        logger=logging.getLogger("test_measurement_terms"),
        llm_service=fake,
    )

    terms = manager.generate_terms_for_language("es")

    assert terms == ["total", "promedio", "suma"]
    assert len(fake.calls) == 1
    assert fake.calls[0]["stream"] is False
    assert fake.calls[0]["model"] == "test-model"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_generate_terms_lazily_initializes_unified_llm_service(monkeypatch, tmp_path):
    constructed = {"count": 0}
    fake = _FakeLLMService('["sumar","media"]')

    class _Factory:
        def __init__(self, config, logger=None):
            _ = (config, logger)
            constructed["count"] += 1

        def call_llm(self, **kwargs):
            return fake.call_llm(**kwargs)

    monkeypatch.setattr("src.tools.measurement_terms_manager.LLMService", _Factory)

    manager = MeasurementTermsManager(
        _base_config(tmp_path),
        logger=logging.getLogger("test_measurement_terms_lazy"),
    )

    terms = manager.generate_terms_for_language("fr")

    assert terms == ["sumar", "media"]
    assert constructed["count"] == 1
    assert len(fake.calls) == 1
