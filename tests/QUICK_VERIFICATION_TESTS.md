# Quick Verification Tests - Local System

**Purpose:** Short list of simple tests to confirm the local development system is running successfully.

**API Key:** `12345678`  
**Base URL:** `http://localhost:8083`

---

## Test 1: Health Check (No Auth Required)

**Endpoint:** `GET /health`

**Command:**
```bash
curl http://localhost:8083/health
```

**Expected Response:**
```json
{
  "ready": true,
  "skeleton_only": false,
  "database_connected": true,
  "llm_connected": true
}
```

**Verifies:**
- ✅ API server is running
- ✅ Database connection is active
- ✅ LLM connection is active
- ✅ Context is loaded (skeleton_only: false)

---

## Test 2: Simple Single-Table Query

**Query:** "Which countries have the highest corruption perception index?"

**Endpoint:** `POST /query_json_structured`  
**Headers:** `X-API-Key: 12345678`

**Command:**
```bash
curl -X POST http://localhost:8083/query_json_structured \
  -H "X-API-Key: 12345678" \
  -H "Content-Type: application/json" \
  -d '{"question": "Which countries have the highest corruption perception index?", "use_history": false}'
```

**Expected:**
- Returns `job_id` (e.g., `JOB-XXXXXX`)
- Job completes successfully
- Results show countries ranked by corruption perception index
- Single table: `corruption_perceptions_index`

**Verifies:**
- ✅ API authentication works
- ✅ Query submission works
- ✅ LLM can generate SQL
- ✅ Database query execution works
- ✅ Single-table queries work

---

## Test 3: Simple Multi-Table Query

**Query:** "Compare Germany and France for health, happiness and corruption"

**Endpoint:** `POST /query_json_structured`  
**Headers:** `X-API-Key: 12345678`

**Command:**
```bash
curl -X POST http://localhost:8083/query_json_structured \
  -H "X-API-Key: 12345678" \
  -H "Content-Type: application/json" \
  -d '{"question": "Compare Germany and France for health, happiness and corruption", "use_history": false}'
```

**Expected:**
- Returns `job_id`
- Job completes successfully
- Results show 2 rows (Germany, France) with 4 columns:
  - country
  - happiness_score
  - healthy_life_expectancy
  - corruption_perception_index
- Multiple tables joined: `gallup_world_happiness_index`, `corruption_perceptions_index`

**Verifies:**
- ✅ Multi-table JOINs work
- ✅ ISO code matching works
- ✅ Year alignment works
- ✅ Complex queries work

---

## Test 4: Status Check

**Endpoint:** `GET /status`  
**Headers:** `X-API-Key: 12345678`

**Command:**
```bash
curl -H "X-API-Key: 12345678" http://localhost:8083/status
```

**Expected Response:**
```json
{
  "status": "ready",
  "context_build_status": {
    "phase": "complete",
    "tables_processed": 15,
    "total_tables": 15
  },
  "job_queue": {
    "pending": 0,
    "running": 0,
    "completed": <number>
  }
}
```

**Verifies:**
- ✅ Context is built
- ✅ System is ready
- ✅ Job queue is operational

---

## Test 5: Simple Ranking Query

**Query:** "What are the top 10 happiest countries?"

**Endpoint:** `POST /query_json_structured`  
**Headers:** `X-API-Key: 12345678`

**Command:**
```bash
curl -X POST http://localhost:8083/query_json_structured \
  -H "X-API-Key: 12345678" \
  -H "Content-Type: application/json" \
  -d '{"question": "What are the top 10 happiest countries?", "use_history": false}'
```

**Expected:**
- Returns `job_id`
- Job completes successfully
- Results show 10 countries ranked by happiness score (DESC)
- Single table: `gallup_world_happiness_index`

**Verifies:**
- ✅ Ranking/sorting works
- ✅ LIMIT clauses work
- ✅ Latest year filtering works

---

## Quick Verification Script

Save as `verify_system.sh`:

