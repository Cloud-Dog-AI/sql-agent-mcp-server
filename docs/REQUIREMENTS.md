---
template-id: T-REQ
template-version: 1.1
applies-to: docs/REQUIREMENTS.md
project: sql-agent-mcp-server
doc-last-updated: 2026-06-18T00:00:00Z
doc-git-commit: 753dfaff09991da469be648db68c92ec34c736e8
doc-git-branch: main
doc-age-policy: indefinite
doc-conformance-stamp: 2026-06-12T16:37:17Z
req-trace-version: 1.0
req-id-prefixes-used: [SV, BO, BR, FR, UC, CS, NF, R, F]
surface-coverage: [api, mcp, a2a, webui]
---

# sql-agent-mcp-server — Requirements

## W28A-421 Review Status
- Reviewed for external/shareable publication during W28A-421.
- Source basis: `defaults.yaml`, 8 server source files, 217 discovered routes/endpoints, 6 stdio MCP tools, 19 streamable/SSE MCP tools, and 3 MCP resources.
- Internal-only absolute paths, environment-specific hosts, and private registries have been removed from this shareable document set.

Last updated: 2026-03-12
Status: Audit remediation baseline (W28A-138)

This document formalises audited capability coverage into explicit use-case and requirement identifiers.
It reflects existing implementation and tests in this repository; it does not introduce aspirational platform scope.

## 1. Stakeholders & Actors

- End User: submits natural-language questions and views results.
- Admin Operator: manages metadata, context, logs, configuration, and operations.
- API Consumer: integrates directly with REST query, jobs, and context endpoints.
- Web User: operates the Web UI panels for query, jobs, context, configuration, and status.
- MCP Client: consumes MCP tools/resources over supported transports.
- A2A Client: uses websocket A2A actions for query and status workflows.
- Platform Ops: runs server lifecycle controls and release checks.

## 2. High-Level Use Cases (UC-01 through UC-87)

| UC ID | Domain | Use Case | Primary Actor |
|---|---|---|---|
| `UC-01` | SQL Query & Execution | Submit Natural Language Query (Async) | End User |
| `UC-02` | SQL Query & Execution | Submit Natural Language Query (Sync) | Admin Operator |
| `UC-03` | SQL Query & Execution | View Query Result | API Consumer |
| `UC-04` | SQL Query & Execution | View Generated SQL | Web User |
| `UC-05` | SQL Query & Execution | Rerun Query | MCP Client |
| `UC-06` | SQL Query & Execution | Copy Generated SQL | A2A Client |
| `UC-07` | SQL Query & Execution | Cross-Interface Query Equivalence | Platform Ops |
| `UC-08` | SQL Query & Execution | Semantic Query Interpretation | End User |
| `UC-09` | Context Management | Build Context (Full) | Admin Operator |
| `UC-10` | Context Management | Rebuild Context for Table | API Consumer |
| `UC-11` | Context Management | Update Context | Web User |
| `UC-12` | Context Management | View Context | MCP Client |
| `UC-13` | Context Management | View Full Context | A2A Client |
| `UC-14` | Context Management | Validate Context | Platform Ops |
| `UC-15` | Context Management | View Context Build Status | End User |
| `UC-16` | Context Management | Download Context | Admin Operator |
| `UC-17` | Context Management | View Tables | API Consumer |
| `UC-18` | Context Management | Context Quality Metrics | Web User |
| `UC-19` | Job Management | View Job Status | MCP Client |
| `UC-20` | Job Management | List Jobs | A2A Client |
| `UC-21` | Job Management | View Job Details | Platform Ops |
| `UC-22` | Job Management | Delete Job | End User |
| `UC-23` | Job Management | Stop Running Job | Admin Operator |
| `UC-24` | Job Management | Cross-Interface Job Lifecycle | API Consumer |
| `UC-25` | Job Management | Cross-Interface Error Contracts | Web User |
| `UC-26` | Job Management | Cross-Interface Formatting | MCP Client |
| `UC-27` | Job Management | Async Wait=False Job Resolution | A2A Client |
| `UC-28` | Authentication & Session | Web UI Login | Platform Ops |
| `UC-29` | Authentication & Session | Web UI Logout | End User |
| `UC-30` | Authentication & Session | API Key Authentication | Admin Operator |
| `UC-31` | Authentication & Session | Cross-Interface Security | API Consumer |
| `UC-32` | Authentication & Session | Cross-Interface Secret Handling | Web User |
| `UC-33` | Authentication & Session | Web UI User Management | MCP Client |
| `UC-34` | Configuration | View Configuration | A2A Client |
| `UC-35` | Configuration | Configuration Chain Integrity | Platform Ops |
| `UC-36` | Configuration | Validate Config at Startup | End User |
| `UC-37` | Configuration | Config Rebuild Trigger | Admin Operator |
| `UC-38` | Configuration | View Feature Flags | API Consumer |
| `UC-39` | Metadata Administration | View Table Metadata | Web User |
| `UC-40` | Metadata Administration | Update Table Metadata | MCP Client |
| `UC-41` | Metadata Administration | Search Tables | A2A Client |
| `UC-42` | Metadata Administration | View Sample Data | Platform Ops |
| `UC-43` | Metadata Administration | View Field Descriptions | End User |
| `UC-44` | Metadata Administration | Context Admin Coverage | Admin Operator |
| `UC-45` | Observability & Monitoring | View Health Status | API Consumer |
| `UC-46` | Observability & Monitoring | View Server Status | Web User |
| `UC-47` | Observability & Monitoring | View Activity Statistics | MCP Client |
| `UC-48` | Observability & Monitoring | View Logs | A2A Client |
| `UC-49` | Observability & Monitoring | Download Logs | Platform Ops |
| `UC-50` | Observability & Monitoring | Clear Logs | End User |
| `UC-51` | Observability & Monitoring | API Readiness Contract | Admin Operator |
| `UC-52` | Web UI Operations | Web UI Dashboard | API Consumer |
| `UC-53` | Web UI Operations | Web UI Query Panel | Web User |
| `UC-54` | Web UI Operations | Web UI Jobs Panel | MCP Client |
| `UC-55` | Web UI Operations | Web UI Data Context Panel | A2A Client |
| `UC-56` | Web UI Operations | Web UI Configuration Panel | Platform Ops |
| `UC-57` | Web UI Operations | Web UI Authentication Panel | End User |
| `UC-58` | Web UI Operations | Web UI Activity Panel | Admin Operator |
| `UC-59` | Web UI Operations | Web UI Logs Panel | API Consumer |
| `UC-60` | Web UI Operations | Web UI Tables Panel | Web User |
| `UC-61` | Web UI Operations | Web UI API Document Panel | MCP Client |
| `UC-62` | Web UI Operations | Web UI MCP Test Panel | A2A Client |
| `UC-63` | Web UI Operations | Web UI A2A Test Panel | Platform Ops |
| `UC-64` | MCP Protocol | MCP Initialize | End User |
| `UC-65` | MCP Protocol | MCP Tools List | Admin Operator |
| `UC-66` | MCP Protocol | MCP Tool Call (query_database) | API Consumer |
| `UC-67` | MCP Protocol | MCP Resources List/Read | Web User |
| `UC-68` | MCP Protocol | MCP Streamable HTTP | MCP Client |
| `UC-69` | MCP Protocol | MCP HTTP JSON-RPC | A2A Client |
| `UC-70` | MCP Protocol | MCP Legacy SSE | Platform Ops |
| `UC-71` | MCP Protocol | MCP Stdio Mode | End User |
| `UC-72` | MCP Protocol | MCP Async Wait=False | Admin Operator |
| `UC-73` | A2A Protocol | A2A WebSocket Connection | API Consumer |
| `UC-74` | A2A Protocol | A2A Query Submission | Web User |
| `UC-75` | A2A Protocol | A2A Custom Messages | MCP Client |
| `UC-76` | A2A Protocol | A2A Real-Time Updates | A2A Client |
| `UC-77` | System Operations | Start Servers | Platform Ops |
| `UC-78` | System Operations | Stop Servers | End User |
| `UC-79` | System Operations | Restart Servers | Admin Operator |
| `UC-80` | System Operations | View Server Status | API Consumer |
| `UC-81` | System Operations | Docker Fast-Fail Profile (10-table) | Web User |
| `UC-82` | System Operations | Docker Full Profile (48-table) | MCP Client |
| `UC-83` | System Operations | LLM Model Swap | A2A Client |
| `UC-84` | Multi-Language Support | Query in Non-English Language | Platform Ops |
| `UC-85` | Multi-Language Support | Spanish Discovery (Prebuilt i18n) | End User |
| `UC-86` | Multi-Language Support | Spanish Legacy Fallback | Admin Operator |
| `UC-87` | Multi-Language Support | Multi-Language Context Generation | API Consumer |

