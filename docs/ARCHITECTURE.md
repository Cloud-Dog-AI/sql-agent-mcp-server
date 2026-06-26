---
template-id: T-ARC
template-version: 1.0
applies-to: docs/ARCHITECTURE.md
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

# SQL Agent MCP Server — Architecture

## W28A-421 Review Status
- Reviewed for external/shareable publication during W28A-421.
- Source basis: `defaults.yaml`, 8 server source files, 216 discovered routes/endpoints, and 27 MCP tools.
- Internal-only absolute paths, environment-specific hosts, and private registries have been removed from this shareable document set.

## 1. Overview
`sql-agent-mcp-server` is a multi-interface SQL reasoning service that converts natural-language questions into safe query workflows across API, MCP, A2A, and Web UI interfaces.

The runtime is organised around a shared SQL agent core, context build/validation subsystem, and job orchestration model. It supports synchronous and asynchronous query execution with history, context introspection, and rebuild operations.

Within the Cloud-Dog AI platform, it is both a standalone analytical service and a downstream dependency of orchestration clients such as `chat-client`.

## 2. System Context Diagram
```mermaid
graph TB
    subgraph External
        USER[User / API Client]
        BROWSER[Web UI User]
        MCPCLIENT[MCP Client]
        A2ACLIENT[A2A Client]
        LLM[LLM Provider]
        DATA[(Business Data Sources)]
        AUTHDB[(Auth/Jobs SQLite or SQL DB)]
        VAULT[HashiCorp Vault]
    end

    subgraph "Cloud-Dog AI Platform"
        THIS[<b>sql-agent-mcp-server</b>]
        CHAT[chat-client]
        EXP[expert-agent-mcp-server]
    end

    USER -->|REST| THIS
    BROWSER -->|Web UI| THIS
    MCPCLIENT -->|MCP tools| THIS
    A2ACLIENT -->|A2A calls| THIS
    CHAT -->|MCP/API composition| THIS
    EXP -->|cross-agent workflow| THIS
    THIS -->|query generation| LLM
    THIS -->|SQL execution| DATA
    THIS -->|identity/jobs state| AUTHDB
    THIS -->|secret/config| VAULT
```

The service is a query-planning and execution intermediary: it protects data access with auth and validation while exposing multiple protocol surfaces for different clients.

## 3. Component Architecture
```mermaid
graph LR
    subgraph Transport Layer
        API[API Server<br/>src/servers/api/api_server.py]
        WEB[Web Server<br/>src/servers/web/web_server.py]
        MCP1[MCP stdio<br/>mcp_server.py]
        MCP2[MCP HTTP/SSE<br/>mcp_server_sse.py]
        A2A[A2A Server<br/>src/servers/a2a/a2a_server.py]
    end

    subgraph Domain Layer
        AGENT[SQL Agent Core<br/>src/agent/sql_agent.py]
        CTX[Context Builder/Validator<br/>src/database/context_builder.py + src/validation]
        AUTH[Auth and API Keys<br/>src/auth/*]
        JOBS[Job Manager + DB<br/>src/agent/job_manager.py]
        LLM[LLM Service<br/>src/llm/*]
        CFG[Config Manager<br/>src/config/*]
    end

    subgraph Data Layer
        APPDB[Server/Auth DB]
        JOBDB[Job DB]
        CACHE[cache/context.json + system_context.md]
        TARGET[(Target SQL Databases)]
    end

    API --> AUTH --> AGENT
    WEB --> AUTH --> AGENT
    MCP1 --> AUTH --> AGENT
    MCP2 --> AUTH --> AGENT
    A2A --> AUTH --> AGENT
    AGENT --> CTX
    AGENT --> LLM
    AGENT --> TARGET
    AGENT --> JOBS
    JOBS --> JOBDB
    AUTH --> APPDB
    CTX --> CACHE
    CFG -.-> API
    CFG -.-> WEB
    CFG -.-> MCP2
```

All entry interfaces converge on the same agent/context/auth subsystems to keep SQL behaviour and security policy consistent.

## 4. Module Decomposition
| Module | Path | Responsibility | Platform Package |
|---|---|---|---|
| API server | `src/servers/api/api_server.py` | REST routes for query, context, history, rebuild, auth checks | `fastapi` |
| Web server | `src/servers/web/web_server.py` | UI and MCP proxy endpoints | `fastapi` |
| MCP servers | `src/servers/mcp/mcp_server.py`, `src/servers/mcp/mcp_server_sse.py` | stdio + HTTP/SSE MCP transport support | `mcp`/`fastmcp` |
| A2A server | `src/servers/a2a/a2a_server.py` | Agent-to-agent endpoint handling | — |
| SQL agent | `src/agent/sql_agent.py` | Query planning, SQL synthesis, execution flow | — |
| Context subsystem | `src/database/context_builder.py`, `src/context/*`, `src/validation/*` | Data context construction and validation | — |
| Auth subsystem | `src/auth/*` | User/group/API-key and role logic | — |
| Job subsystem | `src/agent/job_manager.py`, `src/agent/job_db.py` | Async job persistence and lifecycle | — |
| LLM subsystem | `src/llm/*` | Provider integration and model calls | — |
| Config/runtime | `src/config/*`, `src/utils/*` | Config precedence and runtime helpers | platform-compatible patterns |