```bash
#!/bin/bash

API_URL="http://localhost:8083"
API_KEY="12345678"

echo "=== Quick System Verification ==="
echo ""

# Test 1: Health Check
echo "1. Health Check..."
HEALTH=$(curl -s "$API_URL/health")
if echo "$HEALTH" | grep -q '"ready":true'; then
    echo "   ✅ Health check passed"
else
    echo "   ❌ Health check failed"
    echo "   Response: $HEALTH"
    exit 1
fi

# Test 2: Status Check
echo "2. Status Check..."
STATUS=$(curl -s -H "X-API-Key: $API_KEY" "$API_URL/status")
if echo "$STATUS" | grep -q '"status":"ready"'; then
    echo "   ✅ Status check passed"
else
    echo "   ❌ Status check failed"
    echo "   Response: $STATUS"
    exit 1
fi

# Test 3: Simple Query
echo "3. Simple Query Test..."
JOB_RESPONSE=$(curl -s -X POST "$API_URL/query_json_structured" \
  -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"question": "Which countries have the highest corruption perception index?", "use_history": false}')

JOB_ID=$(echo "$JOB_RESPONSE" | grep -o '"job_id":"[^"]*"' | cut -d'"' -f4)

if [ -z "$JOB_ID" ]; then
    echo "   ❌ Query submission failed"
    echo "   Response: $JOB_RESPONSE"
    exit 1
fi

echo "   ✅ Query submitted: $JOB_ID"

# Poll for completion
echo "4. Waiting for job completion..."
MAX_ATTEMPTS=60
ATTEMPT=0
while [ $ATTEMPT -lt $MAX_ATTEMPTS ]; do
    JOB_STATUS=$(curl -s -H "X-API-Key: $API_KEY" "$API_URL/jobs/$JOB_ID")
    
    if echo "$JOB_STATUS" | grep -q '"status":"completed"'; then
        echo "   ✅ Job completed successfully"
        break
    elif echo "$JOB_STATUS" | grep -q '"status":"failed"'; then
        echo "   ❌ Job failed"
        echo "   Response: $JOB_STATUS"
        exit 1
    fi
    
    ATTEMPT=$((ATTEMPT + 1))
    sleep 2
done

if [ $ATTEMPT -eq $MAX_ATTEMPTS ]; then
    echo "   ❌ Job timeout"
    exit 1
fi

echo ""
echo "=== All Verification Tests Passed ==="
```

**Usage:**
```bash
chmod +x verify_system.sh
./verify_system.sh
```

---

## Recommended Test Sequence

For quick verification, run tests in this order:

1. **Health Check** (5 seconds) - Confirms server is running
2. **Status Check** (5 seconds) - Confirms context is loaded
3. **Simple Query** (30-60 seconds) - Confirms end-to-end query works

**Total Time:** ~1-2 minutes

---

## Application Test Queries (From AT1.1)

The following queries are available in `tests/application/AT1.1_MostCorruptCountries/test_queries.py`:

### Simple Queries (Recommended for Quick Tests)

1. **Query ID 2:** "Which countries have the highest corruption perception index?"
   - Complexity: SIMPLE
   - Table: `corruption_perceptions_index`
   - Expected: Countries ranked by CPI

2. **Query ID 1:** "What are the top 10 happiest countries to live in Europe in 2024?"
   - Complexity: SIMPLE
   - Table: `gallup_world_happiness_index`
   - Expected: 10 European countries ranked by happiness

### Intermediate Queries (For Full Verification)

3. **Query ID 3:** "Show me countries where happiness score is above 7.0 and corruption index is above 50"
   - Complexity: INTERMEDIATE
   - Tables: `gallup_world_happiness_index`, `corruption_perceptions_index`
   - Expected: Multi-table JOIN with multiple conditions

---

## Python Test Script

For programmatic testing, use this Python script:

```python
#!/usr/bin/env python3
import requests
import time

API_URL = "http://localhost:8083"
API_KEY = "12345678"

def test_health():
    """Test 1: Health Check"""
    response = requests.get(f"{API_URL}/health")
    assert response.status_code == 200
    data = response.json()
    assert data.get("ready") == True
    print("✅ Health check passed")

def test_status():
    """Test 2: Status Check"""
    response = requests.get(
        f"{API_URL}/status",
        headers={"X-API-Key": API_KEY}
    )
    assert response.status_code == 200
    data = response.json()
    assert data.get("status") == "ready"
    print("✅ Status check passed")

def test_simple_query():
    """Test 3: Simple Query"""
    response = requests.post(
        f"{API_URL}/query_json_structured",
        headers={
            "X-API-Key": API_KEY,
            "Content-Type": "application/json"
        },
        json={
            "question": "Which countries have the highest corruption perception index?",
            "use_history": False
        }
    )
    assert response.status_code == 200
    data = response.json()
    job_id = data.get("job_id")
    assert job_id is not None
    print(f"✅ Query submitted: {job_id}")
    
    # Poll for completion
    max_attempts = 60
    for attempt in range(max_attempts):
        time.sleep(2)
        job_response = requests.get(
            f"{API_URL}/jobs/{job_id}",
            headers={"X-API-Key": API_KEY}
        )
        job_data = job_response.json()
        status = job_data.get("status")
        
        if status == "completed":
            print("✅ Job completed successfully")
            return
        elif status == "failed":
            print(f"❌ Job failed: {job_data.get('error', 'Unknown error')}")
            return
    
    print("❌ Job timeout")

if __name__ == "__main__":
    print("=== Quick System Verification ===\n")
    test_health()
    test_status()
    test_simple_query()
    print("\n=== Verification Complete ===")
```

---

## Summary

**Minimum Tests for Verification:**
1. Health Check - Confirms server is running
2. Status Check - Confirms context is loaded
3. Simple Query - Confirms end-to-end functionality

**Recommended Test Query:**
- "Which countries have the highest corruption perception index?"
- Simple, single-table, fast execution

**Expected Duration:**
- Health + Status: ~10 seconds
- Simple Query: ~30-60 seconds
- **Total: ~1-2 minutes**

---

*Last Updated: 2 December 2025*


