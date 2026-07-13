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


# SQL Agent MCP Server Control Script
# Reads configuration from env/defaults.yaml

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
CURRENT_UID="$(id -u)"

# Prefer the repo virtualenv interpreter so managed services use the same
# package set as pytest and local development.
if [ -x "$SCRIPT_DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$SCRIPT_DIR/.venv/bin/python"
else
    PYTHON_BIN="${GUARD_PYTHON:-python3}"
fi

# Configuration
PID_DIR="${CLOUD_DOG_SERVER_PID_DIR:-.pids}"
mkdir -p "$PID_DIR" logs 2>/dev/null || true

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Timing parameters - can be overridden via env
INITIAL_WAIT=${INITIAL_WAIT:-3}          # Wait after starting (seconds)
RETRY_INTERVAL=${RETRY_INTERVAL:-1}      # Time between checks (seconds)
MAX_WAIT=${MAX_WAIT:-15}                 # Max wait for start/stop (seconds)
SHUTDOWN_WAIT=${SHUTDOWN_WAIT:-10}       # Max wait for graceful shutdown (seconds)
REAP_STRAY_SCRIPT_PROCESSES=${REAP_STRAY_SCRIPT_PROCESSES:-true}

# Server-specific timeouts (API and MCP need more time for LLM initialization)
API_MAX_WAIT=${API_MAX_WAIT:-1800}    # API server may need long context/LLM warm-up
MCP_MAX_WAIT=${MCP_MAX_WAIT:-600}    # MCP server can depend on API readiness
WEB_MAX_WAIT=${WEB_MAX_WAIT:-300}    # Web server can wait for upstream readiness
A2A_MAX_WAIT=${A2A_MAX_WAIT:-300}    # A2A server can wait for upstream readiness
START_ALL_MAX_WAIT=${START_ALL_MAX_WAIT:-15}  # Combined wait budget when starting all services together
SQLITE_CLEANUP_DONE=false

# Logging
log_info() { echo -e "${GREEN}[INFO]${NC} $*"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $*"; }

# Read configuration from env and defaults.yaml
read_config() {
    local key=$1
    local default=$2
    local dotted_key
    local env_files_csv
    dotted_key=$(printf '%s' "$key" | tr '[:upper:]' '[:lower:]' | sed 's/__/./g')
    env_files_csv="${CLOUD_DOG_ENV_FILES:-}"
    "$PYTHON_BIN" - "$dotted_key" "$default" "$env_files_csv" <<'PY'
import sys
sys.path.insert(0, ".")
from src.config import get_config

dotted_key = sys.argv[1]
default = sys.argv[2]
env_files_csv = sys.argv[3]
env_files = [item for item in env_files_csv.split(",") if item]
cfg = get_config(env_file=env_files or None, reload=True)
value = cfg.get(dotted_key)
if value is True:
    print("true")
elif value is False:
    print("false")
else:
    print(default if value is None or value == "" else value)
PY
}

# Get PID using port
get_port_pid() {
    local port=$1
    local raw=""

    # Try multiple tools in order of preference
    if command -v netstat > /dev/null 2>&1; then
        raw=$(netstat -tulpn 2>/dev/null | grep ":$port " | awk '{print $7}' | cut -d'/' -f1 | head -1)
    elif command -v ss > /dev/null 2>&1; then
        raw=$(ss -tulpn 2>/dev/null | grep ":$port " | awk '{print $7}' | sed 's/.*pid=\([0-9]*\).*/\1/' | head -1)
    elif command -v lsof > /dev/null 2>&1; then
        raw=$(lsof -ti :$port 2>/dev/null | head -1)
    else
        # Fallback: check /proc/net/tcp (works in most Linux containers)
        local hex_port=$(printf '%04X' $port)
        raw=$(awk -v port="$hex_port" '$2 ~ ":"port"$" {split($10,a,":"); print strtonum("0x"a[1])}' /proc/net/tcp 2>/dev/null | head -1)
    fi

    # Some tools return '-' when PID info is unavailable; only emit numeric PIDs.
    if echo "$raw" | grep -Eq '^[0-9]+$'; then
        echo "$raw"
    fi
}

get_script_pids() {
    local script_name=$1
    local candidate_pid=""
    while read -r candidate_pid; do
        [ -n "$candidate_pid" ] || continue
        if process_matches_script "$candidate_pid" "$script_name"; then
            echo "$candidate_pid"
        fi
    done < <(ps -eo uid=,pid=,args= 2>/dev/null | awk -v script="$script_name" -v uid="$CURRENT_UID" '
        ($1 == uid) && index($0, script) > 0 { print $2 }
    ')
}

process_matches_script() {
    local pid=$1
    local script_name=$2
    [ -n "$pid" ] || return 1
    local proc_cwd=""
    proc_cwd=$(readlink "/proc/$pid/cwd" 2>/dev/null || true)
    [ "$proc_cwd" = "$SCRIPT_DIR" ] || return 1
    ps -p "$pid" -o args= 2>/dev/null | grep -F -- "$script_name" > /dev/null 2>&1
}

reap_owned_script_processes() {
    local script_name=$1
    local label=$2
    local exclude_pid=${3:-}
    local timeout_seconds=${4:-10}
    local elapsed=0

    while [ $elapsed -lt $timeout_seconds ]; do
        local found=0
        local stray_pid=""
        while read -r stray_pid; do
            [ -n "$stray_pid" ] || continue
            [ -n "$exclude_pid" ] && [ "$stray_pid" = "$exclude_pid" ] && continue
            if is_running "$stray_pid"; then
                found=1
                log_info "Killing stray $label process (PID: $stray_pid, Script: $script_name)..."
                kill -9 "$stray_pid" 2>/dev/null || true
            fi
        done < <(get_script_pids "$script_name")

        [ $found -eq 0 ] && return 0
        sleep "$RETRY_INTERVAL"
        elapsed=$((elapsed + RETRY_INTERVAL))
    done

    return 1
}

# Check if process is running
is_running() {
    local pid=$1
    [ -n "$pid" ] && ps -p "$pid" > /dev/null 2>&1
}

# Initialize server configuration from config files
init_server_config() {
    # API Server
    API_PORT=$(read_config "API_SERVER__PORT" "8083")
    API_ENABLED=$(read_config "API_SERVER__ENABLED" "true")
    
    # Web Server
    WEB_PORT=$(read_config "WEB_SERVER__PORT" "8080")
    WEB_ENABLED=$(read_config "WEB_SERVER__ENABLED" "true")
    
    # MCP Server
    MCP_PORT=$(read_config "MCP_SERVER__PORT" "8081")
    MCP_ENABLED=$(read_config "MCP_SERVER__ENABLED" "true")
    
    # A2A Server
    A2A_PORT=$(read_config "A2A_SERVER__PORT" "8082")
    A2A_ENABLED=$(read_config "A2A_SERVER__ENABLED" "true")
    
    # Server definitions: name:pid_file:port:script:log:enabled
    declare -g -A SERVERS
    SERVERS[api]="API Server:$PID_DIR/api_server.pid:$API_PORT:start_api_server.py:logs/api_server.log:$API_ENABLED"
    SERVERS[web]="Web Server:$PID_DIR/web_server.pid:$WEB_PORT:start_web_server.py:logs/web_server.log:$WEB_ENABLED"
    SERVERS[mcp]="MCP Server:$PID_DIR/mcp_server.pid:$MCP_PORT:start_mcp_server.py:logs/mcp_server.log:$MCP_ENABLED"
    SERVERS[a2a]="A2A Server:$PID_DIR/a2a_server.pid:$A2A_PORT:start_a2a_server.py:logs/a2a_server.log:$A2A_ENABLED"
}

# Get server config
get_config() {
    local server=$1
    echo "${SERVERS[$server]}"
}

# Parse config
parse_config() {
    IFS=':' read -r name pid_file port script log enabled <<< "$1"
}

get_api_base_url() {
    local api_url
    api_url=$(read_config "API_SERVER__URL" "")
    if [ -n "$api_url" ]; then
        echo "${api_url%/}"
        return
    fi

    local api_host
    api_host=$(read_config "API_SERVER__HOST" "localhost")
    if [ -z "$api_host" ] || [ "$api_host" = "0.0.0.0" ]; then
        api_host="localhost"
    fi
    echo "http://${api_host}:${API_PORT}"
}

api_reports_ready() {
    local base_url="$1"
    local api_key="$2"

    "$PYTHON_BIN" - "$base_url" "$api_key" <<'PY'
import json
import sys
import urllib.error
import urllib.request

base_url = str(sys.argv[1]).rstrip("/")
api_key = str(sys.argv[2] or "")
request = urllib.request.Request(f"{base_url}/health")
if api_key:
    request.add_header("X-API-Key", api_key)

try:
    with urllib.request.urlopen(request, timeout=3) as response:
        body = response.read().decode("utf-8", errors="replace")
        payload = json.loads(body or "{}")
except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
    raise SystemExit(1)

ready = payload.get("ready")
status = str(payload.get("status") or "").strip().lower()
if ready is True or status == "ready":
    raise SystemExit(0)
raise SystemExit(1)
PY
}

api_reports_started() {
    local base_url="$1"
    local api_key="$2"

    "$PYTHON_BIN" - "$base_url" "$api_key" <<'PY'
import json
import sys
import urllib.error
import urllib.request

base_url = str(sys.argv[1]).rstrip("/")
api_key = str(sys.argv[2] or "")
request = urllib.request.Request(f"{base_url}/health")
if api_key:
    request.add_header("X-API-Key", api_key)

try:
    with urllib.request.urlopen(request, timeout=3) as response:
        body = response.read().decode("utf-8", errors="replace")
        json.loads(body or "{}")
except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
    raise SystemExit(1)

raise SystemExit(0)
PY
}

get_server_base_url() {
    local server="$1"
    local host="localhost"
    local port=""
    case "$server" in
        api)
            echo "$(get_api_base_url)"
            return
            ;;
        web)
            host=$(read_config "WEB_SERVER__HOST" "localhost")
            port="$WEB_PORT"
            ;;
        mcp)
            host=$(read_config "MCP_SERVER__HOST" "localhost")
            port="$MCP_PORT"
            ;;
        a2a)
            host=$(read_config "A2A_SERVER__HOST" "localhost")
            port="$A2A_PORT"
            ;;
        *)
            return 1
            ;;
    esac
    if [ -z "$host" ] || [ "$host" = "0.0.0.0" ]; then
        host="localhost"
    fi
    echo "http://${host}:${port}"
}

