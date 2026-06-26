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
from types import SimpleNamespace

import pytest

from src.database.context_builder import ContextBuilder
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]



class _Cfg:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


class _DummyLLM:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def call_llm(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            return iter([self.payload])
        return self.payload


class _FailingLLM:
    def call_llm(self, **kwargs):
        raise RuntimeError("simulated llm error")


def _make_builder(llm_service):
    cb = ContextBuilder.__new__(ContextBuilder)
    cb.logger = logging.getLogger("test_database_metadata_streaming")
    cb.llm_service = llm_service
    cb.db_manager = SimpleNamespace(get_dialect=lambda: "mysql")
    cb.metadata_text = ""
    return cb


def _sample_tables():
    return [
        {
            "name": "countries",
            "title": "Countries",
            "description": "Country list",
            "schema": {"columns": {"iso_code": {}, "country_name": {}}},
            "row_count": 10,
        }
    ]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_database_metadata_generation_uses_non_stream_json_mode(monkeypatch):
    payload = (
        '{"description":"d","scope":"s",'
        '"keywords":["k1","k2"],"themes":["t1"],"use_cases":["u1"]}'
    )
    llm = _DummyLLM(payload)
    cb = _make_builder(llm)

    fake_cfg = lambda: _Cfg(
        {
            "context.enhancement.gap_filling.llm_only": False,
            "context.enhancement.llm_timeout": 120,
            "context.enhancement.llm_json_format": "json",
            "context.database_metadata.min_description_chars": 1,
            "context.database_metadata.min_scope_chars": 1,
            "context.database_metadata.min_keywords": 1,
            "context.database_metadata.min_themes": 1,
            "context.database_metadata.min_use_cases": 1,
        }
    )
    # Patch both the canonical location and the already-imported binding in
    # context_builder so that helpers like _get_llm_json_format (which use the
    # module-level import) also see the mock config.
    monkeypatch.setattr("src.config.get_config", fake_cfg, raising=False)
    monkeypatch.setattr(
        "src.database.context_builder.get_config", fake_cfg, raising=False,
    )

    result = cb._generate_database_metadata_with_llm(
        tables_array=_sample_tables(),
        table_metadata={},
        common_columns={"iso_code": ["countries"]},
    )

    assert result["description"] == "d"
    assert llm.calls, "Expected llm_service.call_llm to be invoked"
    assert llm.calls[0]["stream"] is False
    assert isinstance(llm.calls[0]["format"], dict)
    assert llm.calls[0]["format"]["type"] == "object"
    assert "description" in llm.calls[0]["format"]["properties"]
    assert "keywords" in llm.calls[0]["format"]["required"]
    assert llm.calls[0]["timeout"] == 120
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_database_metadata_generation_llm_only_raises(monkeypatch):
    cb = _make_builder(_FailingLLM())

    fake_cfg = lambda: _Cfg(
        {
            "context.enhancement.gap_filling.llm_only": True,
            "context.enhancement.llm_timeout": 30,
        }
    )
    monkeypatch.setattr("src.config.get_config", fake_cfg, raising=False)
    monkeypatch.setattr(
        "src.database.context_builder.get_config", fake_cfg, raising=False,
    )

    with pytest.raises(RuntimeError, match=r"\[DATABASE_METADATA\]\[LLM_ONLY\]"):
        cb._generate_database_metadata_with_llm(
            tables_array=_sample_tables(),
            table_metadata={},
            common_columns={},
        )
