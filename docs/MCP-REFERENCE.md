---
template-id: T-MCP
template-version: 1.0
applies-to: docs/MCP-REFERENCE.md
registry: service
required: must-have
when-applicable: ""
template-last-updated: 2026-06-12
template-owner: platform-standards

project: sql-agent-mcp-server
doc-last-updated: 2026-06-18
doc-git-commit: a57be375b100c71f052244ff6dabb2cd7c6eef9f
doc-git-branch: main
doc-source-shas: []
doc-age-policy: 90d
doc-conformance-stamp: 2026-06-18T00:00:00Z
---

# sql-agent-mcp-server — MCP-REFERENCE

> **Template version:** T-MCP v1.0 — MCP tool surface (JSON-RPC 2.0 at `/mcp`).

## 1. Auth model

Auth mode: `api_key` (default). Every request must include the service API key in the `X-API-Key` header (or the header name configured by `mcp_server.client_api_key_header`). The MCP server validates keys against the embedded IDAM database and resolves the caller's flat role (`admin`, `read-write`, `read-only`). Admin tools require the caller's key to own the `admin` role. All other tools require any valid authenticated key.

RBAC roles:
- **admin** — full access to all tools including user, group, API-key, and profile administration.
- **read-write** — query tools + file tools + context read tools.
- **read-only** — query tools (read path only) + context read tools.

Transports: `streamable_http` (POST `/mcp`), `legacy_sse` (GET `/sse` + POST `/messages`), `http_jsonrpc`, `stdio`.

## 2. Tools

35 tools registered in `src/servers/mcp/mcp_server_sse.py` (`_HANDLERS` + `_tools_catalog()`).

### 2.1 `query_database`

- **Description:** Execute a natural language query with the short sync budget (default ~50 s).
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "question": {"type": "string"},
      "agent_strategy": {"type": "string", "enum": ["simple", "react", "codeact", "rlm", "reflexion"], "default": "simple"},
      "use_history": {"type": "boolean", "default": true},
      "profile": {"type": "string", "description": "Database profile name; caller key must be authorised for the profile."}
    },
    "required": ["question"]
  }
  ```
- **Returns:** JSON object with `answer`, `sql`, `job_id`, `profile` audit metadata.
- **Errors:** `422` bad params; `403` profile not authorised; `504` sync budget exceeded.
- **Example call:**
  ```bash
  curl -X POST https://<host>/mcp \
    -H "Accept: application/json, text/event-stream" \
    -H "X-API-Key: ${API_KEY}" \
    -d '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"query_database","arguments":{"question":"How many orders were placed last month?"}},"id":1}'
  ```

### 2.2 `query_database_long`

- **Description:** Execute a natural language query with the long sync budget (default ~480 s). Use for complex multi-step queries.
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "question": {"type": "string"},
      "agent_strategy": {"type": "string", "enum": ["simple", "react", "codeact", "rlm", "reflexion"], "default": "simple"},
      "use_history": {"type": "boolean", "default": true},
      "profile": {"type": "string"}
    },
    "required": ["question"]
  }
  ```
- **Returns:** Same as `query_database`.
- **Errors:** `422` bad params; `403` profile not authorised; `504` long budget exceeded.

### 2.3 `query_database_async`

- **Description:** Submit a natural language query and return a `cloud_dog_jobs` job id immediately. The caller polls job status via the API `/jobs/{job_id}` endpoint.
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "question": {"type": "string"},
      "agent_strategy": {"type": "string", "enum": ["simple", "react", "codeact", "rlm", "reflexion"], "default": "simple"},
      "use_history": {"type": "boolean", "default": true},
      "profile": {"type": "string"}
    },
    "required": ["question"]
  }
  ```
- **Returns:** `{"job_id": "<uuid>", "status": "submitted"}`.
- **Errors:** `422` bad params; `403` profile not authorised.

### 2.4 `query_database_async_blocking`

- **Description:** Submit a natural language query and block until the `cloud_dog_jobs` result is ready, using the long sync budget.
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "question": {"type": "string"},
      "agent_strategy": {"type": "string", "enum": ["simple", "react", "codeact", "rlm", "reflexion"], "default": "simple"},
      "use_history": {"type": "boolean", "default": true},
      "profile": {"type": "string"}
    },
    "required": ["question"]
  }
  ```