http_health_reports_started() {
    local base_url="$1"

    "$PYTHON_BIN" - "$base_url" <<'PY'
import sys
import urllib.error
import urllib.request

base_url = str(sys.argv[1]).rstrip("/")
request = urllib.request.Request(f"{base_url}/health")

try:
    with urllib.request.urlopen(request, timeout=3) as response:
        code = int(getattr(response, "status", 0) or 0)
except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError):
    raise SystemExit(1)

if 200 <= code < 300:
    raise SystemExit(0)
raise SystemExit(1)
PY
}

cleanup_sqlite_test_data_if_enabled() {
    [ "$SQLITE_CLEANUP_DONE" = "true" ] && return 0

    local cleanup_enabled
    cleanup_enabled=$(read_config "TESTING__SQLITE_CLEANUP_ON_START" "false")
    cleanup_enabled=$(printf '%s' "$cleanup_enabled" | tr '[:upper:]' '[:lower:]')
    if [ "$cleanup_enabled" != "true" ]; then
        SQLITE_CLEANUP_DONE=true
        return 0
    fi

    local db_uri
    db_uri=$(read_config "DB__SERVER_DB_URI" "")
    if [ -z "$db_uri" ]; then
        log_warn "SQLite test cleanup requested but db.server_db_uri is not configured"
        SQLITE_CLEANUP_DONE=true
        return 0
    fi

    log_info "Resetting local SQLite test database before server startup..."
    "$PYTHON_BIN" - "$db_uri" <<'PY'
import os
import sys
from pathlib import Path
from urllib.parse import urlparse, unquote

raw_uri = str(sys.argv[1] or "").strip()

def _sqlite_path(uri: str) -> Path | None:
    if uri.startswith("sqlite:///"):
        return Path(unquote(uri[len("sqlite:///"):]))
    if uri.startswith("sqlite3://"):
        parsed = urlparse(uri)
        if parsed.netloc and parsed.path:
            return Path(unquote(f"/{parsed.netloc}{parsed.path}"))
        return Path(unquote(parsed.path or uri[len("sqlite3://"):]))
    if uri.endswith(".db"):
        return Path(uri)
    return None

db_path = _sqlite_path(raw_uri)
if db_path is None:
    print(f"SQLite cleanup only supports local SQLite DB URIs, got: {raw_uri}", file=sys.stderr)
    raise SystemExit(1)

db_path = db_path.expanduser()
if not db_path.is_absolute():
    db_path = Path.cwd() / db_path

repo_root = Path.cwd().resolve()
try:
    resolved = db_path.resolve()
except FileNotFoundError:
    resolved = db_path.absolute()

if repo_root not in resolved.parents and resolved != repo_root:
    print(f"Refusing to clean SQLite DB outside repo: {resolved}", file=sys.stderr)
    raise SystemExit(1)

removed = []
for candidate in (
    resolved,
    Path(f"{resolved}-wal"),
    Path(f"{resolved}-shm"),
    Path(f"{resolved}-journal"),
):
    if candidate.exists():
        candidate.unlink()
        removed.append(str(candidate))

if removed:
    print(f"SQLite test database reset: {resolved} (removed {len(removed)} file(s))")
else:
    print(f"SQLite test database reset: {resolved} (no existing files)")
PY
    local cleanup_rc=$?
    if [ "$cleanup_rc" -ne 0 ]; then
        log_error "SQLite test cleanup failed"
        return "$cleanup_rc"
    fi

    SQLITE_CLEANUP_DONE=true
    return 0
}