## 3. Functional Requirements (FR-01 through FR-87)

| FR ID | Domain | Requirement | Interfaces | Standards | Traces To |
|---|---|---|---|---|---|
| `FR-01` | SQL Query & Execution | The system shall support submit natural language query (async) as an auditable capability in the sql query & execution domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-01` |
| `FR-02` | SQL Query & Execution | The system shall support submit natural language query (sync) as an auditable capability in the sql query & execution domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-02` |
| `FR-03` | SQL Query & Execution | The system shall support view query result as an auditable capability in the sql query & execution domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-03` |
| `FR-04` | SQL Query & Execution | The system shall support view generated sql as an auditable capability in the sql query & execution domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-04` |
| `FR-05` | SQL Query & Execution | The system shall support rerun query as an auditable capability in the sql query & execution domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-05` |
| `FR-06` | SQL Query & Execution | The system shall support copy generated sql as an auditable capability in the sql query & execution domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-06` |
| `FR-07` | SQL Query & Execution | The system shall support cross-interface query equivalence as an auditable capability in the sql query & execution domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-07` |
| `FR-08` | SQL Query & Execution | The system shall support semantic query interpretation as an auditable capability in the sql query & execution domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-08` |
| `FR-09` | Context Management | The system shall support build context (full) as an auditable capability in the context management domain. | REST API, Web UI | PS-40, PS-70, PS-80 | `UC-09` |
| `FR-10` | Context Management | The system shall support rebuild context for table as an auditable capability in the context management domain. | REST API, Web UI | PS-40, PS-70, PS-80 | `UC-10` |
| `FR-11` | Context Management | The system shall support update context as an auditable capability in the context management domain. | REST API, Web UI | PS-40, PS-70, PS-80 | `UC-11` |
| `FR-12` | Context Management | The system shall support view context as an auditable capability in the context management domain. | REST API, Web UI | PS-40, PS-70, PS-80 | `UC-12` |
| `FR-13` | Context Management | The system shall support view full context as an auditable capability in the context management domain. | REST API, Web UI | PS-40, PS-70, PS-80 | `UC-13` |
| `FR-14` | Context Management | The system shall support validate context as an auditable capability in the context management domain. | REST API, Web UI | PS-40, PS-70, PS-80 | `UC-14` |
| `FR-15` | Context Management | The system shall support view context build status as an auditable capability in the context management domain. | REST API, Web UI | PS-40, PS-70, PS-80 | `UC-15` |
| `FR-16` | Context Management | The system shall support download context as an auditable capability in the context management domain. | REST API, Web UI | PS-40, PS-70, PS-80 | `UC-16` |
| `FR-17` | Context Management | The system shall support view tables as an auditable capability in the context management domain. | REST API, Web UI | PS-40, PS-70, PS-80 | `UC-17` |
| `FR-18` | Context Management | The system shall support context quality metrics as an auditable capability in the context management domain. | REST API, Web UI | PS-40, PS-70, PS-80 | `UC-18` |
| `FR-19` | Job Management | The system shall support view job status as an auditable capability in the job management domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-19` |
| `FR-20` | Job Management | The system shall support list jobs as an auditable capability in the job management domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-20` |
| `FR-21` | Job Management | The system shall support view job details as an auditable capability in the job management domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-21` |
| `FR-22` | Job Management | The system shall support delete job as an auditable capability in the job management domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-22` |
| `FR-23` | Job Management | The system shall support stop running job as an auditable capability in the job management domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-23` |
| `FR-24` | Job Management | The system shall support cross-interface job lifecycle as an auditable capability in the job management domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-24` |
| `FR-25` | Job Management | The system shall support cross-interface error contracts as an auditable capability in the job management domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-25` |
| `FR-26` | Job Management | The system shall support cross-interface formatting as an auditable capability in the job management domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-26` |
| `FR-27` | Job Management | The system shall support async wait=false job resolution as an auditable capability in the job management domain. | REST API, Web UI, MCP, A2A | PS-40, PS-70 | `UC-27` |
| `FR-28` | Authentication & Session | The system shall support web ui login as an auditable capability in the authentication & session domain. | REST API, Web UI, MCP, A2A | PS-20, PS-40 | `UC-28` |
| `FR-29` | Authentication & Session | The system shall support web ui logout as an auditable capability in the authentication & session domain. | REST API, Web UI, MCP, A2A | PS-20, PS-40 | `UC-29` |
| `FR-30` | Authentication & Session | The system shall support api key authentication as an auditable capability in the authentication & session domain. | REST API, Web UI, MCP, A2A | PS-20, PS-40 | `UC-30` |
| `FR-31` | Authentication & Session | The system shall support cross-interface security as an auditable capability in the authentication & session domain. | REST API, Web UI, MCP, A2A | PS-20, PS-40 | `UC-31` |
| `FR-32` | Authentication & Session | The system shall support cross-interface secret handling as an auditable capability in the authentication & session domain. | REST API, Web UI, MCP, A2A | PS-20, PS-40 | `UC-32` |
| `FR-33` | Authentication & Session | The system shall support web ui user management as an auditable capability in the authentication & session domain. | REST API, Web UI, MCP, A2A | PS-20, PS-40 | `UC-33` |
| `FR-34` | Configuration | The system shall support view configuration as an auditable capability in the configuration domain. | REST API, Web UI | PS-10, PS-90 | `UC-34` |
| `FR-35` | Configuration | The system shall support configuration chain integrity as an auditable capability in the configuration domain. | REST API, Web UI | PS-10, PS-90 | `UC-35` |
| `FR-36` | Configuration | The system shall support validate config at startup as an auditable capability in the configuration domain. | REST API, Web UI | PS-10, PS-90 | `UC-36` |
| `FR-37` | Configuration | The system shall support config rebuild trigger as an auditable capability in the configuration domain. | REST API, Web UI | PS-10, PS-90 | `UC-37` |
| `FR-38` | Configuration | The system shall support view feature flags as an auditable capability in the configuration domain. | REST API, Web UI | PS-10, PS-90 | `UC-38` |
| `FR-39` | Metadata Administration | The system shall support view table metadata as an auditable capability in the metadata administration domain. | REST API, Web UI | PS-40, PS-70 | `UC-39` |
| `FR-40` | Metadata Administration | The system shall support update table metadata as an auditable capability in the metadata administration domain. | REST API, Web UI | PS-40, PS-70 | `UC-40` |
| `FR-41` | Metadata Administration | The system shall support search tables as an auditable capability in the metadata administration domain. | REST API, Web UI | PS-40, PS-70 | `UC-41` |
| `FR-42` | Metadata Administration | The system shall support view sample data as an auditable capability in the metadata administration domain. | REST API, Web UI | PS-40, PS-70 | `UC-42` |
| `FR-43` | Metadata Administration | The system shall support view field descriptions as an auditable capability in the metadata administration domain. | REST API, Web UI | PS-40, PS-70 | `UC-43` |
| `FR-44` | Metadata Administration | The system shall support context admin coverage as an auditable capability in the metadata administration domain. | REST API, Web UI | PS-40, PS-70 | `UC-44` |
| `FR-45` | Observability & Monitoring | The system shall support view health status as an auditable capability in the observability & monitoring domain. | REST API, Web UI | PS-80, PS-90 | `UC-45` |
| `FR-46` | Observability & Monitoring | The system shall support view server status as an auditable capability in the observability & monitoring domain. | REST API, Web UI | PS-80, PS-90 | `UC-46` |
| `FR-47` | Observability & Monitoring | The system shall support view activity statistics as an auditable capability in the observability & monitoring domain. | REST API, Web UI | PS-80, PS-90 | `UC-47` |
| `FR-48` | Observability & Monitoring | The system shall support view logs as an auditable capability in the observability & monitoring domain. | REST API, Web UI | PS-80, PS-90 | `UC-48` |
| `FR-49` | Observability & Monitoring | The system shall support download logs as an auditable capability in the observability & monitoring domain. | REST API, Web UI | PS-80, PS-90 | `UC-49` |
| `FR-50` | Observability & Monitoring | The system shall support clear logs as an auditable capability in the observability & monitoring domain. | REST API, Web UI | PS-80, PS-90 | `UC-50` |
| `FR-51` | Observability & Monitoring | The system shall support api readiness contract as an auditable capability in the observability & monitoring domain. | REST API, Web UI | PS-80, PS-90 | `UC-51` |
| `FR-52` | Web UI Operations | The system shall support web ui dashboard as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-52` |
| `FR-53` | Web UI Operations | The system shall support web ui query panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-53` |
| `FR-54` | Web UI Operations | The system shall support web ui jobs panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-54` |
| `FR-55` | Web UI Operations | The system shall support web ui data context panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-55` |
| `FR-56` | Web UI Operations | The system shall support web ui configuration panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-56` |
| `FR-57` | Web UI Operations | The system shall support web ui authentication panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-57` |
| `FR-58` | Web UI Operations | The system shall support web ui activity panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-58` |
| `FR-59` | Web UI Operations | The system shall support web ui logs panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-59` |
| `FR-60` | Web UI Operations | The system shall support web ui tables panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-60` |
| `FR-61` | Web UI Operations | The system shall support web ui api document panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-61` |
| `FR-62` | Web UI Operations | The system shall support web ui mcp test panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-62` |
| `FR-63` | Web UI Operations | The system shall support web ui a2a test panel as an auditable capability in the web ui operations domain. | Web UI | PS-40, PS-70, PS-90 | `UC-63` |
| `FR-64` | MCP Protocol | The system shall support mcp `initialize` as an auditable capability in the mcp protocol domain. | MCP | PS-40, PS-70, PS-95 | `UC-64` |
| `FR-65` | MCP Protocol | The system shall support mcp tools list as an auditable capability in the mcp protocol domain. | MCP | PS-40, PS-70, PS-95 | `UC-65` |
| `FR-66` | MCP Protocol | The system shall support mcp tool call (query_database) as an auditable capability in the mcp protocol domain. | MCP | PS-40, PS-70, PS-95 | `UC-66` |
| `FR-67` | MCP Protocol | The system shall support mcp resources list/read as an auditable capability in the mcp protocol domain. | MCP | PS-40, PS-70, PS-95 | `UC-67` |
| `FR-68` | MCP Protocol | The system shall support mcp streamable http as an auditable capability in the mcp protocol domain. | MCP | PS-40, PS-70, PS-95 | `UC-68` |
| `FR-69` | MCP Protocol | The system shall support mcp http json-rpc as an auditable capability in the mcp protocol domain. | MCP | PS-40, PS-70, PS-95 | `UC-69` |
| `FR-70` | MCP Protocol | The system shall support mcp legacy sse as an auditable capability in the mcp protocol domain. | MCP | PS-40, PS-70, PS-95 | `UC-70` |
| `FR-71` | MCP Protocol | The system shall support mcp stdio mode as an auditable capability in the mcp protocol domain. | MCP | PS-40, PS-70, PS-95 | `UC-71` |
| `FR-72` | MCP Protocol | The system shall support mcp async wait=false as an auditable capability in the mcp protocol domain. | MCP | PS-40, PS-70, PS-95 | `UC-72` |
| `FR-73` | A2A Protocol | The system shall support a2a websocket connection as an auditable capability in the a2a protocol domain. | A2A | PS-40, PS-70 | `UC-73` |
| `FR-74` | A2A Protocol | The system shall support a2a query submission as an auditable capability in the a2a protocol domain. | A2A | PS-40, PS-70 | `UC-74` |
| `FR-75` | A2A Protocol | The system shall support a2a custom messages as an auditable capability in the a2a protocol domain. | A2A | PS-40, PS-70 | `UC-75` |
| `FR-76` | A2A Protocol | The system shall support a2a real-time updates as an auditable capability in the a2a protocol domain. | A2A | PS-40, PS-70 | `UC-76` |
| `FR-77` | System Operations | The system shall support start servers as an auditable capability in the system operations domain. | REST API, process control | PS-80, PS-90 | `UC-77` |
| `FR-78` | System Operations | The system shall support stop servers as an auditable capability in the system operations domain. | REST API, process control | PS-80, PS-90 | `UC-78` |
| `FR-79` | System Operations | The system shall support restart servers as an auditable capability in the system operations domain. | REST API, process control | PS-80, PS-90 | `UC-79` |
| `FR-80` | System Operations | The system shall support view server status as an auditable capability in the system operations domain. | REST API, process control | PS-80, PS-90 | `UC-80` |
| `FR-81` | System Operations | The system shall support docker fast-fail profile (10-table) as an auditable capability in the system operations domain. | REST API, process control | PS-80, PS-90 | `UC-81` |
| `FR-82` | System Operations | The system shall support docker full profile (48-table) as an auditable capability in the system operations domain. | REST API, process control | PS-80, PS-90 | `UC-82` |
| `FR-83` | System Operations | The system shall support llm model swap as an auditable capability in the system operations domain. | REST API, process control | PS-80, PS-90 | `UC-83` |
| `FR-84` | Multi-Language Support | The system shall support query in non-english language as an auditable capability in the multi-language support domain. | REST API, Web UI | PS-40, PS-70 | `UC-84` |
| `FR-85` | Multi-Language Support | The system shall support spanish discovery (prebuilt i18n) as an auditable capability in the multi-language support domain. | REST API, Web UI | PS-40, PS-70 | `UC-85` |
| `FR-86` | Multi-Language Support | The system shall support spanish legacy fallback as an auditable capability in the multi-language support domain. | REST API, Web UI | PS-40, PS-70 | `UC-86` |
| `FR-87` | Multi-Language Support | The system shall support multi-language context generation as an auditable capability in the multi-language support domain. | REST API, Web UI | PS-40, PS-70 | `UC-87` |

### 3.1 Domain Tool/Interface Catalogues

- REST API catalogue includes query, job lifecycle, context, metadata, logs, activity, config, and health endpoints (`start_api_server.py`).
- Web UI catalogue includes login/session, query panel, jobs panel, data context, status/activity, logs, admin users, and tables (`src/servers/web/web_server.py`).
- MCP stdio tool catalogue (6 tools) includes: `query_database`, `get_context`, `get_schema`, `list_tables`, `get_table_details`, `clear_history`.
- MCP streamable/SSE tool catalogue (19 tools) includes: `query_database`, `get_context`, `get_schema`, `list_tables`, `get_table_details`, `clear_history`, `admin_list_profiles`, `admin_create_profile`, `admin_update_profile`, `admin_delete_profile`, `admin_list_users`, `admin_create_user`, `admin_list_groups`, `admin_create_group`, `admin_update_group`, `admin_delete_group`, `admin_list_api_keys`, `admin_create_api_key`, `admin_revoke_api_key`.
- MCP resources catalogue (3 resources) includes: `schema://`, `context://`, `tables://`.
- A2A action catalogue includes: `query`, `get_context`, `get_status`, `list_tables`, `get_job`, `ping`.