- **Returns:** Same as `query_database` (resolved from jobs result).
- **Errors:** `422` bad params; `403` profile not authorised; `504` long budget exceeded.

### 2.5 `w28a_692_lifecycle_job`

- **Description:** Create a source-backed W28A-692 lifecycle evidence job through the job runtime. For testing only; not for production use.
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "outcome": {"type": "string", "enum": ["succeeded", "failed", "retry_wait", "cancelled", "running"]},
      "job_type": {"type": "string", "enum": ["query", "context_rebuild", "explain"], "default": "query"},
      "label": {"type": "string"}
    },
    "required": ["outcome"]
  }
  ```
- **Returns:** Created job record JSON.
- **Errors:** `422` bad params.

### 2.6 `context_rebuild_async`

- **Description:** Submit a context rebuild job asynchronously (admin only). Triggers a rebuild of the LLM context layer for one or all tables.
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "table_name": {"type": "string", "description": "Specific table to rebuild; omit for full rebuild."}
    },
    "required": []
  }
  ```
- **Returns:** `{"job_id": "<uuid>", "status": "submitted"}`.
- **Errors:** `403` non-admin caller.

### 2.7 `context_rebuild_async_blocking`

- **Description:** Submit a context rebuild job and block until the result is ready using the long sync budget (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "table_name": {"type": "string"}
    },
    "required": []
  }
  ```
- **Returns:** Rebuild result JSON.
- **Errors:** `403` non-admin caller; `504` long budget exceeded.

### 2.8 `get_context`

- **Description:** Get the database context summary (proxied to API server `/context`).
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {"type": "object", "properties": {}, "required": []}
  ```
- **Returns:** Context summary object with table list, field metadata, and semantic descriptions.
- **Errors:** `502` API server unavailable.

### 2.9 `get_schema`

- **Description:** Get the schema summary (proxied to API server `/context`). Alias for schema-focused consumers.
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {"type": "object", "properties": {}, "required": []}
  ```
- **Returns:** Schema summary JSON.
- **Errors:** `502` API server unavailable.

### 2.10 `list_tables`

- **Description:** List available tables in the configured database (proxied to API server).
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {"type": "object", "properties": {}, "required": []}
  ```
- **Returns:** `{"tables": [{"name": "<table>", "field_count": <n>}, ...]}`.
- **Errors:** `502` API server unavailable.

### 2.11 `get_table_details`

- **Description:** Get field-level details for a specific table (proxied to API server).
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "table_name": {"type": "string"}
    },
    "required": ["table_name"]
  }
  ```
- **Returns:** Table detail object with fields, types, and descriptions.
- **Errors:** `404` unknown table; `502` API server unavailable.

### 2.12 `clear_history`

- **Description:** Clear the in-session conversation history on the MCP server side. Does not affect job records.
- **RBAC:** read-only, read-write, admin (own session only)
- **Input schema:**
  ```json
  {"type": "object", "properties": {}, "required": []}
  ```
- **Returns:** `{"cleared": true}`.
- **Errors:** None expected.

### 2.13 `admin_list_profiles`

- **Description:** List all database profiles (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {"type": "object", "properties": {}, "required": []}
  ```
- **Returns:** `{"profiles": [...]}`.
- **Errors:** `403` non-admin caller.

### 2.14 `admin_create_profile`

- **Description:** Create a new database profile (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"name": {"type": "string"}},
    "required": ["name"]
  }
  ```
- **Returns:** Created profile object.
- **Errors:** `403` non-admin; `409` duplicate name.

### 2.15 `admin_update_profile`

- **Description:** Update an existing database profile by id (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"profile_id": {"type": "integer"}},
    "required": ["profile_id"]
  }
  ```
