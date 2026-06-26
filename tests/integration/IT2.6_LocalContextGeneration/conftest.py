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

import pytest
from pathlib import Path
from typing import Callable, Iterable, List


@pytest.fixture(scope="session")
def it26_config(test_config):
    """Alias for shared test ConfigManager (requires --env)."""
    return test_config


@pytest.fixture(scope="session")
def it26_db_uri(it26_config) -> str:
    uri = it26_config.get("db.uri")
    if not uri:
        pytest.fail("CRITICAL ERROR: db.uri is not configured (required for IT2.6)")
    return str(uri)


@pytest.fixture(scope="session")
def it26_db_manager(it26_db_uri):
    """Real database manager connected using db.uri."""
    from src.database.db_manager import DatabaseManager
    from src.utils import setup_logging

    logger = setup_logging(log_level="INFO", log_console=True, app_name="it2_6_db")

    db = DatabaseManager(it26_db_uri, logger=logger)
    if not db.connect():
        pytest.fail("CRITICAL ERROR: failed to connect to database using db.uri (IT2.6 requires real DB)")
    yield db
    try:
        db.disconnect()
    except Exception:
        pass


@pytest.fixture(scope="session")
def it26_llm_client(it26_config):
    """
    Real LLM client for IT2.6 (env-driven).

    IT2.6 is a local context generation suite: if the environment does not provide
    a usable LLM configuration, tests should fail hard (no skips).
    """
    from src.llm.llm_manager import LLMManager
    from src.utils import setup_logging

    logger = setup_logging(log_level="INFO", log_console=True, app_name="it2_6_llm")
    mgr = LLMManager(it26_config, logger=logger)
    if not mgr.connect():
        pytest.fail("CRITICAL ERROR: failed to connect to LLM (IT2.6 requires real LLM)")
    llm = mgr.get_llm()
    if not llm:
        pytest.fail("CRITICAL ERROR: LLM client not available after connect() (IT2.6)")
    return llm


@pytest.fixture(scope="session")
def it26_cache_root(tmp_path_factory) -> Path:
    """Per-session cache root for IT2.6 (never touches repo cache)."""
    return tmp_path_factory.mktemp("it2_6_local_context")


@pytest.fixture(scope="session")
def it26_pick_tables(it26_db_manager) -> Callable[[int], List[str]]:
    """
    Return a function that picks N table names deterministically from the target DB.

    Selection is dataset-agnostic: chooses tables in sorted name order.
    """

    def _pick(n: int) -> List[str]:
        if n <= 0:
            raise ValueError("n must be >= 1")
        schemas = it26_db_manager.get_all_schemas() or {}
        names = sorted([str(k) for k in schemas.keys() if str(k).strip()])
        if len(names) < n:
            pytest.fail(f"CRITICAL ERROR: need at least {n} tables in database, found {len(names)}")
        return names[:n]

    return _pick


@pytest.fixture(scope="session")
def it26_context_builder_factory(
    it26_config, it26_db_manager, it26_llm_client
) -> Callable[[Path, Iterable[str]], "ContextBuilder"]:
    """Factory for ContextBuilder using env-driven config values."""
    from src.database.context_builder import ContextBuilder
    from src.utils import setup_logging

    logger = setup_logging(log_level="INFO", log_console=True, app_name="it2_6_context")

    def _make(cache_dir: Path, include_tables: Iterable[str]) -> ContextBuilder:
        include_csv = ",".join([t for t in include_tables if str(t).strip()])
        exclude_tables = it26_config.get("db.exclude_tables")
        return ContextBuilder(
            db_manager=it26_db_manager,
            cache_folder=str(cache_dir),
            context_ttl=int(it26_config.get("db.context_ttl") or 3600),
            max_records=int(it26_config.get("db.context_max_records") or 10),
            metadata_text=str(it26_config.get("db.metadata_text") or "") or None,
            metadata_table=str(it26_config.get("db.metadata_table") or "") or None,
            field_analysis_enabled=bool(it26_config.get("db.field_analysis_enabled")),
            field_analysis_max_records=int(it26_config.get("db.field_analysis_max_records") or 1000),
            field_analysis_max_varchar_length=int(it26_config.get("db.field_analysis_max_varchar_length") or 256),
            field_analysis_timeout_per_field=int(it26_config.get("db.field_analysis_timeout_per_field") or 120),
            field_analysis_max_fields=int(it26_config.get("db.field_analysis_max_fields") or 500),
            # Some legacy enrichment/gap-filling paths are gated on llm_client.
            # Provide a real env-driven client so these tests exercise the full pipeline.
            llm_client=it26_llm_client,
            logger=logger,
            skip_field_analysis=bool(it26_config.get("db.skip_field_analysis") or it26_config.get("skip_field_analysis") or False),
            include_tables=include_csv,
            exclude_tables=str(exclude_tables) if exclude_tables else None,
        )

    return _make