server_started_for_all() {
    local server="$1"
    local config
    config=$(get_config "$server")
    [ -z "$config" ] && return 1

    parse_config "$config"
    if [ "$enabled" != "true" ]; then
        return 0
    fi

    local pid=""
    [ -f "$pid_file" ] && pid=$(cat "$pid_file")
    if ! is_running "$pid"; then
        return 1
    fi

    if [ "$server" = "mcp" ]; then
        local actual_port_pid
        actual_port_pid=$(get_port_pid "$port")
        if [ "$actual_port_pid" = "$pid" ]; then
            http_health_reports_started "$(get_server_base_url "$server")"
            return $?
        fi
        return 0
    fi

    local actual_port_pid
    actual_port_pid=$(get_port_pid "$port")
    if [ "$actual_port_pid" != "$pid" ]; then
        return 1
    fi
    http_health_reports_started "$(get_server_base_url "$server")"
}

# Status check for single server
status_server() {
    local server=$1
    local config=$(get_config "$server")
    [ -z "$config" ] && { log_error "Unknown server: $server"; return 1; }
    
    parse_config "$config"
    
    # Check if server is enabled in config
    if [ "$enabled" != "true" ]; then
        echo -e "  ${YELLOW}○${NC} $name: ${YELLOW}Disabled in config${NC}"
        return 0
    fi
    
    local pid=""
    local pid_valid=false
    local port_pid=""
    local port_listening=false
    
    [ -f "$pid_file" ] && pid=$(cat "$pid_file")
    is_running "$pid" && pid_valid=true
    port_pid=$(get_port_pid "$port")
    [ -n "$port_pid" ] && port_listening=true
    
    # MCP server can use either SSE (network port) or stdio (no port)
    # Check if it's actually listening on a port to determine transport
    if [ "$server" = "mcp" ]; then
        if [ "$pid_valid" = true ]; then
            if [ "$port_listening" = true ] && [ "$port_pid" = "$pid" ]; then
                # MCP is using SSE transport (network-based)
                echo -e "  ${GREEN}✓${NC} $name: ${GREEN}Running${NC} (PID: $pid, Port: $port) [SSE transport]"
                echo -e "    ${GREEN}✓${NC} Process running | ${GREEN}✓${NC} Port $port listening"
                return 0
            else
                # MCP is using stdio transport (pipe-based)
                echo -e "  ${GREEN}✓${NC} $name: ${GREEN}Running${NC} (PID: $pid) [stdio transport, no port]"
                echo -e "    ${GREEN}✓${NC} Process running"
                return 0
            fi
        else
            echo -e "  ${RED}✗${NC} $name: ${RED}Not Running${NC}"
            if [ -n "$pid" ]; then
                echo -e "    ${RED}✗${NC} Process PID:$pid DEAD"
            else
                echo -e "    ${RED}✗${NC} No PID file"
            fi
            return 1
        fi
    fi
    
    # Network-based servers: check port binding
    if [ "$pid_valid" = true ] && [ "$port_listening" = true ] && [ "$port_pid" = "$pid" ]; then
        echo -e "  ${GREEN}✓${NC} $name: ${GREEN}Running${NC} (PID: $pid, Port: $port)"
        echo -e "    ${GREEN}✓${NC} Process running | ${GREEN}✓${NC} Port $port listening"
        return 0
    else
        echo -e "  ${RED}✗${NC} $name: ${RED}Not Running${NC}"
        
        if [ -n "$pid" ]; then
            [ "$pid_valid" = true ] && echo -e "    ${GREEN}✓${NC} Process PID:$pid running" || echo -e "    ${RED}✗${NC} Process PID:$pid DEAD"
        else
            echo -e "    ${RED}✗${NC} No PID file"
        fi
        
        if [ "$port_listening" = true ]; then
            if [ "$port_pid" = "$pid" ]; then
                echo -e "    ${GREEN}✓${NC} Port $port listening"
            else
                echo -e "    ${YELLOW}⚠${NC}  Port $port occupied by PID:$port_pid (WRONG PROCESS)"
            fi
        else
            echo -e "    ${RED}✗${NC} Port $port not listening"
        fi
        return 1
    fi
}