### 3.2 MCP Mode Compliance Baseline (Chat-Client Contract)

The MCP interface shall remain compliant with the transport and lifecycle baseline required by `chat-client/docs/MCP_MODES_AND_COMPLIANCE.md`.

| Compliance Area | Requirement | Traces To |
|---|---|---|
| JSON-RPC envelope | Requests shall accept `jsonrpc`, `id`, `method`, and `params`, and return either `result` or structured `error`. | `FR-64` to `FR-72` |
| Initialisation flow | Servers shall support `initialize` and `notifications/initialized` with protocol compatibility (`2024-11-05`). | `FR-64`, `FR-71` |
| Tool listing | `tools/list` shall expose stable parseable tool metadata for clients. | `FR-65` |
| Tool execution | `tools/call` shall execute known tools and return explicit errors for invalid tool names/args. | `FR-66` |
| Session correctness | Stream/session transports shall avoid orphaned streams and support clean shutdown semantics. | `FR-68`, `FR-70`, `FR-71` |
| Async compatibility | `wait=false` shall return job references and support poll-to-completion via API status endpoints. | `FR-72`, `FR-27` |

#### Required MCP Transports

| Mode | Endpoint Shape | Behavioural Requirement | Traces To |
|---|---|---|---|
| `legacy_sse` | `GET /sse` + message POST path | Maintain request/response correlation via JSON-RPC `id`; emit structured errors over SSE. | `FR-70` |
| `http_jsonrpc` | `POST /messages` | Return synchronous JSON-RPC responses with explicit error payloads on invalid calls. | `FR-69` |
| `streamable_http` | `POST /mcp`, `DELETE /mcp` | Support session lifecycle and deterministic session termination behaviour. | `FR-68` |
| `stdio` | process stdio framing | Support initialise/lifecycle/tools and structured invalid-method errors. | `FR-71` |
| async `wait=false` | `tools/call` + API polling | Return `job_id`/`guid` and resolve status before timeout. | `FR-72` |

