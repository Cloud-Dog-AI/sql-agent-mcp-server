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
System Tests: Config Loading Chain (ST1.5)

Validates that /config reflects the full configuration chain:
os.environ -> env file(s) -> config.yaml -> defaults.yaml
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.pure, pytest.mark.slow]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from src.utils.env_loader import parse_env_file_values
from tests.conftest import resolve_env_file_path


_SENSITIVE_SUBSTRINGS = (
    "password",
    "api_key",
    "secret",
    "token",
    "credential",
    "private_key",
    "uri",
)


def _is_sensitive_key(key: str) -> bool:
    key_l = (key or "").lower()
    return any(part in key_l for part in _SENSITIVE_SUBSTRINGS)


def _env_key_to_path(key: str) -> str:
    return key.replace("CLOUD_DOG__", "").lower().replace("__", ".")


def _flatten(prefix: str, obj: Any, out: Dict[str, Any]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            _flatten(path, v, out)
    else:
        out[prefix] = obj


def _parse_value(value: str) -> Any:
    value_upper = value.upper()
    if value_upper == "TRUE":
        return True
    if value_upper == "FALSE":
        return False
    if value_upper in ("NULL", "NONE"):
        return None
    try:
        return json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError):
        pass
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    return value


def _normalize_expected_scalar(value: Any) -> Any:
    if isinstance(value, str) and len(value) >= 2 and value[0] == value[-1] and value[0] in {"\"", "'"}:
        return value[1:-1]
    return value
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_config_endpoint_reflects_env_and_yaml_chain(api_base_url, api_key, test_config, request):
    env_file = resolve_env_file_path(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("CRITICAL ERROR: --env parameter is REQUIRED for config validation")

    env_values = parse_env_file_values(str(env_file))
    if not env_values:
        pytest.fail(f"CRITICAL ERROR: env file empty or unreadable: {env_file}")

    try:
        response = requests.get(
            f"{api_base_url}/config",
            headers={"X-API-Key": str(api_key)},
            timeout=10,
        )
    except requests.exceptions.ConnectionError:
        pytest.skip("API server not running")
    if response.status_code in (401, 403):
        pytest.skip("Runtime API credentials do not match requested --env profile; skipping strict config parity check")

    assert response.status_code == 200, response.text[:200]
    payload = response.json()
    assert isinstance(payload, dict)
    if payload.get("error"):
        pytest.fail(f"/config returned error: {payload.get('error')}")

    actual_flat: Dict[str, Any] = {}
    _flatten("", payload, actual_flat)

    expected_flat: Dict[str, Any] = {}
    _flatten("", test_config.get_all(), expected_flat)

    runtime = payload.get("_runtime") or {}
    validation = runtime.get("config_validation") or {}
    env_overrides = set(validation.get("env_overrides") or [])
    assert validation, "Missing _runtime.config_validation in /config response"
    assert validation.get("env_ok") is True, f"ENV validation failed: {validation}"
    assert validation.get("chain_ok") is True, f"Config-chain validation failed: {validation}"

    runtime_env_files = [str(x) for x in (validation.get("env_files") or [])]
    requested_env_name = Path(env_file).name
    if runtime_env_files and not any(str(x).endswith(requested_env_name) for x in runtime_env_files):
        pytest.skip(
            f"Runtime server env_files={runtime_env_files} does not match requested --env {requested_env_name}; skipping strict config parity check"
        )

    # 1) Every CLOUD_DOG__ value from --env that maps to a known config key
    # must appear in /config (unless sensitive/overridden).
    missing = []
    mismatched = []
    for key, raw_value in env_values.items():
        if not key.startswith("CLOUD_DOG__"):
            continue
        path = _env_key_to_path(key)
        if path not in expected_flat:
            # Ignore env keys outside the current config schema.
            continue
        if _is_sensitive_key(path):
            continue
        if any(path in item for item in env_overrides):
            continue
        expected = _parse_value(raw_value)
        if path not in actual_flat:
            missing.append(path)
            continue
        if actual_flat.get(path) != expected:
            mismatched.append((path, expected, actual_flat.get(path)))

    assert not missing, f"Missing /config keys from env file: {missing}"
    assert not mismatched, f"/config values do not match env file: {mismatched[:10]}"

    # 2) /config must match the merged config (defaults.yaml + config.yaml + env + os.environ)
    yaml_missing = []
    yaml_mismatched = []
    for path, expected in expected_flat.items():
        expected = _normalize_expected_scalar(expected)
        if expected is None or isinstance(expected, (dict, list)):
            continue
        if _is_sensitive_key(path):
            continue
        if path not in actual_flat:
            yaml_missing.append(path)
            continue
        if actual_flat.get(path) != expected:
            yaml_mismatched.append((path, expected, actual_flat.get(path)))

    assert not yaml_missing, f"Missing /config keys from merged config: {yaml_missing[:20]}"
    assert not yaml_mismatched, f"/config values do not match merged config: {yaml_mismatched[:10]}"
