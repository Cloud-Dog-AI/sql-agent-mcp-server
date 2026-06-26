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

# Wrapper script to run enhanced LLM tests with visible output

# Ensure unbuffered output
export PYTHONUNBUFFERED=1

# Get the test category from command line
CATEGORY=${1:-schema_scaling}

# Get environment file (default: env-test-granite4)
ENV_FILE=${2:-env-test-granite4}

echo "=========================================="
echo "Running Enhanced Test: $CATEGORY"
echo "Environment: $ENV_FILE"
echo "=========================================="
echo ""

# Run the test with unbuffered Python
python3 -u tests/test_llm_capabilities.py \
    --env "$ENV_FILE" \
    --enhanced-only "$CATEGORY" \
    --verbose

exit_code=$?

echo ""
echo "=========================================="
echo "Test completed with exit code: $exit_code"
echo "=========================================="

exit $exit_code