### 3.3 Interface-Specific Functional Contracts

#### REST API Contract

- All protected routes shall enforce API key authentication (`FR-30`, `FR-31`).
- Query submission shall support asynchronous and synchronous modes (`FR-01`, `FR-02`).
- Context administration shall expose rebuild, validation, and targeted repair operations (`FR-09` to `FR-18`).
- Operational endpoints shall expose health, readiness, activity, and logs (`FR-45` to `FR-51`).

#### Web UI Contract

- Web UI shall proxy backend API contracts rather than bypassing policy controls (`FR-52` to `FR-63`, `NFR-09`).
- Query, jobs, data-context, configuration, and diagnostics panels shall remain available under authenticated session workflows (`FR-53` to `FR-60`).
- MCP and A2A test panels shall remain available for operator diagnostics (`FR-62`, `FR-63`).

#### MCP Contract

- Tool catalogue shall include `query_database`, `get_context`, `get_schema`, `list_tables`, `get_table_details`, and `clear_history` (`FR-65`, `FR-66`).
- Resource catalogue shall include schema/context/table resources for machine consumption (`FR-67`).
- MCP behaviour shall be equivalent across supported transports for core tools (`FR-68` to `FR-72`, `NFR-07`).

#### A2A Contract

- A2A websocket endpoint shall support authenticated query/status/table/job actions (`FR-73`, `FR-74`, `FR-76`).
- A2A custom-message send/receive flow shall support structured payload echo semantics (`FR-75`).
- A2A responses shall preserve structured status fields (`success`/`error`) for client automation (`FR-73` to `FR-76`).

### 3.4 Config CRUD Coverage (CFG-01 through CFG-13)

