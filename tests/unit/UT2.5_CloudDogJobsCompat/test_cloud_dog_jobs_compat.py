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

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from types import SimpleNamespace

from sqlalchemy import create_engine, inspect

from src.agent.cloud_dog_jobs_compat import CloudDogJobsRuntime, CloudDogJobsStore
import pytest
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_lifecycle_preserves_legacy_contract(tmp_path):
    db_path = tmp_path / "jobs.db"
    store = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=7, max_age="30d", max_records=1000)
    runtime = CloudDogJobsRuntime(max_concurrent=2, max_retries=3)
    runtime.set_job_db(store)

    job_id = runtime.create_job(
        question="List 3 countries",
        format_preference="json",
        request_metadata={
            "source": "api_direct",
            "client_ip": "127.0.0.1",
            "auth_method": "api_key",
            "auth_identity": "***abcd",
            "user_agent": "pytest",
        },
    )

    runtime.start_job(job_id, threading.current_thread())
    assert runtime.get_stats()["resources"]["llm-pool"]["used"] == 1
    runtime.update_progress(job_id, "Calling LLM...")
    runtime.complete_job(
        job_id,
        {
            "answer": "[Query Result]\n[]",
            "sql_query": "SELECT 1",
            "thinking": "done",
            "input_tokens": 10,
            "output_tokens": 5,
        },
    )

    job = runtime.get_job(job_id)
    persisted = store.get_job(job_id)

    assert job is not None
    assert job.status.value == "completed"
    assert persisted is not None
    assert persisted["job_id"] == job_id
    assert persisted["status"] == "completed"
    assert persisted["question"] == "List 3 countries"
    assert persisted["sql_query"] == "SELECT 1"
    assert persisted["request_source"] == "api_direct"
    assert persisted["request_auth_identity"] == "***abcd"
    assert persisted["result_json"]
    assert persisted["resources"] == {"llm-pool": 1}
    assert runtime.get_stats()["resources"]["llm-pool"]["used"] == 0
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_resource_pool_gates_llm_slots(tmp_path):
    db_path = tmp_path / "jobs.db"
    store = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=7, max_age="30d", max_records=1000)
    runtime = CloudDogJobsRuntime(
        max_concurrent=2,
        max_retries=3,
        resource_pool_name="llm-pool",
        resource_slots=1,
        resource_limit=1,
    )
    runtime.set_job_db(store)

    first = runtime.create_job(question="First", request_metadata={"source": "api_direct"})
    second = runtime.create_job(question="Second", request_metadata={"source": "api_direct"})

    assert runtime.start_job(first, threading.current_thread()) is True
    assert runtime.can_start_job() is False
    assert runtime.start_job(second, threading.current_thread()) is False
    assert runtime.get_stats()["resources"]["llm-pool"]["used"] == 1

    runtime.complete_job(first, {"answer": "ok", "sql_query": "SELECT 1", "thinking": "done"})

    assert runtime.can_start_job() is True
    assert runtime.start_job(second, threading.current_thread()) is True
    assert runtime.get_stats()["resources"]["llm-pool"]["used"] == 1
    runtime.complete_job(second, {"answer": "ok", "sql_query": "SELECT 2", "thinking": "done"})
    assert runtime.get_stats()["resources"]["llm-pool"]["used"] == 0
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_cancel_pending_updates_store(tmp_path):
    db_path = tmp_path / "jobs.db"
    store = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=1)
    runtime = CloudDogJobsRuntime(max_concurrent=1, max_retries=2)
    runtime.set_job_db(store)

    job_id = runtime.create_job(question="Cancel me", request_metadata={"source": "webui"})
    assert runtime.cancel_job(job_id) is True

    job = runtime.get_job(job_id)
    persisted = store.get_job(job_id)

    assert job is not None
    assert job.status.value == "cancelled"
    assert persisted is not None
    assert persisted["status"] == "cancelled"
    assert "Cancelled" in str(persisted["error"])
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_imports_legacy_jobs_table(tmp_path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            app_id INTEGER NOT NULL,
            job_id TEXT NOT NULL,
            guid TEXT NOT NULL UNIQUE,
            question TEXT NOT NULL,
            status TEXT NOT NULL,
            attempt INTEGER DEFAULT 1,
            max_attempts INTEGER DEFAULT 3,
            format_preference TEXT,
            system_prompt TEXT,
            system_context TEXT,
            combined_prompt TEXT,
            thinking TEXT,
            sql_query TEXT,
            answer TEXT,
            result_json TEXT,
            error TEXT,
            progress_message TEXT,
            input_tokens INTEGER,
            output_tokens INTEGER,
            processing_time_seconds FLOAT,
            created_at DATETIME,
            started_at DATETIME,
            completed_at DATETIME,
            request_source TEXT,
            request_ip TEXT,
            request_auth_method TEXT,
            request_auth_identity TEXT,
            request_user_agent TEXT,
            schema_version INTEGER DEFAULT 3
        )
        """
    )
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO jobs (
            app_id, job_id, guid, question, status, format_preference, thinking, sql_query, answer,
            result_json, progress_message, created_at, started_at, completed_at, request_source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            1,
            "JOB-001234",
            "guid-1234",
            "Legacy question",
            "completed",
            "json",
            "legacy thinking",
            "SELECT 42",
            "[Query Result]\n[]",
            '{"answer":"[Query Result]\\n[]"}',
            "Completed",
            now,
            now,
            now,
            "api_direct",
        ),
    )
    conn.commit()
    conn.close()

    store = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=1)
    migrated = store.get_job("JOB-001234")

    assert migrated is not None
    assert migrated["status"] == "completed"
    assert migrated["question"] == "Legacy question"
    assert migrated["sql_query"] == "SELECT 42"
    assert migrated["request_source"] == "api_direct"
    assert store.get_last_job_number() == 1234

    engine = create_engine(f"sqlite:///{db_path}", future=True)
    inspector = inspect(engine)
    columns = {column["name"] for column in inspector.get_columns("jobs")}
    assert {"payload", "meta", "job_type", "queue_name"}.issubset(columns)
    backup_tables = [name for name in inspector.get_table_names() if name.startswith("jobs_legacy_ps75_backup_")]
    assert backup_tables
    engine.dispose()


class _StubAuditLogger:
    def __init__(self) -> None:
        self.events = []

    def _build_event(self, event_type, actor, action, outcome, target=None, **details):
        return SimpleNamespace(
            event_type=event_type,
            actor=actor,
            action=action,
            outcome=outcome,
            target=target,
            details=details,
            correlation_id=None,
            trace_id=None,
            request_id=None,
        )

    def emit(self, event) -> None:
        self.events.append(event)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_records_native_lifecycle_metadata_and_audit(tmp_path):
    db_path = tmp_path / "jobs.db"
    audit_logger = _StubAuditLogger()
    store = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=11, max_age="30d", max_records=1000)
    runtime = CloudDogJobsRuntime(
        max_concurrent=1,
        max_retries=3,
        run_timeout_seconds=480,
        claim_timeout_seconds=60,
        retry_backoff_seconds=7,
        audit_logger=audit_logger,
    )
    runtime.set_job_db(store)

    job_id = runtime.create_job(
        question="List 3 countries",
        format_preference="json",
        request_metadata={
            "source": "api_direct",
            "client_ip": "127.0.0.1",
            "auth_method": "api_key",
            "auth_identity": "***abcd",
            "user_agent": "pytest",
            "request_id": "req-123",
            "correlation_id": "corr-123",
            "trace_id": "trace-123",
        },
    )

    runtime.block_job(job_id, "Queued, waiting for capacity (5s/10s)")
    runtime.start_job(job_id, threading.current_thread())
    runtime.update_progress(job_id, "Retry scheduled after SQL error (attempt 2/3)...")
    runtime.complete_job(
        job_id,
        {
            "answer": "[Query Result]\n[]",
            "sql_query": "SELECT 1",
            "thinking": "done",
            "input_tokens": 10,
            "output_tokens": 5,
        },
    )

    job = runtime.get_job(job_id)
    persisted = store.get_job(job_id)

    assert job is not None
    assert job.native_status == "succeeded"
    assert persisted is not None
    assert persisted["status"] == "completed"
    assert persisted["native_status"] == "succeeded"
    assert persisted["request_id"] == "req-123"
    assert persisted["correlation_id"] == "corr-123"
    assert persisted["trace_id"] == "trace-123"
    assert persisted["run_timeout_ms"] == 480000
    assert persisted["claim_timeout_ms"] == 60000
    assert persisted["result_ref"] == f"/jobs/{job_id}/result"
    assert persisted["progress"]["message"] == "Completed"
    statuses = [entry["status"] for entry in persisted["lifecycle_history"]]
    assert "created" in statuses
    assert "validated" in statuses
    assert "queued" in statuses
    assert "blocked" in statuses
    assert "dispatched" in statuses
    assert "running" in statuses
    assert "retry_wait" in statuses
    assert statuses[-1] == "succeeded"
    assert any(event.event_type == "job.submit" for event in audit_logger.events)
    assert any(event.action == "retry_wait" for event in audit_logger.events)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_retry_then_succeed_lifecycle(tmp_path):
    db_path = tmp_path / "jobs.db"
    audit_logger = _StubAuditLogger()
    store = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=21)
    runtime = CloudDogJobsRuntime(max_concurrent=1, max_retries=3, retry_backoff_seconds=7, audit_logger=audit_logger)
    runtime.set_job_db(store)

    job_id = runtime.create_job(question="Retry then succeed", request_metadata={"source": "api_direct"})
    assert runtime.schedule_job(job_id, reason="Scheduled after validation") is True
    runtime.start_job(job_id, threading.current_thread())
    runtime.update_progress(job_id, "Retry scheduled after SQL error (attempt 2/3)...")
    runtime.start_job(job_id, threading.current_thread())
    runtime.complete_job(job_id, {"answer": "ok", "sql_query": "SELECT 1", "thinking": "fixed"})

    persisted = store.get_job(job_id)

    assert persisted is not None
    assert persisted["status"] == "completed"
    statuses = [entry["status"] for entry in persisted["lifecycle_history"]]
    assert statuses[:4] == ["created", "validated", "queued", "scheduled"]
    assert statuses.count("running") >= 2
    assert "retry_wait" in statuses
    assert statuses[-1] == "succeeded"
    assert any(event.action == "schedule" for event in audit_logger.events)
    assert any(event.action == "retry_wait" for event in audit_logger.events)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_does_not_treat_correction_progress_as_retry_wait(tmp_path):
    db_path = tmp_path / "jobs.db"
    audit_logger = _StubAuditLogger()
    store = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=13, max_age="30d", max_records=1000)
    runtime = CloudDogJobsRuntime(
        max_concurrent=1,
        max_retries=3,
        run_timeout_seconds=480,
        claim_timeout_seconds=60,
        retry_backoff_seconds=7,
        audit_logger=audit_logger,
    )
    runtime.set_job_db(store)

    job_id = runtime.create_job(
        question="List 3 countries",
        format_preference="json",
        request_metadata={"source": "api_direct"},
    )

    runtime.start_job(job_id, threading.current_thread())
    runtime.update_progress(job_id, "SQL error detected, generating correction (attempt 2/3)...")

    persisted = store.get_job(job_id)

    assert persisted is not None
    statuses = [entry["status"] for entry in persisted["lifecycle_history"]]
    assert "retry_wait" not in statuses
    assert persisted["progress"]["message"] == "SQL error detected, generating correction (attempt 2/3)..."
    assert persisted["progress"].get("stage") != "retry_wait"
    assert not any(event.action == "retry_wait" for event in audit_logger.events)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_get_jobs_keeps_app_scope_when_latest_rows_are_other_apps(tmp_path):
    db_path = tmp_path / "jobs.db"

    store_app7 = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=7)
    runtime_app7 = CloudDogJobsRuntime(max_concurrent=1, max_retries=2)
    runtime_app7.set_job_db(store_app7)

    first_app7 = runtime_app7.create_job(question="App 7 first", request_metadata={"source": "api_direct"})
    second_app7 = runtime_app7.create_job(question="App 7 second", request_metadata={"source": "api_direct"})

    store_app8 = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=8)
    runtime_app8 = CloudDogJobsRuntime(max_concurrent=1, max_retries=2)
    runtime_app8.set_job_db(store_app8)

    runtime_app8.create_job(question="App 8 latest 1", request_metadata={"source": "api_direct"})
    runtime_app8.create_job(question="App 8 latest 2", request_metadata={"source": "api_direct"})

    jobs = store_app7.get_jobs(limit=2)

    assert [job["job_id"] for job in jobs] == [second_app7, first_app7]
    assert all(int(job["app_id"]) == 7 for job in jobs)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_marks_exhausted_retries_as_dead_lettered(tmp_path):
    db_path = tmp_path / "jobs.db"
    store = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=12)
    runtime = CloudDogJobsRuntime(max_concurrent=1, max_retries=3, retry_backoff_seconds=5)
    runtime.set_job_db(store)

    job_id = runtime.create_job(question="Cause SQL failure", request_metadata={"source": "api_direct"})
    runtime.start_job(job_id, threading.current_thread())
    runtime.fail_job(job_id, "SQL execution failed after 3 attempts: syntax error near FROM", {"sql_query": "SELECT"})

    job = runtime.get_job(job_id)
    persisted = store.get_job(job_id)

    assert job is not None
    assert job.native_status == "dead_lettered"
    assert job.status.value == "failed"
    assert persisted is not None
    assert persisted["status"] == "failed"
    assert persisted["native_status"] == "dead_lettered"
    assert persisted["last_error"]["message"].startswith("SQL execution failed after 3 attempts")
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_timeout_lifecycle(tmp_path):
    db_path = tmp_path / "jobs.db"
    store = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=22)
    runtime = CloudDogJobsRuntime(max_concurrent=1, max_retries=2)
    runtime.set_job_db(store)

    job_id = runtime.create_job(question="Time out", request_metadata={"source": "api_direct"})
    runtime.start_job(job_id, threading.current_thread())

    assert runtime.timeout_job(job_id, "Timed out waiting for warehouse") is True

    persisted = store.get_job(job_id)
    assert persisted is not None
    assert persisted["status"] == "failed"
    assert persisted["native_status"] == "timeout"
    assert persisted["last_error"]["message"] == "Timed out waiting for warehouse"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_cloud_dog_jobs_ttl_expiry_and_archive_lifecycle(tmp_path):
    db_path = tmp_path / "jobs.db"
    store = CloudDogJobsStore(f"sqlite:///{db_path}", app_id=23)
    runtime = CloudDogJobsRuntime(max_concurrent=1, max_retries=2)
    runtime.set_job_db(store)

    job_id = runtime.create_job(question="Expire then archive", request_metadata={"source": "api_direct"})
    runtime.start_job(job_id, threading.current_thread())

    assert runtime.expire_job_ttl(job_id, "TTL expired before retry window") is True
    assert runtime.archive_job(job_id, "Archived after retention") is True

    persisted = store.get_job(job_id)
    assert persisted is not None
    assert persisted["status"] == "failed"
    assert persisted["native_status"] == "archived"
    statuses = [entry["status"] for entry in persisted["lifecycle_history"]]
    assert "ttl_expired" in statuses
    assert statuses[-1] == "archived"
