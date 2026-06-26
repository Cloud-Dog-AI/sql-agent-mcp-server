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
Quick System Verification Script
Tests basic functionality to confirm local system is running
"""

import os
import requests
import time
import sys

API_URL = os.getenv("CLOUD_DOG__API_SERVER__URL") or "http://localhost:" + os.getenv("CLOUD_DOG__API_SERVER__PORT", "8040")
API_KEY = os.getenv("CLOUD_DOG__API_SERVER__API_KEY", "12345678")


def test_health():
    """Test 1: Health Check"""
    print("1. Health Check...")
    try:
        response = requests.get(f"{API_URL}/health", timeout=5)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        assert data.get("ready") == True, "Server not ready"
        print("   ✅ Health check passed")
        return True
    except Exception as e:
        print(f"   ❌ Health check failed: {e}")
        return False


def test_status():
    """Test 2: Status Check"""
    print("2. Status Check...")
    try:
        response = requests.get(
            f"{API_URL}/status",
            headers={"X-API-Key": API_KEY},
            timeout=5
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        assert data.get("status") == "ready", f"Status not ready: {data.get('status')}"
        print("   ✅ Status check passed")
        return True
    except Exception as e:
        print(f"   ❌ Status check failed: {e}")
        return False


def test_simple_query():
    """Test 3: Simple Query"""
    print("3. Simple Query Test...")
    try:
        # Submit query
        response = requests.post(
            f"{API_URL}/query_json_structured",
            headers={
                "X-API-Key": API_KEY,
                "Content-Type": "application/json"
            },
            json={
                "question": "Which countries have the highest corruption perception index?",
                "use_history": False
            },
            timeout=10
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        job_id = data.get("job_id")
        assert job_id is not None, "No job_id returned"
        print(f"   ✅ Query submitted: {job_id}")
        
        # Poll for completion
        print("4. Waiting for job completion...")
        max_attempts = 60
        for attempt in range(max_attempts):
            time.sleep(2)
            job_response = requests.get(
                f"{API_URL}/jobs/{job_id}",
                headers={"X-API-Key": API_KEY},
                timeout=5
            )
            job_data = job_response.json()
            status = job_data.get("status")
            
            if status == "completed":
                print("   ✅ Job completed successfully")
                return True
            elif status == "failed":
                error = job_data.get("error", "Unknown error")
                print(f"   ❌ Job failed: {error}")
                return False
        
        print("   ❌ Job timeout")
        return False
        
    except Exception as e:
        print(f"   ❌ Query test failed: {e}")
        return False


def main():
    """Run all verification tests"""
    print("=== Quick System Verification ===\n")
    
    results = []
    results.append(test_health())
    results.append(test_status())
    results.append(test_simple_query())
    
    print("\n=== Verification Complete ===")
    
    if all(results):
        print("✅ All tests passed")
        sys.exit(0)
    else:
        print("❌ Some tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