| CFG ID | Capability | Interfaces | Traces To |
|---|---|---|---|
| `CFG-01` | Database profile create/list/get/update/delete shall be available to system admins. | REST API, Web UI, MCP | `FR-34`, `FR-56` |
| `CFG-02` | Database profiles shall support connection target, schema/table scope, read-only policy, timeout, row cap, and LLM override fields. | REST API, Web UI | `FR-34`, `FR-35`, `FR-38` |
| `CFG-03` | Profile responses shall redact stored connection secrets in operator-facing payloads. | REST API, Web UI, MCP | `FR-32`, `FR-34` |
| `CFG-04` | Profile CRUD shall emit auditable admin events and config-change notifications. | REST API, MCP, A2A | `FR-48`, `FR-76` |
| `CFG-05` | MCP shall expose admin config tools for profiles, users, groups, and API keys. | MCP | `FR-65`, `FR-66` |
| `CFG-06` | A2A shall broadcast config change events for profile/user/group/API-key mutations per **PS-72 §A2A-change-events** (canonical envelope `{type, topic, timestamp, payload}`; reference implementation `cloud_dog_api_kit.a2a.events` ≥0.11.0). | A2A | `FR-76`, `PS-72` |
| `CFG-07` | Web UI shall provide admin pages for profile, user, group, and API-key management. | Web UI | `FR-56`, `FR-57` |
| `CFG-08` | User CRUD shall be available to system admins, including password reset and enable/disable operations. | REST API, Web UI, MCP | `FR-33`, `FR-57` |
| `CFG-09` | Group CRUD shall be available to system admins, including member/admin membership management. | REST API, Web UI, MCP | `FR-33`, `FR-57` |
| `CFG-10` | API-key CRUD shall be available to system admins, including user assignment, group scope, expiry, and revocation. | REST API, Web UI, MCP | `FR-30`, `FR-33`, `FR-57` |
| `CFG-11` | Config CRUD reads and mutations shall remain consistent across API, MCP, A2A, and Web UI surfaces. | REST API, Web UI, MCP, A2A | `FR-31`, `FR-56`, `FR-65`, `FR-76` |
| `CFG-12` | All admin config mutations shall be captured in audit logging with request path and outcome metadata. | REST API, Web UI, MCP, A2A | `FR-48`, `FR-49` |
| `CFG-13` | Config CRUD shall enforce RBAC so only system admins can mutate or enumerate admin config resources. | REST API, Web UI, MCP, A2A | `FR-31`, `FR-57` |

### 3.4 Functional Traceability Notes

- UC-023 (stop running job) is implemented and covered through Web UI proxy and API-stop contracts (`FR-23`).
- UC-049 and UC-050 are implemented through `/logs` and `/logs/clear` API workflows (`FR-49`, `FR-50`).
- UC-075 is implemented through A2A custom-message roundtrip support and integration coverage (`FR-75`).
- UC-078 and UC-079 are implemented through `server_control.sh` stop/restart lifecycle controls (`FR-78`, `FR-79`).


## 4. Non-Functional Requirements (NFR-01 through NFR-22)

| NFR ID | Requirement | Standards |
|---|---|---|
| `NFR-01` | Configuration precedence shall remain `os.environ -> --env file(s) -> config.yaml -> defaults.yaml`. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-02` | All test and runtime operations shall require explicit env-profile usage via `--env` where applicable. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-03` | No production secrets shall be hardcoded in source, tests, or documentation. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-04` | `/health` shall distinguish process availability from query readiness: `service_status=up` whenever the API is listening, `ready=false` while startup/context work is incomplete, `ready=true` when the query service is operational, and `status=error` may coexist with `service_status=up` when startup context work failed but diagnostics remain served. `context_progress` shall report real progress values and shall not be zeroed when readiness flips. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-05` | LLM interaction shall use the shared LLM service boundary for observability and timeout control. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-06` | Interface contracts shall remain equivalent across API/Web/MCP/A2A for shared operations. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-07` | MCP transports shall include `legacy_sse`, `http_jsonrpc`, `streamable_http`, and `stdio`. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-08` | MCP async wait=false flow shall return job references compatible with API polling flows. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-09` | Web UI shall proxy API contracts rather than bypassing backend policy checks. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-10` | Administrative operations shall enforce authentication and relevant authorisation constraints. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-11` | Logs shall be available for operational diagnostics through documented endpoints. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-12` | System lifecycle controls shall be executable through project control scripts. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-13` | Documentation shall remain traceable to tests and implementation modules. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-14` | Release-candidate claims shall include context validation status with zero errors and zero warnings. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-15` | Docker and local runtime modes shall preserve equivalent endpoint contracts. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-16` | Multi-language capabilities shall remain configuration-driven and testable. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-17` | Test suite organisation shall preserve UT/ST/IT/AT tier boundaries and naming conventions. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |

