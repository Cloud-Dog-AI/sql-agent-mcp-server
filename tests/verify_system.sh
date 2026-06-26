#!/bin/bash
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

# Quick System Verification Script
# Tests basic functionality to confirm local system is running

API_URL="${CLOUD_DOG__API_SERVER__URL:-http://localhost:${CLOUD_DOG__API_SERVER__PORT:-8040}}"
API_KEY="${CLOUD_DOG__API_SERVER__API_KEY:-12345678}"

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