- **Returns:** Updated profile object.
- **Errors:** `403` non-admin; `404` profile not found.

### 2.16 `admin_delete_profile`

- **Description:** Delete a database profile by id (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"profile_id": {"type": "integer"}},
    "required": ["profile_id"]
  }
  ```
- **Returns:** `{"deleted": true}`.
- **Errors:** `403` non-admin; `404` profile not found.

### 2.17 `admin_list_users`

- **Description:** List all IDAM users (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {"type": "object", "properties": {}, "required": []}
  ```
- **Returns:** `{"users": [...]}`.
- **Errors:** `403` non-admin.

### 2.18 `admin_create_user`

- **Description:** Create a new IDAM user (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"username": {"type": "string"}},
    "required": ["username"]
  }
  ```
- **Returns:** Created user object.
- **Errors:** `403` non-admin; `409` duplicate username.

### 2.19 `admin_list_groups`

- **Description:** List all IDAM groups (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {"type": "object", "properties": {}, "required": []}
  ```
- **Returns:** `{"groups": [...]}`.
- **Errors:** `403` non-admin.

### 2.20 `admin_create_group`

- **Description:** Create a new IDAM group (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"name": {"type": "string"}},
    "required": ["name"]
  }
  ```
- **Returns:** Created group object.
- **Errors:** `403` non-admin; `409` duplicate name.

### 2.21 `admin_update_group`

- **Description:** Update an existing IDAM group by id (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"group_id": {"type": "integer"}},
    "required": ["group_id"]
  }
  ```
- **Returns:** Updated group object.
- **Errors:** `403` non-admin; `404` group not found.

### 2.22 `admin_delete_group`

- **Description:** Delete an IDAM group by id (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"group_id": {"type": "integer"}},
    "required": ["group_id"]
  }
  ```
- **Returns:** `{"deleted": true}`.
- **Errors:** `403` non-admin; `404` group not found.

### 2.23 `file_upload_base64`

- **Description:** Upload a file to the service file store using base64-encoded content.
- **RBAC:** read-write, admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "filename": {"type": "string"},
      "data": {"type": "string", "description": "Base64-encoded file content"},
      "content_type": {"type": "string", "default": "application/octet-stream"}
    },
    "required": ["filename", "data"]
  }
  ```
- **Returns:** `{"file_id": "<uuid>", "filename": "<name>", "size": <bytes>}`.
- **Errors:** `403` read-only caller; `413` file too large.

### 2.24 `file_list`

- **Description:** List files uploaded to the service file store.
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {"type": "object", "properties": {}, "required": []}
  ```
- **Returns:** `{"files": [{"file_id": "<uuid>", "filename": "<name>", "size": <bytes>}, ...]}`.
- **Errors:** `502` API server unavailable.

### 2.25 `file_get`

- **Description:** Get metadata for a specific file by id.
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"file_id": {"type": "string"}},
    "required": ["file_id"]
  }
  ```
- **Returns:** File metadata object.
- **Errors:** `404` file not found.

### 2.26 `file_download`

- **Description:** Download file content as base64-encoded string.
- **RBAC:** read-only, read-write, admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"file_id": {"type": "string"}},
    "required": ["file_id"]
  }
  ```
- **Returns:** `{"file_id": "<uuid>", "filename": "<name>", "data": "<base64>", "content_type": "<mime>"}`.
- **Errors:** `404` file not found.

### 2.27 `file_delete`

- **Description:** Delete a file from the service file store.
- **RBAC:** read-write, admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"file_id": {"type": "string"}},
    "required": ["file_id"]
  }
  ```
- **Returns:** `{"deleted": true}`.
- **Errors:** `403` read-only caller; `404` file not found.

### 2.28 `admin_list_api_keys`

