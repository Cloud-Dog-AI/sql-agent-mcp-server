from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException


JOB_MANAGER_UNAVAILABLE_DETAIL = "Job manager not available yet; try again shortly."
JOB_STORE_UNAVAILABLE_DETAIL = "Job storage not available yet; try again shortly."

TERMINAL_JOB_STATUSES = {
    "completed",
    "failed",
    "cancelled",
    "canceled",
    "stopped",
    "timeout",
    "timed_out",
    "dead_lettered",
}


def require_job_manager(job_manager: Any) -> Any:
    if job_manager is None:
        raise HTTPException(status_code=503, detail=JOB_MANAGER_UNAVAILABLE_DETAIL)
    return job_manager


def require_job_db(job_db: Any) -> Any:
    if job_db is None:
        raise HTTPException(status_code=503, detail=JOB_STORE_UNAVAILABLE_DETAIL)
    return job_db


def enrich_persisted_job(db_job: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(db_job)
    result_json = enriched.get("result_json")
    if not result_json:
        return enriched

    try:
        result_data = json.loads(result_json)
    except (json.JSONDecodeError, TypeError):
        return enriched

    if "recommendations" in result_data:
        enriched["recommendations"] = result_data["recommendations"]
    return enriched


def get_job_snapshot(job_id: str, job_manager: Any, job_db: Any) -> dict[str, Any]:
    if job_manager is not None:
        job = job_manager.get_job(job_id)
        if job:
            if hasattr(job, "to_dict"):
                return job.to_dict()
            return dict(job)

    db_job = require_job_db(job_db).get_job(job_id)
    if db_job:
        return enrich_persisted_job(db_job)

    raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
