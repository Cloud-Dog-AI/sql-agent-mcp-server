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
Shared async helper functions for AT1.* Application Tests

Uses proper async patterns from src/ codebase:
- httpx.AsyncClient for async HTTP requests
- asyncio.sleep for polling intervals
- Proper async/await patterns matching A2A server implementation
"""

import asyncio
import httpx
from typing import Dict, Any, Optional
from pathlib import Path


def _default_timeout_seconds() -> float:
    """
    Derive a default timeout from loaded configuration.

    RULES.md: avoid hardcoded timeouts; use config loaded via --env.
    """
    try:
        from src.config import get_config

        cfg = get_config()
        timeout = cfg.get("llm.query_timeout")
        if timeout is None:
            timeout = cfg.get("context.enhancement.llm_timeout")
        if timeout is None:
            raise ValueError("llm.query_timeout is not configured")
        return float(timeout)
    except Exception as e:
        raise ValueError(f"Unable to determine default timeout from config: {e}")


def _default_ready_timeout_seconds() -> float:
    """
    Derive a readiness wait timeout from configuration.

    Prefers test.timeout; falls back to API/LLM timeouts.
    """
    try:
        from src.config import get_config

        cfg = get_config()
        timeout = cfg.get("test.timeout")
        if timeout is None:
            timeout = cfg.get("api_server.request_timeout")
        if timeout is None:
            timeout = cfg.get("llm.query_timeout")
        if timeout is None:
            timeout = cfg.get("context.enhancement.llm_timeout")
        if timeout is None:
            raise ValueError("test.timeout is not configured")
        return float(timeout)
    except Exception as e:
        raise ValueError(f"Unable to determine readiness timeout from config: {e}")


async def wait_for_ready_async(
    api_base_url: str,
    api_key: str,
    *,
    timeout_seconds: Optional[float] = None,
    poll_interval: int = 2,
) -> None:
    """
    Wait for /health to report ready.

    Uses config-driven timeouts; no hardcoded defaults beyond polling interval.
    """
    max_wait = float(timeout_seconds) if timeout_seconds is not None else _default_ready_timeout_seconds()
    req_timeout = float(_default_timeout_seconds())
    start_time = asyncio.get_event_loop().time()

    while True:
        elapsed = asyncio.get_event_loop().time() - start_time
        if elapsed > max_wait:
            raise TimeoutError(f"API not ready within {max_wait} seconds")

        try:
            async with httpx.AsyncClient(timeout=req_timeout, verify=False) as client:
                resp = await client.get(f"{api_base_url}/health", headers={"X-API-Key": api_key})
                if resp.status_code == 200:
                    payload = resp.json() or {}
                    if payload.get("ready") is True:
                        return
        except Exception:
            pass

        await asyncio.sleep(poll_interval)


async def wait_for_job_completion(
    job_id: str,
    api_base_url: str,
    api_key: str,
    max_wait: Optional[int] = None,
    poll_interval: int = 2,
    request_timeout: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Wait for job completion using async patterns from src/servers/a2a/a2a_server.py
    
    This matches the exact pattern used in src/servers/a2a/a2a_server.py::_wait_for_job()
    
    Args:
        job_id: Job ID to wait for
        api_base_url: Base URL of API server
        api_key: API key for authentication
        max_wait: Maximum time to wait in seconds (default 600)
        poll_interval: Interval between polls in seconds (default 2)
    
    Returns:
        Job data dictionary when completed or failed
    
    Raises:
        TimeoutError: If job doesn't complete within max_wait
    """
    url = f"{api_base_url}/jobs/{job_id}"
    headers = {"X-API-Key": api_key}

    max_wait_seconds = int(max_wait) if max_wait is not None else int(_default_timeout_seconds())
    req_timeout = float(request_timeout) if request_timeout is not None else float(_default_timeout_seconds())

    start_time = asyncio.get_event_loop().time()
    
    while True:
        elapsed = asyncio.get_event_loop().time() - start_time
        if elapsed > max_wait_seconds:
            raise TimeoutError(f"Job {job_id} did not complete within {max_wait_seconds} seconds")
        
        try:
            async with httpx.AsyncClient(timeout=req_timeout, verify=False) as client:
                response = await client.get(url, headers=headers)
                
                if response.status_code == 200:
                    job_data = response.json()
                    status = job_data.get('status')
                    
                    if status == 'completed':
                        return job_data
                    elif status in ['failed', 'stopped']:
                        return job_data
                    # else: still running (pending, running, retry), continue polling
                
                # Wait before next poll
                await asyncio.sleep(poll_interval)
                    
        except httpx.TimeoutException:
            # Request timeout, wait and retry
            await asyncio.sleep(poll_interval)
            continue
        except Exception as e:
            # Other error, wait and retry
            await asyncio.sleep(poll_interval)
            continue


async def submit_query_async(
    question: str,
    api_base_url: str,
    api_key: str,
    use_history: bool = False,
    timeout: Optional[float] = None
) -> Dict[str, Any]:
    """
    Submit a query asynchronously using httpx.AsyncClient
    
    Args:
        question: Natural language question
        api_base_url: Base URL of API server
        api_key: API key for authentication
        use_history: Whether to use conversation history
        timeout: Request timeout in seconds
    
    Returns:
        Response dictionary with job_id or error
    """
    effective_timeout = float(timeout) if timeout is not None else float(_default_timeout_seconds())
    try:
        await wait_for_ready_async(api_base_url, api_key)
    except Exception as e:
        return {"error": f"API not ready: {e}"}
    async with httpx.AsyncClient(timeout=effective_timeout, verify=False) as client:
        try:
            response = await client.post(
                f"{api_base_url}/query",
                headers={"X-API-Key": api_key, "Content-Type": "application/json"},
                json={"question": question, "use_history": use_history}
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                return {
                    "error": f"API returned {response.status_code}: {response.text}",
                    "status_code": response.status_code
                }
                
        except httpx.TimeoutException:
            return {"error": "API request timed out"}
        except Exception as e:
            return {"error": str(e)}


async def get_job_status_async(
    job_id: str,
    api_base_url: str,
    api_key: str,
    timeout: Optional[float] = None
) -> Optional[Dict[str, Any]]:
    """
    Get job status asynchronously
    
    Args:
        job_id: Job ID to check
        api_base_url: Base URL of API server
        api_key: API key for authentication
        timeout: Request timeout in seconds
    
    Returns:
        Job data dictionary or None if error
    """
    effective_timeout = float(timeout) if timeout is not None else float(_default_timeout_seconds())
    async with httpx.AsyncClient(timeout=effective_timeout, verify=False) as client:
        try:
            response = await client.get(
                f"{api_base_url}/jobs/{job_id}",
                headers={"X-API-Key": api_key}
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                return None
                
        except Exception:
            return None