# Start single server
start_server() {
    local server=$1
    local start_mode=${2:-normal}
    local config=$(get_config "$server")
    [ -z "$config" ] && { log_error "Unknown server: $server"; return 1; }
    
    parse_config "$config"
    
    # Check if server is enabled
    if [ "$enabled" != "true" ]; then
        log_warn "$name is disabled in configuration - skipping"
        return 0
    fi

    log_info "Starting $name (port: $port)..."
    
    # Check current status
    local pid=""
    local pid_valid=false
    [ -f "$pid_file" ] && pid=$(cat "$pid_file")
    is_running "$pid" && pid_valid=true
    
    local port_pid=$(get_port_pid "$port")
    
    # Handle states
    if [ "$pid_valid" = true ] && [ "$port_pid" = "$pid" ]; then
        log_warn "$name is already running (PID: $pid, Port: $port)"
        log_warn "Use 'stop $server' first, or 'restart $server'"
        return 1
    fi
    
    if [ "$pid_valid" = false ] && [ -f "$pid_file" ]; then
        log_warn "Found dead PID file (PID: $pid) - cleaning up"
        rm -f "$pid_file"
    fi

    if [ "$REAP_STRAY_SCRIPT_PROCESSES" = "true" ]; then
        if ! reap_owned_script_processes "$script" "$name" "$pid" 10; then
            log_warn "Some stray $name processes may still be shutting down"
        fi
        sleep "$RETRY_INTERVAL"
        port_pid=$(get_port_pid "$port")
    fi

    if [ -n "$port_pid" ] && [ "$port_pid" != "$pid" ]; then
        if process_matches_script "$port_pid" "$script"; then
            log_warn "Port $port is occupied by stray $name process (PID: $port_pid) - reclaiming it"
            kill -9 "$port_pid" 2>/dev/null || true
            sleep "$RETRY_INTERVAL"
            port_pid=$(get_port_pid "$port")
        fi
        if [ -n "$port_pid" ] && [ "$port_pid" != "$pid" ]; then
            log_error "Port $port is occupied by PID: $port_pid"
            log_error "Use 'force-stop $server' to kill it"
            return 1
        fi
    fi

    if [ "$server" = "api" ]; then
        cleanup_sqlite_test_data_if_enabled || return 1
    fi
    
    local configured_mcp_transport=""
    if [ "$server" = "mcp" ]; then
        configured_mcp_transport=$(read_config "MCP_SERVER__TRANSPORT" "legacy_sse")
        configured_mcp_transport=$(printf '%s' "$configured_mcp_transport" | tr '[:upper:]' '[:lower:]')
    fi

    # Start detached in a fresh session so processes survive non-interactive
    # shell/session exit and are not reaped with the launcher process.
    nohup setsid "$PYTHON_BIN" "$script" "${ORIG_ARGS[@]}" > "$log" 2>&1 < /dev/null &
    local new_pid=$!
    echo "$new_pid" > "$pid_file"

    if [ "$start_mode" = "no-block" ]; then
        local quick_elapsed=0
        local quick_wait=10
        while [ $quick_elapsed -lt $quick_wait ]; do
            if ! is_running "$new_pid"; then
                log_error "$name process died during launch - check $log"
                rm -f "$pid_file"
                return 1
            fi

            if [ "$server" = "mcp" ]; then
                local mcp_port_pid
                mcp_port_pid=$(get_port_pid "$port")
                if [ "$mcp_port_pid" = "$new_pid" ]; then
                    log_success "$name launched (PID: $new_pid, Port: $port) [SSE transport]"
                    return 0
                fi
                if [ "$configured_mcp_transport" = "stdio" ] && [ $quick_elapsed -ge 1 ]; then
                    log_success "$name launched (PID: $new_pid) [stdio transport, no port]"
                    return 0
                fi
            else
                local quick_port_pid
                quick_port_pid=$(get_port_pid "$port")
                if [ "$quick_port_pid" = "$new_pid" ]; then
                    log_success "$name launched (PID: $new_pid, Port: $port)"
                    return 0
                fi
            fi

            sleep "$RETRY_INTERVAL"
            quick_elapsed=$((quick_elapsed + RETRY_INTERVAL))
        done

        if is_running "$new_pid"; then
            if [ "$server" = "mcp" ]; then
                log_success "$name launched (PID: $new_pid, pending transport/health confirmation)"
            else
                log_success "$name launched (PID: $new_pid, Port: $port, pending health confirmation)"
            fi
            return 0
        fi

        log_error "$name did not claim port $port during launch window - check $log"
        rm -f "$pid_file"
        return 1
    fi
    
    log_info "Waiting ${INITIAL_WAIT}s for startup..."
    sleep "$INITIAL_WAIT"
    
    # Use server-specific timeout or default
    local server_max_wait=$MAX_WAIT
    case "$server" in
        api) server_max_wait=$API_MAX_WAIT ;;
        mcp) server_max_wait=$MCP_MAX_WAIT ;;
        web) server_max_wait=$WEB_MAX_WAIT ;;
        a2a) server_max_wait=$A2A_MAX_WAIT ;;
    esac
    
    # Validate - check if MCP is using SSE (port) or stdio (no port)
    local elapsed=0
    
    # MCP can use either SSE or stdio - check which one is configured
    if [ "$server" = "mcp" ]; then
        # Wait and check if it binds to a port (SSE) or not (stdio)
        while [ $elapsed -lt $server_max_wait ]; do
            if is_running "$new_pid"; then
                local actual_port_pid=$(get_port_pid "$port")
                if [ "$actual_port_pid" = "$new_pid" ]; then
                    # MCP is using SSE transport (has port)
                    log_success "$name started (PID: $new_pid, Port: $port) [SSE transport]"
                    return 0
                elif [ "$configured_mcp_transport" = "stdio" ] && [ $elapsed -ge 1 ]; then
                    # After 5s, if no port, assume stdio transport
                    log_success "$name started (PID: $new_pid) [stdio transport, no port]"
                    return 0
                fi
            else
                log_error "$name process died - check $log"
                rm -f "$pid_file"
                return 1
            fi
            sleep "$RETRY_INTERVAL"
            elapsed=$((elapsed + RETRY_INTERVAL))
        done
        if is_running "$new_pid"; then
            log_warn "$name still initialising after ${server_max_wait}s (PID: $new_pid); leaving process running"
            return 0
        fi
        log_error "$name failed to stabilise within ${server_max_wait}s"
        rm -f "$pid_file"
        return 1
    fi
    
    # Network-based servers: validate port binding
    local api_base_url=""
    local api_key=""
    if [ "$server" = "api" ]; then
        api_base_url=$(get_api_base_url)
        api_key=$(read_config "API_SERVER__API_KEY" "")
    fi

    while [ $elapsed -lt $server_max_wait ]; do
        if is_running "$new_pid"; then
            local actual_port_pid=$(get_port_pid "$port")
            if [ "$actual_port_pid" = "$new_pid" ]; then
                if [ "$server" = "api" ]; then
                    if api_reports_started "$api_base_url" "$api_key"; then
                        if api_reports_ready "$api_base_url" "$api_key"; then
                            log_success "$name started (PID: $new_pid, Port: $port, Ready: true)"
                        else
                            log_success "$name started (PID: $new_pid, Port: $port, Ready: false, Initialising)"
                        fi
                        return 0
                    fi
                else
                    log_success "$name started (PID: $new_pid, Port: $port)"
                    return 0
                fi
            fi
        else
            log_error "$name process died - check $log"
            rm -f "$pid_file"
            return 1
        fi
        
        sleep "$RETRY_INTERVAL"
        elapsed=$((elapsed + RETRY_INTERVAL))
    done
    
    if is_running "$new_pid"; then
        if [ "$server" = "api" ]; then
            log_warn "$name still initialising after ${server_max_wait}s (PID: $new_pid, waiting for readiness at ${api_base_url}/health); leaving process running"
        else
            log_warn "$name still initialising after ${server_max_wait}s (PID: $new_pid, waiting for port $port); leaving process running"
        fi
        return 0
    fi

    log_error "$name failed to bind to port $port within ${server_max_wait}s"
    rm -f "$pid_file"
    return 1
}