Implementation note for `NFR-01`:
- Active precedence handling is provided by the `cloud_dog_config` adapter in `src/config/config_manager.py`.
- Env-file resolution must remain explicit and deterministic; `LOCAL_DOCKER_SOURCE_ENV` support is handled in `src/utils/env_loader.py` without process-env mutation.
| `NFR-18` | Compliance evidence shall be retained in `working/` audit artefacts and updated docs. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-19` | Audit trail logging shall persist append-only JSONL records for query, context-change, and admin operations. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-20` | Audit events shall include actor identity, action, outcome, and timestamp fields. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-21` | Audit logs shall avoid plaintext secret values in details payloads. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |
| `NFR-22` | Quality-tier checks shall enforce public-doc secret hygiene and path-traversal guard patterns. | PS-10, PS-20, PS-40, PS-70, PS-80, PS-90, PS-95 |

### 4.1 Traceable NF aliases for pytest bindings

The service retains the historical `NFR-NN` rows above. The `NF-NNN` aliases below exist only so `@pytest.mark.req(...)` bindings can use the PS-REQ-TEST-TRACE canonical `FR|CS|NF-NNN` identifier pattern.

| ID | Maps to | Requirement | Primary active suites |
|---|---|---|---|
| `NF-001` | `NFR-01` | Configuration precedence remains deterministic and explicit. | `tests/unit/UT1.1_ConfigTests/` |
| `NF-003` | `NFR-03`, `NFR-10`, `NFR-21` | Secrets, authentication, authorisation, and secret-redaction controls remain enforced. | `tests/quality/QT1.1_SecurityAndCompliance/`, `tests/quality/QT_COMPLIANCE/` |
| `NF-013` | `NFR-13`, `NFR-17`, `NFR-18` | Documentation, traceability, tier organisation, and evidence retention remain governed. | `tests/quality/QT0.1_RepoHygiene/`, `tests/quality/QT_COMPLIANCE/` |
| `NF-015` | `NFR-15` | Docker and local runtime modes preserve equivalent endpoint contracts. | `tests/system/ST1.7_DockerProfileParity/` |
| `NF-019` | `NFR-19`, `NFR-20`, `NFR-21` | Audit logging persists structured, redacted, actor/outcome-bearing records. | `tests/quality/QT_LoggingCompliance/` |

## 5. Acceptance Criteria

1. All 87 audited use cases have formal UC and FR identifiers in this document.
2. Test artefacts in `docs/TESTS.md` include trace links to FR identifiers.
3. MCP modes compliance includes HTTP and stdio contracts and async wait=false behaviour.
4. Context validation release criterion remains `PASSED` with `errors=0` and `warnings=0`.
5. API, Web, MCP, and A2A interfaces remain documented and cross-referenced.
6. Duplicate test IDs are removed from test directory inventory.
7. Missing audited test gaps are addressed by explicit new QT/ST/IT/AT suites.
8. Fail-fast protocol is followed for tiered test execution and reporting.
9. MCP lifecycle compliance includes initialise, tools/list, tools/call, invalid-method error path, and wait=false resolution.
10. Audit trail JSONL events are produced for query, context-change, and admin operations.


### 5.1 Acceptance Evidence Matrix

| Evidence Gate | Required Evidence | Trace |
|---|---|---|
| Query contract | API and cross-interface tests show deterministic status/error contracts. | `FR-01` to `FR-27` |
| Context quality | `/context/validate` shows `PASSED` with zero errors and warnings for release. | `FR-09` to `FR-18`, `NFR-04` |
| Auth boundary | Protected operations reject missing/invalid credentials and permit valid admin keys. | `FR-28` to `FR-33`, `NFR-10` |
| MCP modes | IT compliance tests pass for `legacy_sse`, `http_jsonrpc`, `streamable_http`, `stdio`, and async wait=false. | `FR-64` to `FR-72`, `NFR-07` |
| A2A contract | A2A query/status/custom-message actions return structured response payloads. | `FR-73` to `FR-76` |
| Lifecycle controls | Stop/restart controls verified with graceful-stop and restart-state tests. | `FR-78`, `FR-79` |
| Audit logging | JSONL audit events emitted for query/context/admin writes with actor/outcome fields. | `NFR-19`, `NFR-20` |

### 5.2 Release Candidate Gate

A release candidate claim is valid only when all of the following are true:

1. QT, UT, ST, IT, and AT runs are executed in order with recorded real counts.
2. No duplicate test IDs remain in the active test inventory.
3. MCP mode compliance tests pass for all required transports.
4. Context validation evidence shows `errors=0` and `warnings=0`.
5. Audit log creation is verified in runtime/system tests.
6. Documentation (`README`, `REQUIREMENTS`, `ARCHITECTURE`, `TESTS`) is synchronised.


## 6. Database Abstraction Requirements (R-DB-01 through R-DB-10)

| ID | Requirement |
|---|---|
| `R-DB-01` | All business-path SQL execution shall route through database service boundaries, not ad-hoc direct calls. |
| `R-DB-02` | Database connection URIs shall be configuration-driven and environment-specific. |
| `R-DB-03` | Context builder table and field analysis shall consume schema metadata via managed DB access layers. |
| `R-DB-04` | Job/query persistence state shall use configured server DB backends without hardcoded connection settings. |
| `R-DB-05` | Database metadata augmentation shall be optional and explicitly configured. |
| `R-DB-06` | Table include/exclude controls shall remain configuration-driven and testable. |
| `R-DB-07` | Analysis timeouts and scan limits shall remain configuration-driven safety controls. |
| `R-DB-08` | Database-related admin operations shall be exposed through authenticated API endpoints. |
| `R-DB-09` | Database-agnostic operation shall be maintained across supported engines (SQLite/MySQL/PostgreSQL). |
| `R-DB-10` | Database changes and context rebuild triggers shall remain observable through API status endpoints. |

## 7. Out of Scope

- Terraform/Vault infrastructure mutation.
- Changes to other repositories or cross-project deployment automation.
- Replacing current UI architecture with monorepo-UI in this remediation pass.
- Introducing new product capabilities not already implemented in this repository.

## 8. Cache Requirements (CACHE-01 through CACHE-12)

| ID | Requirement |
|---|---|
| `CACHE-01` | Tool calls with LLM or external components SHALL be cacheable. |
| `CACHE-02` | Cache key SHALL include input query/parameters, active context hash, LLM model/settings, and prompt template hash. |
| `CACHE-03` | Cache entries SHALL expire after a configurable TTL with a default of 1 hour. |
| `CACHE-04` | Cache SHALL auto-invalidate when context is rebuilt through `/context/rebuild_system_context`. |
| `CACHE-05` | Cache SHALL auto-invalidate when LLM settings change, including model and temperature. |
| `CACHE-06` | Cache SHALL auto-invalidate when prompt templates change. |
| `CACHE-07` | Cache size SHALL be configurable, including max entries and max memory limits. |
| `CACHE-08` | Cache SHALL support enable/disable via configuration without restart. |
| `CACHE-09` | Cache hits and misses SHALL be logged with correlation IDs. |
| `CACHE-10` | Cache SHALL support manual flush via API using `POST /cache/flush`. |
| `CACHE-11` | Cache backend SHALL be provided through the platform cache package, with in-memory (default) and Redis/Valkey backends supported by configuration. |
| `CACHE-12` | Cache SHALL be transparent to callers so response handling does not depend on whether the result was cached. |

## W28A-883 PS-78 Cross-Platform File Handling Addendum

### Verified current state

- No standard service file lifecycle API was found in `src/` for `/files/upload`, `/files`, or `/files/{id}/download`.
- No dedicated MCP `file_upload` or `file_download` contract was found; current binary handling is limited to JSON/binary envelopes and downloaded query/result exports.
- No file-upload WebUI surface was found in the SQL Agent app.

### Required additions to satisfy PS-78

- Add a `cloud_dog_storage`-backed file lifecycle module with `/files/upload`, `/files/upload_base64`, `/files`, `/files/{id}`, `DELETE /files/{id}`, and `/files/{id}/download`.
- Add MCP `file_upload` and `file_download` tools using base64 payloads.
- Add A2A file transfer payload support for SQL task inputs and outputs.
- Add WebUI file upload/download/browse surfaces for query artifacts and operator-provided documents.
- Add chat/file attachment support for conversational SQL workflows that consume or return files.

### Required PS-78 test plan

- API: multipart upload, base64 upload, list, download, delete.
- MCP: base64 upload/download and URI-source intake.
- A2A: file-bearing task payloads across agents.
- WebUI: upload control, file browser, download, delete.
- Chat: attach file to a SQL request and download generated file artifacts.

---

## W28A-888 Extended Requirements (Sections a-m)

Added: 2026-04-10 — Phase 1 gap analysis. Status: EXISTING items verified against codebase; NEW items pending implementation.

### FR-88 (NEW) — CSV Download of Query Results
Section: c. Users can download query results as CSV from the Results panel and Jobs detail dialog.

### FR-89 (NEW) — ASCII Table Download of Query Results
Section: c. Users can download query results as formatted ASCII table from the Results panel.

### FR-90 (NEW) — Download Formats from Jobs Page
Section: c. The Jobs detail dialog offers JSON, CSV, and ASCII download buttons for completed job results.

### FR-91 (NEW) — WebUI Single Table Context Rebuild
Section: e. The Context page offers a per-table "Rebuild" action that triggers `POST /context/rebuild/{table_name}` and refreshes the view.

### FR-92 (NEW) — WebUI Context Gap Fill
Section: e. The Context page detects tables with missing/incomplete context and offers a "Fill Gaps" action that rebuilds only incomplete tables.

### FR-93 (NEW) — WebUI Context Validation Drill-Down
Section: e. The Context page validation section supports per-table and per-field drill-down showing specific validation results.

### FR-94 (NEW) — Rendered system_context.md Viewer
Section: f. A dedicated panel (within Context page or separate route) renders `system_context.md` as formatted markdown.

### FR-95 (NEW) — Regenerate System Context Action
Section: f. A "Regenerate" button triggers rebuild of `system_context.md` from current context data.

### FR-96 (NEW) — Per-Table Metadata Editing
Section: g. A metadata editing page allows modification of table descriptions, field descriptions, and keywords per table.

### FR-97 (NEW) — Global Metadata Editor
Section: g. A database-level metadata editor for global descriptions, connection notes, and domain documentation.

### FR-98 (NEW) — Field-Level Schema Detail
Section: h. The Tables browser shows per-field detail: data type, nullable, foreign keys, indexes, constraints.

### FR-99 (NEW) — Sample Data Preview
Section: h. The Tables browser offers a "Preview" action showing 5 sample rows from each table.

### FR-100 (NEW) — Dedicated i18n Management Page
Section: i. A dedicated page listing all supported languages with build status, coverage metrics, and actions.

### FR-101 (NEW) — Language Build Action
Section: i. A "Build" button triggers LLM-driven term generation for a selected language.

### FR-102 (NEW) — Language Removal Action
Section: i. A "Remove" button deletes cached terms for a selected language.

### FR-103 (NEW) — Translation Coverage Metrics
Section: i. Per-language coverage percentage (tables covered / total tables) displayed in the i18n management page.

### FR-104 (NEW) — 10-Table Context Scale Test
Section: l. A two-phase scale test: Phase 1 builds context for 10 tables, validates quality, measures build time.

### FR-105 (NEW) — 48-Table Context Scale Test
Section: l. Phase 2 extends to 48 tables (full production dataset), validates quality, measures build time.

### FR-106 (NEW) — Query Event Correlation in Logs
Section: m. The log viewer can filter by query correlation ID to show the complete lifecycle of a single query.

### FR-107 (NEW) — Context Rebuild Event Correlation
Section: m. The log viewer can filter by context rebuild correlation ID to show build/enhance/validate events.

## W28E-1806A Stream-A Observation Mapping

This section records the 2026-06-18 REQ/UC/TESTS-DESIGN disposition for the sqlagent operator notes and E2E list. It does not claim implementation delivery; it binds each observed need to an existing or already-planned requirement family and to the test-design catalogue in `docs/TESTS.md`.

| Observation ID | Requirement binding | Use-case binding | Source note | Disposition |
|---|---|---|---|---|
| `W28E-1806A-REQ-001` | `FR-01`, `FR-19`, `FR-27` | `UC-01`, `UC-19`, `UC-27` | Async query jobs shall expose lifecycle, details, and bounded completion waits up to 480s. | Covered by existing query/job requirements; AT/ST design rows added. |
| `W28E-1806A-REQ-002` | `FR-02`, `FR-23`, `FR-25` | `UC-02`, `UC-23`, `UC-25` | Sync query mode shall display timeout/error state and support cancellation where applicable. | Covered by existing sync query/job control requirements; AT design row added. |
| `W28E-1806A-REQ-003` | `FR-03`, `FR-88`, `FR-89`, `FR-90` | `UC-03`, `UC-21` | Query/job results shall offer JSON, ASCII, CSV, and large-result export/download paths. | Covered by W28A-888 result-export requirements; AT design row added. |
| `W28E-1806A-REQ-004` | `FR-09` to `FR-18`, `FR-91`, `FR-92`, `FR-93` | `UC-09` to `UC-18` | Context viewer and lifecycle shall be structured, drillable, rebuildable, gap-fillable, and scalable. | Covered by context requirements and W28A-888 context page additions; IT/ST/AT design rows added. |
| `W28E-1806A-REQ-005` | `FR-94`, `FR-95` | `UC-12`, `UC-15` | `system_context` shall be rendered as markdown and support regeneration without exposing raw field-name dumps as the primary user view. | Covered by W28A-888 system-context requirements; AT design row added. |
| `W28E-1806A-REQ-006` | `FR-39` to `FR-44`, `FR-96`, `FR-97` | `UC-39` to `UC-44` | Metadata shall be visible, editable, validated, and used by context/query flows, including missing-zero treatment. | Covered by metadata requirements; IT/AT design rows added. |
| `W28E-1806A-REQ-007` | `FR-17`, `FR-60`, `FR-98`, `FR-99` | `UC-17`, `UC-60` | Tables browser shall list all tables with field detail, sample rows, actions, and RBAC-sensitive visibility. | Covered by tables and metadata requirements; AT design row added. |
| `W28E-1806A-REQ-008` | `FR-84` to `FR-87`, `FR-100` to `FR-103` | `UC-84` to `UC-87` | i18n lifecycle shall expose build/status/removal and support non-English query flows. | Covered by i18n requirements; IT/AT design row added. |
| `W28E-1806A-REQ-009` | `FR-34` to `FR-38`, `FR-56`, `CFG-01` to `CFG-13` | `UC-34` to `UC-38`, `UC-56` | Settings/config pages shall expose structured, masked connection profiles and JSON query widgets. | Covered by configuration requirements; AT/IT design row added. |
| `W28E-1806A-REQ-010` | `FR-45` to `FR-51`, `FR-52` | `UC-45` to `UC-52` | Dashboard shall expose live health, metrics, quick actions, recent activity, and audit status. | Covered by observability/dashboard requirements; AT design row added. |
| `W28E-1806A-REQ-011` | `FR-61`, `FR-63`, `FR-73` to `FR-76` | `UC-61`, `UC-63`, `UC-73` to `UC-76` | API docs shall render Swagger/OpenAPI and A2A docs shall be complete from the UI. | Covered by API/A2A documentation surfaces; AT/IT design row added. |
| `W28E-1806A-REQ-012` | `FR-62`, `FR-64` to `FR-72` | `UC-62`, `UC-64` to `UC-72` | MCP console shall show tool inventory, structured history, smart JSON rendering, health, and stable layout. | Covered by MCP and WebUI MCP panel requirements; IT/AT design row added. |
| `W28E-1806A-REQ-013` | `FR-57`, `FR-28` to `FR-33` | `UC-28` to `UC-33`, `UC-57` | About/profile/session surfaces shall show accurate product, version, URL, and user data under RBAC. | Covered by auth/profile WebUI requirements; AT design row added. |
| `W28E-1806A-REQ-014` | `CACHE-01` to `CACHE-12`, `NF-013` | `UC-01`, `UC-09`, `UC-66` | Tool calls with LLM/external work shall use a configurable platform cache with context/model/prompt invalidation. | Covered by cache requirements and platform package governance; IT/QT design row added. |
| `W28E-1806A-REQ-015` | `FR-104`, `FR-105`, `NFR-14` | `UC-81`, `UC-82`, `UC-83` | Context generation shall be validated at 10-table and 48-table scale with quality and duration evidence. | Covered by scale-test requirements; ST/IT design row added. |
| `W28E-1806A-REQ-016` | `NFR-19`, `NFR-20`, `NFR-21`, `FR-106`, `FR-107` | `UC-48`, `UC-49`, `UC-50` | Audit/log verification shall prove correlation, redaction, completeness, and absence of missing/rogue entries. | Covered by audit/log requirements and NF alias `NF-019`; QT/AT design rows added. |

## PS-40 / W28A-619 Logging and Audit Requirements

The service MUST use `cloud_dog_logging` as the only application and audit logging implementation. Raw stdlib logging setup, direct `logging.getLogger()` calls, bespoke audit emitters, and print-based operational logging are not compliant except inside the platform logging package itself.

Every auditable event MUST emit a PS-40/NIST AU-3 audit record with: `event_type`, `action`, `timestamp`, `service`, `component`, `service_instance`, `environment`, `source_host`, `source_process`, `source_application`, `source_address` where available, `destination_address` where available, `outcome`, actor identity including user/service/system plus account/process/device identifiers where available, `target`, `process_id`, `affected_files` where relevant, `correlation_id`, `trace_id`, and `request_id`.

Auditable events MUST include authentication and authorisation decisions, user/group/API-key/RBAC changes, query/context/table/schema/job/settings operations, MCP/A2A/API calls, job lifecycle changes, configuration changes, data access and mutation, denials, failures, and privileged operations. Secrets MUST be redacted before persistence. Tests MUST cover schema fields, event coverage, redaction, append-only audit persistence, retention/integrity, and WebUI observability rendering/filtering.

## 5. Cyber Security & Negative Flows

Mandatory schema per PS-REQ-TEST-TRACE v1.0 §3.4. Every project covers anon-denied, wrong-role-denied, missing-param-error per declared surface. The CS rows below are platform-baseline; project-specific extensions append in §5.1.

| ID | Threat / negative scenario | Surface | Role(s) attempted | Expected | Tests |
|---|---|---|---|---|---|
| `CS-001` | Anon attempts data read | `api`, `mcp`, `a2a`, `webui` | `anon` | `401` | (to be bound in Instruction 4 by operator) |
| `CS-002` | read-only attempts write | `api`, `mcp` | `read-only` | `403` | (to be bound in Instruction 4 by operator) |
| `CS-003` | Missing required param | `api` | `admin` | `422` | (to be bound in Instruction 4 by operator) |
| `CS-004` | Wrong-role privileged op | `mcp` | `read-write` | `403` | (to be bound in Instruction 4 by operator) |


<!-- W28C-1710b design-delta additions (2026-06-14T18:01:23Z); SHA chain in working/W28C-1710b/KNOWLEDGE-PRESERVATION-DELTA.md -->

## PS-REQ-TEST-TRACE schema completion (W28C-1710b)

Per the binding contract (`docs/standards/PS-REQ-TEST-TRACE.md` §2 + §3), every FR-NNN row in this file declares the following schema (default values; operator amends per row in W28C-1711):

```yaml
surface: ['api', 'mcp', 'a2a', 'webui']  # programme default for sql-agent-mcp-server
priority: must  # default; operator amends per FR
since: 2026-06-14  # carried forward unless older anchor known
last-verified: 2026-06-14
tests: []  # populated by W28C-1711 binding
crud: N/A  # default; operator amends per FR
```

## Baseline CS-NNN rows (PS-REQ-TEST-TRACE §3.4 — added by W28C-1710b)

Every project MUST have CS-NNN rows for `anon-denied`, `wrong-role-denied`, `missing-param-error` per surface. Programme baseline:

| CS-NNN | Scenario | Surface | Expected | Roles |
|---|---|---|---|---|
| `CS-005` | anon-denied | `api` | `401` | `anon` |
| `CS-006` | anon-denied | `mcp` | `401` | `anon` |
| `CS-007` | anon-denied | `a2a` | `401` | `anon` |
| `CS-008` | anon-denied | `webui` | `401` | `anon` |
| `CS-009` | wrong-role-denied | `api` | `403` | `read-only` |
| `CS-010` | wrong-role-denied | `mcp` | `403` | `read-only` |
| `CS-011` | wrong-role-denied | `a2a` | `403` | `read-only` |
| `CS-012` | wrong-role-denied | `webui` | `403` | `read-only` |
| `CS-013` | missing-param-error | `api` | `422` | `*` |
| `CS-014` | missing-param-error | `mcp` | `422` | `*` |
| `CS-015` | missing-param-error | `a2a` | `422` | `*` |
| `CS-016` | missing-param-error | `webui` | `422` | `*` |

_These CS-NNN rows are pending W28C-1711 test binding. Each row binds to one or more `@pytest.mark.negative` tests with explicit expected denial code._


<!-- W28C-1711-R3 forensic: canonical FR-NNN rows derived from legacy R-NNN/FR1.NN test bindings (2026-06-15T15:21:28Z) -->

## Functional Requirements (W28C-1711-R3 canonical-FR expansion)

Per PS-REQ-TEST-TRACE §2: every test req() must reference a backtick-wrapped FR/CS/NF-NNN row. This section adds canonical FR-NNN rows derived from existing legacy R-NNN / FR1.NN bindings + ADD-REQ probe-test functional capabilities. Test bindings rewritten to use these canonical FR-NNN IDs.

| ID | Source (legacy) | Test count | Surface (inferred) | Priority | Description |
|---|---|---:|---|---|---|
| `FR-088` | FR-1.22 | 7 | `mcp` | `should` | Functional capability covered by legacy binding `FR-1.22` (W28C-1711-R3 derivation; see new-or-updated-tests.tsv for test list) |
| `FR-089` | FR-1.29 | 1 | `internal` | `should` | Functional capability covered by legacy binding `FR-1.29` (W28C-1711-R3 derivation; see new-or-updated-tests.tsv for test list) |
| `FR-090` | FR-1.34 | 65 | `internal` | `should` | Functional capability covered by legacy binding `FR-1.34` (W28C-1711-R3 derivation; see new-or-updated-tests.tsv for test list) |
| `FR-091` | FR-1.41 | 6 | `internal` | `should` | Functional capability covered by legacy binding `FR-1.41` (W28C-1711-R3 derivation; see new-or-updated-tests.tsv for test list) |
| `FR-092` | FR-2.2 | 8 | `internal` | `should` | Functional capability covered by legacy binding `FR-2.2` (W28C-1711-R3 derivation; see new-or-updated-tests.tsv for test list) |
| `FR-093` | R2 | 8 | `internal` | `should` | Functional capability covered by legacy binding `R2` (W28C-1711-R3 derivation; see new-or-updated-tests.tsv for test list) |
| `FR-094` | R2.15 | 1 | `internal` | `should` | Functional capability covered by legacy binding `R2.15` (W28C-1711-R3 derivation; see new-or-updated-tests.tsv for test list) |
| `FR-095` | R5 | 4 | `internal` | `should` | Functional capability covered by legacy binding `R5` (W28C-1711-R3 derivation; see new-or-updated-tests.tsv for test list) |


<!-- W28C-1711-R3 forensic: ADD-REQ FR rows derived from probe-test clusters (2026-06-15T15:21:28Z) -->

## Functional Requirements (W28C-1711-R3 ADD-REQ derivation)

Per W28C-1711 spec rule: ADD-REQ — create the requirement and bind the test. This section adds FR-NNN rows derived from functional probe-test clusters that had no matching FR in REQUIREMENTS.md. Each row's description is derived from the cluster's test names.

| ID | Cluster | Test count | Surface (inferred) | Priority | Description |
|---|---|---:|---|---|---|
| `FR-096` | unit | 51 | `a2a,mcp` | `should` | Unit (W28C-1711-R3 ADD-REQ cluster derivation) |
| `FR-097` | application | 20 | `a2a,mcp,webui` | `should` | Application (W28C-1711-R3 ADD-REQ cluster derivation) |
| `FR-098` | system | 23 | `a2a,mcp` | `should` | System (W28C-1711-R3 ADD-REQ cluster derivation) |
| `FR-099` | smoke | 1 | `internal` | `should` | Smoke (W28C-1711-R3 ADD-REQ cluster derivation) |
| `FR-100` | integration | 32 | `a2a,api` | `should` | Integration (W28C-1711-R3 ADD-REQ cluster derivation) |
