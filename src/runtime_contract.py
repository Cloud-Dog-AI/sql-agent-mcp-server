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
"""Project-local Python runtime contract for sql-agent-mcp-server (W28R-3021).

The remediated runtime for this service is Python 3.13 (CPython 3.13.x). This
module is the single source of truth for that contract; it is imported at package
initialisation and by the service entrypoints so that starting the service on an
older interpreter fails closed with a clear message instead of running on an
out-of-contract runtime.

Related:
- ``.python-version`` (repo runtime pin) -> 3.13
- ``pyproject.toml`` ``requires-python = ">=3.13"`` and ruff ``target-version = "py313"``
- ``Dockerfile`` internal ``cloud-dog/python-runtime:3.13-slim`` base
- ``tests/unit/UT1.140_RuntimeContract`` (unit/internal/req NF-060)
"""

from __future__ import annotations

import sys

# Minimum supported interpreter for the sql-agent-mcp-server runtime contract.
MINIMUM_PYTHON: tuple[int, int] = (3, 13)


class RuntimeContractError(RuntimeError):
    """Raised when the running interpreter is older than the required runtime."""


def is_runtime_satisfied(version_info: tuple[int, ...] | None = None) -> bool:
    """Return True if ``version_info`` (default: current interpreter) meets the contract."""
    vi = tuple(version_info) if version_info is not None else (sys.version_info.major, sys.version_info.minor)
    return vi[:2] >= MINIMUM_PYTHON


def enforce_runtime(raising: bool = True) -> bool:
    """Enforce the Python 3.13 runtime contract.

    Returns True when satisfied. When the interpreter is older than the required
    minimum, raises :class:`RuntimeContractError` (``raising=True``) or returns
    False (``raising=False``).
    """
    if is_runtime_satisfied():
        return True
    required = ".".join(str(p) for p in MINIMUM_PYTHON)
    running = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    message = (
        f"sql-agent-mcp-server requires Python >= {required} "
        f"(project runtime contract, W28R-3021), but is running on Python {running}."
    )
    if raising:
        raise RuntimeContractError(message)
    return False