## 5. Data Model
```mermaid
erDiagram
    USER ||--o{ API_KEY : owns
    USER ||--o{ USER_GROUP : member_of
    GROUP ||--o{ USER_GROUP : has
    API_KEY ||--o{ API_KEY_GROUP : maps
    GROUP ||--o{ API_KEY_GROUP : grants
    USER ||--o{ ACCESS_LOG : generates
    JOB ||--o{ JOB : references

    USER { int id string username string email }
    GROUP { int id string name }
    API_KEY { int id int user_id string key_hash }
    ACCESS_LOG { int id int user_id string action datetime created_at }
    JOB { int id string app_id string job_id string status }
```

The runtime persists identity and API key state in auth tables and tracks async query operations in a dedicated jobs table. Context artefacts are also materialised under `cache/`.

## 6. Interface Specifications
### 6.1 REST API
| Method | Path | Description | Auth |
|---|---|---|---|
| GET | `/` | API descriptor | Optional |
| GET | `/health` | Health status | None |
| POST | `/query` | Execute SQL-agent query | API key |
| GET | `/context` | Context summary | API key |
| GET | `/context/metadata` | Metadata context | API key |
| GET | `/context/validate` | Validation checks | API key |
| POST | `/context/rebuild/{table_name}` | Table context rebuild | API key |
| POST | `/context/rebuild` | Full context rebuild | API key |
| GET | `/history` | Query history | API key |
| POST | `/history/clear` | Clear history | API key |

### 6.2 MCP Tools
| Tool | Description | Category |
|---|---|---|
| `query_database` | Main natural-language SQL query operation | query |
| `get_context` | Return current context snapshot | context |
| `list_tables` | List discovered tables | metadata |
| `get_schema` | Return table schema details | metadata |
| `get_table_details` | Detailed table information | metadata |
| `clear_history` | Clear query/session history | admin |

### 6.3 A2A Endpoints
| Endpoint | Description | Protocol |
|---|---|---|
| A2A server root/health/actions | Cross-agent query contract | HTTP/WebSocket (project A2A server) |


### 6.4 MCP Modes And Compliance

The MCP subsystem is required to satisfy the transport/lifecycle contract consumed by `chat-client`.

| Mode | Transport Shape | Required Behaviour | Implementation |
|---|---|---|---|
| `legacy_sse` | `GET /sse` + message endpoint | Correlated JSON-RPC responses over SSE stream with structured errors. | `src/servers/mcp/mcp_server_sse.py` |
| `http_jsonrpc` | `POST /messages` | Request/response JSON-RPC over HTTP with `result` or structured `error`. | `src/servers/mcp/mcp_server_sse.py` |
| `streamable_http` | `POST /mcp`, `DELETE /mcp` | Session-aware JSON-RPC with explicit terminate semantics. | `src/servers/mcp/mcp_server_sse.py` |
| `stdio` | stdio JSON-RPC framing | Initialise lifecycle, tool listing, and invalid-method error handling. | `start_mcp_server.py`, `src/servers/mcp/mcp_server.py` |
| `wait=false` async mode | MCP tools/call + API polling | Return job reference (`job_id`/`guid`) and resolve through API status polling. | MCP proxy to `/query` and `/jobs/*` |

Required lifecycle path:

1. Client sends `initialize` and receives protocol-compatible response.
2. Client sends `notifications/initialized`.
3. Client calls `tools/list` and at least one `tools/call`.
4. Invalid method/tool calls return structured JSON-RPC errors.
5. For async flows, `wait=false` returns a job reference resolved through API polling.

### 6.5 Audit Trail Architecture

The service now emits append-only JSONL audit events via `cloud_dog_logging`:

- Sink path: `log.audit_log_file` (default `./logs/audit.log.jsonl`).
- Event categories:
  - Query executions (`/query`, `/query-sync`) as `tool.call` events.
  - Context write operations (`/context/*` write routes) as CRUD audit events.
  - Admin write operations (`/logs/clear`, `/history/clear`, stop/delete admin routes).
- Actor identity source:
  - `request.state.user` (user/system admin context).
  - Fallback system API-key actor.

This audit trail is additive and does not replace operational server logs.