- **Description:** List all API keys in the IDAM store (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {"type": "object", "properties": {}, "required": []}
  ```
- **Returns:** `{"api_keys": [...]}`.
- **Errors:** `403` non-admin.

### 2.29 `admin_create_api_key`

- **Description:** Create a new API key for a user (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"user_id": {"type": "integer"}},
    "required": ["user_id"]
  }
  ```
- **Returns:** Created API key object including the plaintext key value (shown once only).
- **Errors:** `403` non-admin; `404` user not found.

### 2.30 `admin_get_api_key`

- **Description:** Get API key details by id (admin only). Does not return the key value.
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"api_key_id": {"type": "integer"}},
    "required": ["api_key_id"]
  }
  ```
- **Returns:** API key metadata (no plaintext key).
- **Errors:** `403` non-admin; `404` key not found.

### 2.31 `admin_update_api_key`

- **Description:** Update API key properties: disabled flag, expiry, scopes, group membership (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "api_key_id": {"type": "integer"},
      "disabled": {"type": "boolean"},
      "expires_at": {"type": "string", "description": "ISO-8601 datetime or null"},
      "scopes": {"type": "string"},
      "groups": {"type": "string"}
    },
    "required": ["api_key_id"]
  }
  ```
- **Returns:** Updated API key metadata.
- **Errors:** `403` non-admin; `404` key not found.

### 2.32 `admin_revoke_api_key`

- **Description:** Permanently delete an API key (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"api_key_id": {"type": "integer"}},
    "required": ["api_key_id"]
  }
  ```
- **Returns:** `{"deleted": true}`.
- **Errors:** `403` non-admin; `404` key not found.

### 2.33 `admin_list_api_key_profiles`

- **Description:** List the database profiles bound to an API key (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {"api_key_id": {"type": "integer"}},
    "required": ["api_key_id"]
  }
  ```
- **Returns:** `{"profiles": [...]}`.
- **Errors:** `403` non-admin; `404` key not found.

### 2.34 `admin_bind_api_key_profile`

- **Description:** Bind an API key to a database profile, granting that key access to profile-scoped queries (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "api_key_id": {"type": "integer"},
      "profile_id": {"type": "integer"}
    },
    "required": ["api_key_id", "profile_id"]
  }
  ```
- **Returns:** Binding confirmation object.
- **Errors:** `403` non-admin; `404` key or profile not found; `409` already bound.

### 2.35 `admin_unbind_api_key_profile`

- **Description:** Remove the binding between an API key and a database profile (admin only).
- **RBAC:** admin
- **Input schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "api_key_id": {"type": "integer"},
      "profile_id": {"type": "integer"}
    },
    "required": ["api_key_id", "profile_id"]
  }
  ```
- **Returns:** `{"unbound": true}`.
- **Errors:** `403` non-admin; `404` key or profile not found.

## 3. Cross-references
- [API-REFERENCE.md](API-REFERENCE.md)
- [A2A-REFERENCE.md](A2A-REFERENCE.md)
- [ROLES-AND-USECASES.md](ROLES-AND-USECASES.md)
- PS-72-mcp-a2a-webui.md

## 4. Project-specific notes

### Transport modes

Configured by `mcp_server.transport` (`legacy_sse` | `streamable_http` | `http_jsonrpc` | `stdio`):

| Mode | Endpoint |
|------|----------|
| `legacy_sse` | `GET /sse` bootstrap + `POST /messages` |
| `streamable_http` | `POST /mcp`, `DELETE /mcp` |
| `http_jsonrpc` | `POST /messages` |
| `stdio` | stdin/stdout newline-delimited JSON-RPC |

### Async query contract

`query_database_async` and `query_database_async_blocking` route via `cloud_dog_jobs`. When `wait=false`, the response includes `job_id` + `guid`; the client resolves completion via `GET /jobs/{job_id}` on the API server.

### Source verification

- Tool catalogue source: `src/servers/mcp/mcp_server_sse.py` — `_tools_catalog()` + `_HANDLERS`
- 35 tools verified present as string literals in source.
- Transport compliance tests: `tests/integration/IT2.21_MCPModesCompliance/`
- Protocol tests: `tests/integration/IT2.1_MCPProtocol/test_mcp_protocol_comprehensive.py`