start_all_servers() {
    echo "Starting all enabled servers..."

    local launch_failures=0
    local started_servers=()
    local s=""

    for s in api web mcp a2a; do
        local config
        config=$(get_config "$s")
        [ -z "$config" ] && continue
        parse_config "$config"
        [ "$enabled" = "true" ] || continue
        if start_server "$s" "no-block"; then
            started_servers+=("$s")
        else
            launch_failures=$((launch_failures + 1))
        fi
    done

    if [ ${#started_servers[@]} -eq 0 ]; then
        if [ "$launch_failures" -ne 0 ]; then
            return 1
        fi
        log_warn "No enabled servers to start"
        return 0
    fi

    log_info "Waiting up to ${START_ALL_MAX_WAIT}s for launched services to expose /health..."
    local pending=("${started_servers[@]}")
    local elapsed=0
    while [ ${#pending[@]} -gt 0 ] && [ $elapsed -lt $START_ALL_MAX_WAIT ]; do
        local next_pending=()
        for s in "${pending[@]}"; do
            if server_started_for_all "$s"; then
                :
            else
                next_pending+=("$s")
            fi
        done
        pending=("${next_pending[@]}")
        [ ${#pending[@]} -eq 0 ] && break
        sleep "$RETRY_INTERVAL"
        elapsed=$((elapsed + RETRY_INTERVAL))
    done

    if [ ${#pending[@]} -gt 0 ]; then
        for s in "${pending[@]}"; do
            local config
            config=$(get_config "$s")
            parse_config "$config"
            log_warn "$name not yet responding on /health within ${START_ALL_MAX_WAIT}s; process left running"
        done
    else
        log_success "All launched services responded on /health within ${START_ALL_MAX_WAIT}s"
    fi

    [ "$launch_failures" -eq 0 ]
}

# Stop single server
stop_server() {
    local server=$1
    local config=$(get_config "$server")
    [ -z "$config" ] && { log_error "Unknown server: $server"; return 1; }
    
    parse_config "$config"
    log_info "Stopping $name..."
    
    local pid=""
    local pid_valid=false
    [ -f "$pid_file" ] && pid=$(cat "$pid_file")
    is_running "$pid" && pid_valid=true
    
    local port_pid=$(get_port_pid "$port")
    
    # Handle states
    if [ "$pid_valid" = false ] && [ -z "$port_pid" ]; then
        if [ -f "$pid_file" ]; then
            log_warn "$name not running (dead PID: $pid) - cleaning up"
            rm -f "$pid_file"
        else
            log_warn "$name is not running"
        fi
        return 0
    fi
    
    if [ "$pid_valid" = false ] && [ -n "$port_pid" ]; then
        log_error "PID invalid but port $port occupied by PID: $port_pid"
        log_error "Use 'force-stop $server'"
        return 1
    fi
    
    # Graceful stop
    log_info "Sending SIGTERM to $name (PID: $pid)..."
    kill -TERM "$pid" 2>/dev/null || true
    
    local elapsed=0
    while [ $elapsed -lt $SHUTDOWN_WAIT ]; do
        if ! is_running "$pid"; then
            log_success "$name stopped gracefully"
            rm -f "$pid_file"
            return 0
        fi
        sleep "$RETRY_INTERVAL"
        elapsed=$((elapsed + RETRY_INTERVAL))
    done
    
    # Force kill
    log_warn "$name did not stop gracefully, forcing..."
    kill -9 "$pid" 2>/dev/null || true
    sleep 1
    rm -f "$pid_file"
    log_success "$name stopped (forced)"
    return 0
}

# Force stop single server
force_stop_server() {
    local server=$1
    local config=$(get_config "$server")
    [ -z "$config" ] && { log_error "Unknown server: $server"; return 1; }
    
    parse_config "$config"
    log_info "Force-stopping $name..."
    
    local pid=""
    [ -f "$pid_file" ] && pid=$(cat "$pid_file")
    local port_pid=$(get_port_pid "$port")
    
    # Kill PID file process
    if [ -n "$pid" ] && is_running "$pid"; then
        log_info "Killing PID: $pid..."
        kill -9 "$pid" 2>/dev/null || true
    fi
    
    # Kill port process
    if [ -n "$port_pid" ]; then
        log_info "Killing process on port $port (PID: $port_pid)..."
        kill -9 "$port_pid" 2>/dev/null || true
    fi

    # Kill any orphaned server processes for this repo/server script that may
    # not have reached the port-bind stage yet and therefore escaped PID/port
    # based cleanup in a previous test fixture.
    if [ "$REAP_STRAY_SCRIPT_PROCESSES" = "true" ]; then
        if ! reap_owned_script_processes "$script" "$name" "$pid" 10; then
            log_warn "Some stray $name processes may still be shutting down"
        fi
    fi
    
    rm -f "$pid_file"
    sleep "$RETRY_INTERVAL"
    
    if [ -z "$(get_port_pid "$port")" ]; then
        log_success "$name force-stopped"
        return 0
    else
        log_error "Port $port still occupied"
        return 1
    fi
}

# Parse command-line arguments for --env FIRST (before reading config)
ENV_FILES=()  # Array to store multiple environment files
ORIG_ARGS=()  # Store original arguments (excluding command)
ARGS=()
for arg in "$@"; do
    if [[ "$arg" == --env ]]; then
        ENV_FILE_NEXT=true
    elif [[ "$ENV_FILE_NEXT" == true ]]; then
        ENV_FILES+=("$arg")  # Add to array of env files
        ENV_FILE_NEXT=false
        ORIG_ARGS+=("--env" "$arg")  # Store the original --env parameter
    elif [[ "$arg" == --env=* ]]; then
        env_file="${arg#--env=}"
        ENV_FILES+=("$env_file")  # Add to array of env files
        ORIG_ARGS+=("$arg")  # Store the original --env=parameter
    elif [[ "$arg" == --* ]]; then
        ORIG_ARGS+=("$arg")  # Store other parameters
    else
        ARGS+=("$arg")  # This is the command (start/stop/restart)
    fi
done

# For backward compatibility, also support single ENV_FILE variable
if [ ${#ENV_FILES[@]} -eq 0 ] && [ -n "$ENV_FILE" ]; then
    ENV_FILES=("$ENV_FILE")
fi

# Export the shared runtime env pointer for cloud_dog_config.
if [ ${#ENV_FILES[@]} -gt 0 ]; then
    ENV_FILE="${ENV_FILES[0]}"
    RESOLVED_ENV_FILES_CSV=$("$PYTHON_BIN" - "${ENV_FILES[@]}" <<'PY'
import sys
sys.path.insert(0, ".")
from src.utils.env_loader import resolve_env_files

print(",".join(resolve_env_files(sys.argv[1:])))
PY
)
    export CLOUD_DOG_ENV_FILES="${RESOLVED_ENV_FILES_CSV:-$(IFS=,; echo "${ENV_FILES[*]}")}"
fi

# Initialize configuration (after ENV_FILE is set so read_config can use it)
init_server_config

# Main commands
case "${ARGS[0]:-}" in
    start)
        if [ -n "${ARGS[1]}" ] && [ "${ARGS[1]}" != "all" ]; then
            start_server "${ARGS[1]}"
        else
            start_all_servers
        fi
        ;;
    stop)
        if [ -n "${ARGS[1]}" ] && [ "${ARGS[1]}" != "all" ]; then
            stop_server "${ARGS[1]}"
        else
            echo "Stopping all servers..."
            for s in web a2a mcp api; do stop_server "$s" || true; done
        fi
        ;;
    restart)
        if [ -n "${ARGS[1]}" ] && [ "${ARGS[1]}" != "all" ]; then
            stop_server "${ARGS[1]}" && sleep 2 && start_server "${ARGS[1]}"
        else
            # Build env arguments for recursive call
            env_args=()
            for env_file in "${ENV_FILES[@]}"; do
                env_args+=("--env" "$env_file")
            done
            $0 "${env_args[@]}" stop && sleep 2 && $0 "${env_args[@]}" start
        fi
        ;;
    force-stop)
        if [ -n "${ARGS[1]}" ] && [ "${ARGS[1]}" != "all" ]; then
            force_stop_server "${ARGS[1]}"
        else
            echo "Force-stopping all servers..."
            for s in web a2a mcp api; do force_stop_server "$s" || true; done
        fi
        ;;
    status)
        echo "═══════════════════════════════════════════════════════════════════"
        echo "  SQL Agent MCP Server - Status"
        echo "  (Ports from configuration: API=$API_PORT, Web=$WEB_PORT, MCP=$MCP_PORT, A2A=$A2A_PORT)"
        echo "═══════════════════════════════════════════════════════════════════"
        echo ""
        if [ -n "${ARGS[1]}" ]; then
            status_server "${ARGS[1]}"
        else
            for s in api web mcp a2a; do status_server "$s"; echo ""; done
        fi
        echo "═══════════════════════════════════════════════════════════════════"
        ;;
    status-all)
        echo "═══════════════════════════════════════════════════════════════════"
        echo "  SQL Agent MCP Server - Status (All Servers)"
        echo "  (Ports from configuration: API=$API_PORT, Web=$WEB_PORT, MCP=$MCP_PORT, A2A=$A2A_PORT)"
        echo "═══════════════════════════════════════════════════════════════════"
        echo ""
        for s in api web mcp a2a; do status_server "$s"; echo ""; done
        echo "═══════════════════════════════════════════════════════════════════"
        ;;
    start-all)
        start_all_servers
        ;;
    stop-all)
        # Stop does not strictly require env, but keep behaviour consistent.
        env_args=()
        for env_file in "${ENV_FILES[@]}"; do
            env_args+=("--env" "$env_file")
        done
        $0 "${env_args[@]}" stop
        ;;
    restart-all)
        # Restart all enabled servers (stop -> start), forwarding any --env args.
        env_args=()
        for env_file in "${ENV_FILES[@]}"; do
            env_args+=("--env" "$env_file")
        done
        $0 "${env_args[@]}" stop && sleep 2 && $0 "${env_args[@]}" start
        ;;
    force-stop-all)
        env_args=()
        for env_file in "${ENV_FILES[@]}"; do
            env_args+=("--env" "$env_file")
        done
        $0 "${env_args[@]}" force-stop
        ;;
    help)
        echo "═══════════════════════════════════════════════════════════════════"
        echo "  SQL Agent MCP Server - Help"
        echo "═══════════════════════════════════════════════════════════════════"
        echo ""
        echo "Usage: $0 <command> [server] [--env <file>]"
        echo ""
        echo "Commands:"
        echo "  start [server]      - Start server(s)"
        echo "  stop [server]       - Stop server(s) gracefully"
        echo "  restart [server]    - Restart server(s)"
        echo "  force-stop [server] - Force kill server(s)"
        echo "  status [server]     - Show status of one or all servers"
        echo "  status-all          - Show status of all servers"
        echo "  start-all           - Start all enabled servers"
        echo "  stop-all            - Stop all servers"
        echo "  restart-all         - Restart all enabled servers"
        echo "  force-stop-all      - Force stop all servers"
        echo "  help                - Show this help message"
        echo ""
        echo "Options:"
        echo "  --env <file>        - Environment file to use (e.g., --env env-mariadb)"
        echo ""
        echo "Available Servers:"
        echo "  api    - REST API Server               (Port: $API_PORT)"
        echo "  web    - Web UI Server                 (Port: $WEB_PORT)"
        echo "  mcp    - Model Context Protocol Server (Port: $MCP_PORT)"
        echo "  a2a    - Agent-to-Agent Server         (Port: $A2A_PORT)"
        echo ""
        echo "Server Status:"
        for s in api web mcp a2a; do
            config=$(get_config "$s")
            parse_config "$config"
            if [ "$enabled" = "true" ]; then
                echo "  $s: Enabled in config"
            else
                echo "  $s: Disabled in config"
            fi
        done
        echo ""
        echo "Configuration is read from:"
        echo "  1. env file (CLOUD_DOG__<SERVER>__PORT variables)"
        echo "  2. defaults.yaml (fallback)"
        echo ""
        echo "Timing Parameters (can be set via environment):"
        echo "  INITIAL_WAIT=$INITIAL_WAIT        - Wait after starting (seconds)"
        echo "  RETRY_INTERVAL=$RETRY_INTERVAL      - Time between checks (seconds)"
        echo "  MAX_WAIT=$MAX_WAIT            - Default max wait for start/stop (seconds)"
        echo "  SHUTDOWN_WAIT=$SHUTDOWN_WAIT       - Max wait for graceful shutdown (seconds)"
        echo ""
        echo "Server-Specific Timeouts:"
        echo "  API Server: ${API_MAX_WAIT}s (needs time for DB + LLM + context loading)"
        echo "  MCP Server: ${MCP_MAX_WAIT}s (needs LLM initialization)"
        echo "  Web Server: ${WEB_MAX_WAIT}s (starts quickly)"
        echo "  A2A Server: ${A2A_MAX_WAIT}s (starts quickly)"
        echo ""
        echo "═══════════════════════════════════════════════════════════════════"
        ;;
    "")
        # No command - show status of all servers
        echo "═══════════════════════════════════════════════════════════════════"
        echo "  SQL Agent MCP Server - Status"
        echo "  (Ports from configuration: API=$API_PORT, Web=$WEB_PORT, MCP=$MCP_PORT, A2A=$A2A_PORT)"
        echo "═══════════════════════════════════════════════════════════════════"
        echo ""
        for s in api web mcp a2a; do status_server "$s"; echo ""; done
        echo "═══════════════════════════════════════════════════════════════════"
        echo ""
        echo "Run './server_control.sh help' for available commands"
        ;;
    *)
        echo "Unknown command: ${ARGS[0]}"
        echo ""
        echo "Run './server_control.sh help' for available commands"
        exit 1
        ;;
esac