## 7. Dependencies & External Services
### 7.1 Platform Packages
| Package | Version | Usage in this project |
|---|---|---|
| `fastapi` | via pyproject | API and web transports |
| `mcp` / `fastmcp` | via pyproject | MCP protocol support |
| `cloud_dog_config` | via pyproject | Active config adapter, env-file resolution, Vault/default merge |
| `cloud_dog_logging` | via pyproject | Active logger bootstrap, request correlation middleware, and JSONL audit trail |
| (planned/partial) `cloud_dog_api_kit` | platform alignment target | API factory standardisation |
| (planned/partial) `cloud_dog_idam` | platform alignment target | Auth standardisation |

### 7.2 External Services
| Service | Purpose | Connection | Vault Path |
|---|---|---|---|
| LLM provider | SQL reasoning and context support | `llm.*` config | `dev.models.*` |
| Target SQL database(s) | Query execution | `db.*` connection settings | `dev.databases.*` |
| Auth/job persistence | Service state | `database/server.db`, `database/jobs.db` or DSN | `dev.databases.*` |
| Vault | Secret retrieval | env/vault config | `secret/*` |

### 7.3 Cross-Project Dependencies
```mermaid
graph LR
    THIS[<b>sql-agent-mcp-server</b>]
    CHAT[chat-client]
    EXP[expert-agent]
    INDEX[index-retriever]

    CHAT -->|MCP/API SQL workflows| THIS
    EXP -->|cross-agent orchestration| THIS
    THIS -->|optional retrieval context| INDEX
```

## 8. Configuration Architecture
```mermaid
graph TD
    ENV[os.environ] --> MERGE
    ENVFILE[tests/env-* or private/env-*] --> MERGE
    YAML[config.yaml] --> MERGE
    DEFAULTS[defaults.yaml] --> MERGE
    VAULT[Vault (if configured)] --> MERGE
    MERGE[cloud_dog_config adapter] --> APP[SQL agent runtime]
```

Primary config domains: `api_server`, `web_server`, `mcp_server`, `a2a_server`, `llm`, `db`, `context`, `query`, and `test`.

The active runtime path is now immutable during load:
- precedence remains `os.environ -> env file(s) -> config.yaml -> defaults.yaml`
- `src/config/config_manager.py` is a thin compatibility adapter over `cloud_dog_config.load_config(...)`
- `src/utils/env_loader.py` resolves explicit env-file chains, including `LOCAL_DOCKER_SOURCE_ENV`, without mutating `os.environ`

## 9. Security Architecture
- Authentication: API-key based runtime checks and user/group auth tables.
- Authorisation: role/group-based controls for query and admin routes.
- Secrets: credentials loaded from env/config/Vault-backed patterns.
- Audit: access logs and query/job trace records.
- Network: separate endpoints for API/Web/MCP/A2A; TLS/proxy options via config.

## 10. Deployment Architecture
```mermaid
graph TB
    subgraph Development
        DEV[Local venv<br/>start_*_server.py]
    end

    subgraph Preprod
        PRE[Docker runtime]
        PREDB[(SQL target + service DB)]
        PREV[Vault]
    end

    subgraph Production
        PROD[Managed container/service]
        PRODDB[(Managed SQL)]
        PRODV[Vault]
        PROXY[TLS Proxy]
    end

    DEV -.->|promote| PRE
    PRE -.->|promote| PROD
    PRE --> PREDB
    PROD --> PRODDB
    PRE --> PREV
    PROD --> PRODV
```

## 11. Key Flows
### 11.1 API Query Execution Flow
```mermaid
sequenceDiagram
    participant U as API Client
    participant API as /query
    participant AUTH as Auth Layer
    participant AG as SQL Agent
    participant CTX as Context Subsystem
    participant DB as Target Database

    U->>API: POST /query
    API->>AUTH: validate API key
    AUTH-->>API: authorised
    API->>AG: execute question
    AG->>CTX: fetch/validate context
    AG->>DB: run SQL
    DB-->>AG: result rows
    AG-->>API: formatted answer + metadata
    API-->>U: response
```

### 11.2 MCP JSON-RPC Tool Flow
```mermaid
sequenceDiagram
    participant M as MCP Client
    participant MCP as MCP Server
    participant API as API Backend
    participant JOB as Job Manager

    M->>MCP: tools/call(query_database)
    MCP->>API: proxy /query
    API->>JOB: create or update job
    JOB-->>API: job state/result
    API-->>MCP: payload
    MCP-->>M: MCP result
```

## 12. Non-Functional Characteristics
| Characteristic | Approach |
|---|---|
| Scalability | Multi-interface front doors over shared core; async jobs for long-running queries |
| Reliability | Health/context validation endpoints and explicit rebuild controls |
| Observability | Query history, access logs, and structured server logs |
| Performance | Cached context artefacts and async MCP proxying |
| Maintainability | Layered separation across `servers`, `agent`, `context`, `auth`, and `database` |
