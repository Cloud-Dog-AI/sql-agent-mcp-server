#!/bin/sh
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

# Docker health check script for the SQL Agent service stack
#
# This script checks whether each enabled service exposes a working /health
# endpoint. Container health should represent route availability, not API
# readiness, because API background enrichment can legitimately continue for a
# long time after the service is already serving health and proxy traffic.

set -e

is_os_env_key() {
    eval "test \"\${$1+set}\" = set"
}

load_env_file() {
    file_path="$1"
    [ -f "$file_path" ] || return 0

    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
            ''|\#*) continue ;;
        esac

        key=${line%%=*}
        value=${line#*=}

        case "$key" in
            ''|*[!A-Z0-9_]*)
                continue
                ;;
        esac

        if ! is_os_env_key "$key"; then
            export "$key=$value"
        fi
    done < "$file_path"
}

if ! command -v curl >/dev/null 2>&1; then
    echo "ERROR: curl not found"
    exit 1
fi

load_env_file "/app/env-docker-defaults"
load_env_file "/app/env"

API_ENABLED="${CLOUD_DOG__API_SERVER__ENABLED:-true}"
WEB_ENABLED="${CLOUD_DOG__WEB_SERVER__ENABLED:-false}"
MCP_ENABLED="${CLOUD_DOG__MCP_SERVER__ENABLED:-false}"
A2A_ENABLED="${CLOUD_DOG__A2A_SERVER__ENABLED:-false}"

API_PORT="${CLOUD_DOG__API_SERVER__PORT:-8083}"
WEB_PORT="${CLOUD_DOG__WEB_SERVER__PORT:-8080}"
MCP_PORT="${CLOUD_DOG__MCP_SERVER__PORT:-8081}"
A2A_PORT="${CLOUD_DOG__A2A_SERVER__PORT:-8082}"

check_endpoint() {
    service_name="$1"
    port="$2"
    endpoint="http://localhost:${port}/health"
    status_code=$(curl -sS --max-time 25 -o /dev/null -w "%{http_code}" "$endpoint" 2>/dev/null || true)

    case "$status_code" in
        2??)
            echo "OK: ${service_name} ${endpoint} -> ${status_code}"
            return 0
            ;;
        *)
            echo "ERROR: ${service_name} ${endpoint} -> ${status_code:-000}"
            return 1
            ;;
    esac
}

failures=0
checked=0

if [ "$API_ENABLED" = "true" ]; then
    checked=$((checked + 1))
    check_endpoint "api" "$API_PORT" || failures=$((failures + 1))
fi

if [ "$WEB_ENABLED" = "true" ]; then
    checked=$((checked + 1))
    check_endpoint "web" "$WEB_PORT" || failures=$((failures + 1))
fi

if [ "$MCP_ENABLED" = "true" ]; then
    checked=$((checked + 1))
    check_endpoint "mcp" "$MCP_PORT" || failures=$((failures + 1))
fi

if [ "$A2A_ENABLED" = "true" ]; then
    checked=$((checked + 1))
    check_endpoint "a2a" "$A2A_PORT" || failures=$((failures + 1))
fi

if [ "$checked" -eq 0 ]; then
    echo "ERROR: no services enabled for health check"
    exit 1
fi

if [ "$failures" -ne 0 ]; then
    exit 1
fi

exit 0
