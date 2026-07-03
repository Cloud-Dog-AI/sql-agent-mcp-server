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

set -e

# ============================================================================
# SQL Agent MCP Server - Docker Entrypoint
# ============================================================================
# Handles different service modes: api, web, mcp, a2a, all
# Uses the server_control.sh script for consistent startup behavior
# ============================================================================

echo "============================================================================"
echo "SQL Agent MCP Server - Docker Container"
echo "============================================================================"
echo "Mode: ${1:-api}"
echo "Working Directory: $(pwd)"
echo "Python: $(python3 --version)"
echo "============================================================================"

# ============================================================================
# Environment Setup
# ============================================================================

# Ensure required directories exist
mkdir -p cache database logs certificates query_responses

is_os_env_key() {
    # Check whether a variable name is already present in the process environment.
    # This preserves docker -e / OS-provided values over file defaults.
    [[ -v "$1" ]]
}


# Load docker defaults if present (non-secret base defaults)
if [ -f "env-docker-defaults" ]; then
    echo "✓ Loading configuration from env-docker-defaults"
    set -a
    while IFS='=' read -r key value; do
        [[ "$key" =~ ^#.*$ ]] || [[ -z "$key" ]] && continue
        if ! is_os_env_key "$key"; then
            export "$key=$value"
        fi
    done < <(grep -E '^[A-Z0-9_]+=' env-docker-defaults)
    set +a
fi

# Source env file if it exists to load configuration into shell environment
# Note: OS environment variables passed by the container runtime take precedence
# This loads env file variables only if not already set by OS
if [ -f "env" ]; then
    echo "✓ Loading configuration from env file"
    # Source the file, but don't overwrite existing OS environment variables
    set -a  # Export all variables
    while IFS='=' read -r key value; do
        # Skip comments and empty lines
        [[ "$key" =~ ^#.*$ ]] || [[ -z "$key" ]] && continue
        # Only set if not already in OS environment (preserves OS env vars)
        if ! is_os_env_key "$key"; then
            export "$key=$value"
        fi
    done < <(grep -E '^[A-Z0-9_]+=' env)
    set +a
elif [ -f "env-example" ]; then
    # Check if key environment variables are set via OS
    if [ -z "$CLOUD_DOG__DB__URI" ] && [ -z "$CLOUD_DOG__LLM__BASE_URL" ]; then
        echo "============================================================================"
        echo "No env file found and no environment variables detected"
        echo "Copying env-example to env for configuration"
        echo "============================================================================"
        cp env-example env
        echo "⚠️  WARNING: Using default configuration!"
        echo "⚠️  Please configure env file with your settings."
        echo "============================================================================"
        # Now source the newly created env file
        set -a
        while IFS='=' read -r key value; do
            [[ "$key" =~ ^#.*$ ]] || [[ -z "$key" ]] && continue
            if [ -z "${!key}" ]; then
                export "$key=$value"
            fi
        done < <(grep -E '^[A-Z0-9_]+=' env)
        set +a
    else
        echo "✓ Configuration loaded from environment variables"
    fi
else
    echo "✓ Configuration loaded from environment variables"
fi

apply_docker_runtime_fallbacks() {
    if [ "${CLOUD_DOG__API_SERVER__ENABLED:-true}" = "true" ] && [ -z "$CLOUD_DOG__API_SERVER__API_KEY" ]; then
        export CLOUD_DOG__API_SERVER__API_KEY="12345678"
        echo "✓ Applied runtime API key fallback for container startup"
    fi

    if [ "${CLOUD_DOG__WEB_SERVER__ENABLED:-false}" = "true" ]; then
        if [ -z "$CLOUD_DOG__WEB_SERVER__USERNAME" ]; then
            export CLOUD_DOG__WEB_SERVER__USERNAME="admin"
            echo "✓ Applied runtime web username fallback for container startup"
        fi
        if [ -z "$CLOUD_DOG__WEB_SERVER__PASSWORD" ]; then
            export CLOUD_DOG__WEB_SERVER__PASSWORD="OrangeRiverTable"
            echo "✓ Applied runtime web password fallback for container startup"
        fi
    fi

    if [ "${CLOUD_DOG__MCP_SERVER__ENABLED:-false}" = "true" ] && [ -z "$CLOUD_DOG__MCP_SERVER__API_KEY" ] && [ -n "$CLOUD_DOG__API_SERVER__API_KEY" ]; then
        export CLOUD_DOG__MCP_SERVER__API_KEY="$CLOUD_DOG__API_SERVER__API_KEY"
        echo "✓ Applied runtime MCP proxy API key fallback for container startup"
    fi
}

apply_docker_runtime_fallbacks

# ============================================================================
# TLS / CA Bundle Support (runtime)
# ============================================================================
# If a CA bundle is provided by the caller,
# install it into the system trust store so outbound HTTPS works.
#
# Supported envs:
# - CLOUD_DOG__TLS__CA_BUNDLE: preferred explicit path
# - REQUESTS_CA_BUNDLE / SSL_CERT_FILE: standard Python/OpenSSL hints
# - CURL_CA_BUNDLE: curl hint

CA_BUNDLE_PATH="${CLOUD_DOG__TLS__CA_BUNDLE:-${REQUESTS_CA_BUNDLE:-}}"
if [ -n "$CA_BUNDLE_PATH" ]; then
    if [ -f "$CA_BUNDLE_PATH" ]; then
        echo "Installing CA bundle from: $CA_BUNDLE_PATH"
        cp "$CA_BUNDLE_PATH" /usr/local/share/ca-certificates/custom-ca.crt
        update-ca-certificates
        echo "✓ CA bundle installed into system trust store"
    else
        echo "⚠️  Warning: CA bundle not found at $CA_BUNDLE_PATH"
    fi
fi

# Ensure standard TLS env vars are set (if not already)
if [ -z "$REQUESTS_CA_BUNDLE" ]; then
    export REQUESTS_CA_BUNDLE="/etc/ssl/certs/ca-certificates.crt"
fi
if [ -z "$SSL_CERT_FILE" ]; then
    export SSL_CERT_FILE="/etc/ssl/certs/ca-certificates.crt"
fi
if [ -z "$CURL_CA_BUNDLE" ]; then
    export CURL_CA_BUNDLE="/etc/ssl/certs/ca-certificates.crt"
fi

# ============================================================================
# Health Check Functions
# ============================================================================

# Function to wait for database
wait_for_db() {
    if [ -n "$CLOUD_DOG__DB__URI" ]; then
        echo "Checking database connectivity..."
        case "$CLOUD_DOG__DB__URI" in
            sqlite:*|sqlite3:*)
                echo "Using SQLite or local database"
                return 0
                ;;
        esac
        # Extract host and port from URI
        # Format: mysql://<user>:<redacted>@host:port/db or postgresql://...
        DB_HOST=$(echo "$CLOUD_DOG__DB__URI" | sed -E 's|.*@([^:/]+).*|\1|')
        DB_PORT=$(echo "$CLOUD_DOG__DB__URI" | sed -E 's|.*:([0-9]+)/.*|\1|')
        
        if [ -n "$DB_HOST" ] && [ -n "$DB_PORT" ] && [ "$DB_HOST" != "sqlite" ]; then
            echo "Waiting for database at $DB_HOST:$DB_PORT..."
            timeout 60 bash -c "until nc -z $DB_HOST $DB_PORT; do echo 'Waiting...'; sleep 2; done" || {
                echo "⚠️  Warning: Database not reachable at $DB_HOST:$DB_PORT"
                echo "Continuing anyway - startup may fail if DB is required"
            }
            echo "✓ Database is reachable!"
        else
            echo "Using SQLite or local database"
        fi
    else
        echo "No database URI configured"
    fi
}

# Function to check LLM connectivity
check_llm() {
    if [ -n "$CLOUD_DOG__LLM__BASE_URL" ]; then
        echo "Checking LLM connectivity at $CLOUD_DOG__LLM__BASE_URL..."
        # Give it some time but don't block startup
        timeout 10 bash -c "curl -f -s $CLOUD_DOG__LLM__BASE_URL/api/tags > /dev/null 2>&1" && {
            echo "✓ LLM is reachable!"
        } || {
            echo "⚠️  Warning: LLM not reachable yet at $CLOUD_DOG__LLM__BASE_URL"
            echo "Continuing anyway - queries will fail until LLM is available"
        }
    else
        echo "No LLM URL configured"
    fi
}

# ============================================================================
# Startup Mode Selection
# ============================================================================
# 
# Modes:
#   api, web, mcp, a2a - Start single service (explicit)
#   all - Start all enabled services via server_control.sh
#   auto (default) - Start services based on *_ENABLED environment variables
# ============================================================================

case "${1:-auto}" in
    auto)
        echo "============================================================================"
        echo "Auto Mode - Starting Services Based on Environment Variables"
        echo "============================================================================"
        
        # Check which services are enabled
        API_ENABLED="${CLOUD_DOG__API_SERVER__ENABLED:-true}"
        WEB_ENABLED="${CLOUD_DOG__WEB_SERVER__ENABLED:-false}"
        MCP_ENABLED="${CLOUD_DOG__MCP_SERVER__ENABLED:-false}"
        A2A_ENABLED="${CLOUD_DOG__A2A_SERVER__ENABLED:-false}"
        
        echo "Service Configuration:"
        echo "  API Server: $API_ENABLED"
        echo "  Web Server: $WEB_ENABLED"
        echo "  MCP Server: $MCP_ENABLED"
        echo "  A2A Server: $A2A_ENABLED"
        echo "============================================================================"
        
        # Count enabled services
        ENABLED_COUNT=0
        [ "$API_ENABLED" = "true" ] && ENABLED_COUNT=$((ENABLED_COUNT + 1))
        [ "$WEB_ENABLED" = "true" ] && ENABLED_COUNT=$((ENABLED_COUNT + 1))
        [ "$MCP_ENABLED" = "true" ] && ENABLED_COUNT=$((ENABLED_COUNT + 1))
        [ "$A2A_ENABLED" = "true" ] && ENABLED_COUNT=$((ENABLED_COUNT + 1))
        
        if [ $ENABLED_COUNT -eq 0 ]; then
            echo "ERROR: No services enabled!"
            echo "Set at least one *_ENABLED environment variable to true"
            exit 1
        elif [ $ENABLED_COUNT -eq 1 ]; then
            # Only one service enabled - start it directly (foreground)
            if [ "$API_ENABLED" = "true" ]; then
                echo "Only API Server enabled - starting in foreground mode"
                wait_for_db
                check_llm
                exec python3 start_api_server.py
            elif [ "$WEB_ENABLED" = "true" ]; then
                echo "Only Web Server enabled - starting in foreground mode"
                exec python3 start_web_server.py
            elif [ "$MCP_ENABLED" = "true" ]; then
                echo "Only MCP Server enabled - starting in foreground mode"
                exec python3 start_mcp_server.py
            elif [ "$A2A_ENABLED" = "true" ]; then
                echo "Only A2A Server enabled - starting in foreground mode"
                exec python3 start_a2a_server.py
            fi
        else
            # Multiple services enabled - use server_control.sh
            echo "Multiple services enabled - using server_control.sh"
            wait_for_db
            check_llm
            chmod +x server_control.sh
            echo "Executing: ./server_control.sh start-all"
            ./server_control.sh start-all
            
            # Keep container running and tail logs
            echo "============================================================================"
            echo "Services started. Tailing logs..."
            echo "============================================================================"
            tail -f logs/*.log 2>/dev/null || sleep infinity
        fi
        ;;
    
    api)
        echo "============================================================================"
        echo "Starting API Server"
        echo "============================================================================"
        wait_for_db
        check_llm
        echo "Executing: python3 start_api_server.py"
        echo "Logs will appear below..."
        echo "============================================================================"
        # Run in foreground so logs print to docker logs
        exec python3 start_api_server.py
        ;;
    
    web)
        echo "============================================================================"
        echo "Starting Web Server"
        echo "============================================================================"
        echo "Note: Requires API server at CLOUD_DOG__API_SERVER__HOST"
        echo "Executing: python3 start_web_server.py"
        echo "Logs will appear below..."
        echo "============================================================================"
        # Run in foreground so logs print to docker logs
        exec python3 start_web_server.py
        ;;
    
    mcp)
        echo "============================================================================"
        echo "Starting MCP Server"
        echo "============================================================================"
        echo "Transport: ${CLOUD_DOG__MCP_SERVER__TRANSPORT:-sse}"
        echo "Executing: python3 start_mcp_server.py"
        echo "Logs will appear below..."
        echo "============================================================================"
        # Run in foreground so logs print to docker logs
        exec python3 start_mcp_server.py
        ;;
    
    a2a)
        echo "============================================================================"
        echo "Starting A2A Server"
        echo "============================================================================"
        echo "Executing: python3 start_a2a_server.py"
        echo "Logs will appear below..."
        echo "============================================================================"
        # Run in foreground so logs print to docker logs
        exec python3 start_a2a_server.py
        ;;
    
    all)
        echo "============================================================================"
        echo "Starting ALL Servers (API, Web, MCP, A2A)"
        echo "============================================================================"
        echo "⚠️  Note: This mode runs all servers in one container"
        echo "⚠️  For production, use separate containers via docker-compose"
        echo "============================================================================"
        wait_for_db
        check_llm
        
        # Make script executable
        chmod +x server_control.sh
        
        # Start all servers using control script
        echo "Executing: ./server_control.sh start-all"
        ./server_control.sh start-all
        
        # Keep container running and tail logs
        echo "============================================================================"
        echo "All servers started. Tailing logs..."
        echo "============================================================================"
        tail -f logs/*.log
        ;;
    
    status)
        echo "============================================================================"
        echo "Server Status Check"
        echo "============================================================================"
        chmod +x server_control.sh
        ./server_control.sh status-all
        ;;
    
    test)
        echo "============================================================================"
        echo "Running Health Checks"
        echo "============================================================================"
        wait_for_db
        check_llm
        
        # Start API server
        echo "Starting API server for testing..."
        python3 start_api_server.py &
        API_PID=$!
        
        # Wait for startup (with background initialization, port opens quickly)
        echo "Waiting for API server startup..."
        sleep 10
        
        # Run the same container health contract used by Docker HEALTHCHECK.
        echo "Waiting for service health..."
        timeout 120 bash -c 'until sh /app/healthcheck.sh; do echo "Waiting for /health endpoints..."; sleep 5; done' || {
            echo "❌ Health check timeout - services did not expose healthy routes in time"
            echo "Checking logs..."
            tail -50 logs/api_server.log || echo "No API logs available"
            kill $API_PID 2>/dev/null || true
            exit 1
        }

        echo ""
        echo "✅ Health check PASSED!"
        kill $API_PID 2>/dev/null || true
        exit 0
        ;;
    
    bash|shell|sh)
        echo "============================================================================"
        echo "Starting Interactive Shell"
        echo "============================================================================"
        exec /bin/bash
        ;;
    
    help|--help|-h)
        echo "============================================================================"
        echo "SQL Agent MCP Server - Docker Entrypoint Help"
        echo "============================================================================"
        echo ""
        echo "Usage: docker run [options] sql-agent-mcp-server [MODE]"
        echo ""
        echo "Available Modes:"
        echo "  api     - Start API server only (default)"
        echo "  web     - Start Web UI only (requires separate API server)"
        echo "  mcp     - Start MCP server only (requires API server)"
        echo "  a2a     - Start A2A server only"
        echo "  all     - Start all servers in one container (not recommended for production)"
        echo "  status  - Check server status"
        echo "  test    - Run health checks and exit"
        echo "  bash    - Start interactive bash shell"
        echo "  help    - Show this help message"
        echo ""
        echo "Examples:"
        echo "  docker run -d sql-agent-mcp-server api"
        echo "  docker run -it sql-agent-mcp-server bash"
        echo "  docker run sql-agent-mcp-server test"
        echo ""
        echo "See docker-compose.yml for full multi-container setup"
        echo "============================================================================"
        exit 0
        ;;
    
    *)
        echo "============================================================================"
        echo "ERROR: Unknown mode: $1"
        echo "============================================================================"
        echo ""
        echo "Available modes: api, web, mcp, a2a, all, status, test, bash, help"
        echo "Run with 'help' for more information"
        echo ""
        exit 1
        ;;
esac
