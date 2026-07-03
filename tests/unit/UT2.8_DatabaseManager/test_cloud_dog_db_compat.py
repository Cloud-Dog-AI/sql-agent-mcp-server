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

"""Unit coverage for the ``cloud_dog_db`` compatibility bridge."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import pytest


_MODULE_PATH = (
    Path(__file__).resolve().parents[3] / "src" / "database" / "cloud_dog_db_compat.py"
)
_SPEC = spec_from_file_location("cloud_dog_db_compat", _MODULE_PATH)
assert _SPEC and _SPEC.loader
_MODULE = module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
settings_from_db_uri = _MODULE.settings_from_db_uri
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_sqlite3_uri_maps_to_cloud_dog_db_sqlite_settings(tmp_path):
    db_path = tmp_path / "sample.sqlite"
    settings = settings_from_db_uri(f"sqlite3://{db_path}")

    assert settings.dialect.value == "sqlite"
    assert settings.database == str(db_path)
    assert settings.to_sync_url().startswith("sqlite+pysqlite:///")
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_mysql_uri_maps_to_explicit_cloud_dog_db_settings():
    uri = "mysql://<user>:<redacted>@example.com:3306/sampledb"
    settings = settings_from_db_uri(uri)

    assert settings.dialect.value == "mysql"
    assert settings.host == "example.com"
    assert settings.port == 3306
    assert settings.username == "user"
    assert settings.password.get_secret_value() == "pass"
    assert settings.database == "sampledb"
    assert settings.to_sync_url().startswith("mysql+pymysql://<user>:<redacted>@example.com:3306/sampledb")
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_postgresql_uri_maps_to_explicit_cloud_dog_db_settings():
    uri = "postgresql://<user>:<redacted>@example.com:5432/sampledb"
    settings = settings_from_db_uri(uri)

    assert settings.dialect.value == "postgresql"
    assert settings.host == "example.com"
    assert settings.port == 5432
    assert settings.username == "user"
    assert settings.password.get_secret_value() == "pass"
    assert settings.database == "sampledb"
    assert settings.to_sync_url().startswith("postgresql+psycopg://<user>:<redacted>@example.com:5432/sampledb")
