#!/usr/bin/env python3
"""
Root pytest configuration.

WHY THIS FILE EXISTS:
- Pytest parses CLI args before collecting tests.
- Options like `--env` must be registered early, so they must live in a root-level conftest.

RULES.md:
- Tests MUST require --env (handled in tests/conftest.py fixtures).
"""

from pathlib import Path


def pytest_addoption(parser):
    """Register global CLI options used across test suites."""
    project_root = Path(__file__).parent
    try:
        parser.addoption(
            "--env",
            action="store",
            default=None,
            help="Path to environment file (REQUIRED). Example: --env private/env-tb3",
        )
    except ValueError:
        # Some plugin stacks register --env before this root conftest.
        # Reuse existing option to avoid hard failure on startup.
        pass
    # Options used by IT2.6_LocalContextGeneration
    parser.addoption(
        "--context-json",
        action="store",
        default=None,
        help="Path to an existing context.json (optional, used by IT2.6)",
    )
    parser.addoption(
        "--system-context",
        action="store",
        default=None,
        help="Path to an existing system_context.md (optional, used by IT2.6)",
    )
    parser.addoption(
        "--generate-context",
        action="store_true",
        help="Generate new context.json (optional, used by IT2.6)",
    )
    parser.addoption(
        "--output-dir",
        action="store",
        default=str(project_root / "working" / "test_output"),
        help="Output directory for test results (used by IT2.6; defaults under working/)",
    )

