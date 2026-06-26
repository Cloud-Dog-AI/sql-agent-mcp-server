---
template-id: T-RUC
template-version: 1.1
applies-to: docs/ROLES-AND-USECASES.md
registry: service
required: must-have
when-applicable: ""
template-last-updated: 2026-06-12
template-owner: platform-standards
extends-version: 1.0
extends-via: PS-REQ-TEST-TRACE v1.0

project: sql-agent-mcp-server
doc-last-updated: 2026-06-18
doc-git-commit: a57be375b100c71f052244ff6dabb2cd7c6eef9f
doc-git-branch: main
doc-source-shas: []
doc-age-policy: indefinite
doc-conformance-stamp: 2026-06-18T00:00:00Z
req-trace-version: 1.0
---

# sql-agent-mcp-server - Roles And Use Cases

## 1. Role Catalogue

| Role | Scope | Source | Permissions | Reconciliation |
|---|---|---|---|---|
| `admin` | central | PS-83; `cloud_dog_idam.rbac.role_catalog`; `src/auth/web_flat_roles.py` | `*` | AGREE. SQL flat-login admin maps to canonical admin. |
| `group-admin` | central | PS-83; W28A-741 | `user` baseline plus `idam.groups.*` and `idam.rbac.*` scoped by guard/resource binding | AVAILABLE from platform; SQL group admin is represented by local `user_groups.is_admin` plus RBACBinding owner scope. |
| `user` | central | PS-83 | WebUI/MCP/A2A/API-docs access, own API keys, config read, logs read, profiles read | AVAILABLE from platform baseline; SQL currently keeps `read-only` and `read-write` business roles for W28A-733 flat login. |
| `restricted` | central | PS-83 | none unless explicitly bound | AVAILABLE from platform; W28A-748 cascade tests use no flat role to prove default deny. |
| `job-control` | central grant | PS-83 | `jobs.read`, `jobs.control` | Maps to SQL `job.dispatch`/job operation surfaces when assigned with a principal role. |
| `audit-log` | central grant | PS-83 | `logs.read.all`, `idam.audit.read` | Maps to SQL logs/audit surfaces; non-admin config/profile secrets remain masked. |
| `read-write` | sql-agent business | W28A-733; `src/auth/web_flat_roles.py` | `user` baseline plus `sql.read`, `context.read`, `sql.write`, `job.dispatch` | SERVICE EXTENSION. Reconciles older `user`/`developer`/`data_steward` names to a writable SQL analyst. |
| `read-only` | sql-agent business | W28A-733; `src/auth/web_flat_roles.py` | `user` baseline plus `sql.read`, `context.read` | SERVICE EXTENSION. Reconciles older `analyst`/`auditor` names to read-only SQL access. |
| `service` | sql-agent business | API key auth | API-key groups plus assigned flat role | SERVICE EXTENSION. Used by MCP/A2A/API callers; no WebUI session. |
| `profile-scoped` | sql-agent business binding | W28A-748; `src/auth/resource_bindings.py` | RBACBinding grants on `database_profile`, `context`, or `job` resources | PORTED IN THIS LANE. Group membership composes with RBACBinding for cascade. |

## 2. Entities

| Entity | Family | Storage | Notes |
|---|---|---|---|
| User | identity | `users` | Local auth user, password/session subject, group member. |
| Group | identity | `groups` | Local group and flat-role carrier. |
| GroupMember | identity | `user_groups` | `user_id` to `group_id`; `is_admin` marks group-admin scope. |
| ApiKey | identity | `api_keys`, `api_key_groups` | Service/API principal, group-scoped. |
| Role | identity | `roles`, `permissions`, `role_permissions` | Shared `cloud_dog_idam` role store. |
| RBACBinding | identity-domain join | `rbac_bindings` | Shared `cloud_dog_idam` binding table now created in the service DB. |
| DatabaseProfile | domain | `db_profiles` | SQL resource target; W28A-748 resource type `database_profile`. |
| Context | domain | cache/context store | Context read/build/validate resource; W28A-748 resource type `context`. |
| QueryJob | domain | jobs DB | Async query/job lifecycle; W28A-748 resource type `job`. |
| TableMetadata | domain | target DB + context cache | Table/schema metadata exposed by API/MCP/WebUI. |
| AuditEvent | observability | audit JSONL/logs | Query/context/admin events. |

Cascade primitive:

`User U --user_groups--> Group G --rbac_bindings(group:G, database_profile:P, sql.read)--> DatabaseProfile P`

No per-service foreign key was added to `db_profiles`. The binding row is the identity-domain join.

## 3. Traceability Matrix

| Req | Entity/action | Use case from REQUIREMENTS.md | Role | Surfaces | Tests |
|---|---|---|---|---|---|
| `FR-01` / `UC-01` | Query / create async job | Submit Natural Language Query (Async) | `read-write`, `service` | API, WebUI, MCP, A2A | existing AT query suites; `T3-SQL-QUERY` |
| `FR-02` / `UC-02` | Query / execute sync | Submit Natural Language Query (Sync) | `read-write`, `service` | API, WebUI, MCP, A2A | existing AT query suites; `T3-SQL-QUERY` |
| `FR-03` / `UC-03` | Query result / read | View Query Result | `read-only`, `read-write`, `service` | API, WebUI, MCP, A2A | `T0-SQL-HEALTH`, existing job/result tests |
| `FR-04` / `UC-04` | SQL text / read | View Generated SQL | `read-only`, `read-write` | API, WebUI | existing WebUI/application tests |
| `FR-05` / `UC-05` | Query / rerun | Rerun Query | `read-write` | WebUI, MCP | existing query/history tests |
| `FR-06` / `UC-06` | SQL text / copy | Copy Generated SQL | `read-only`, `read-write` | WebUI, A2A | existing WebUI/A2A tests |
| `FR-07` / `UC-07` | Query / compare | Cross-Interface Query Equivalence | `read-write`, `service` | API, WebUI, MCP, A2A | existing cross-interface tests |
| `FR-08` / `UC-08` | Query / interpret | Semantic Query Interpretation | `read-write` | API, WebUI, MCP, A2A | existing AT semantic suites |
| `FR-09` to `FR-18` / `UC-09` to `UC-18` | Context / build, update, validate, read | Build Context (Full); Rebuild Context for Table; Update Context; View Context; View Full Context; Validate Context; View Context Build Status; Download Context; View Tables; Context Quality Metrics | `admin` for write; `read-only` for read | API, WebUI, MCP, A2A read events | existing context suites; `T2-SQL-RBAC` |
| `FR-19` to `FR-27` / `UC-19` to `UC-27` | Job / lifecycle | View Job Status; List Jobs; View Job Details; Delete Job; Stop Running Job; Cross-Interface Job Lifecycle; Cross-Interface Error Contracts; Cross-Interface Formatting; Async Wait=False Job Resolution | `read-only`, `read-write`, `job-control`, `admin` | API, WebUI, MCP, A2A | existing job suites; `T2-SQL-RBAC` |
| `FR-28` to `FR-33` / `UC-28` to `UC-33` | Auth/session/users/API keys | Web UI Login; Web UI Logout; API Key Authentication; Cross-Interface Security; Cross-Interface Secret Handling; Web UI User Management | `admin`, `user`, `restricted`, `service` | API, WebUI, MCP, A2A | `UT1.131`, `UT1.132`, W28A-733 flat-role tests |
| `FR-34` to `FR-38` / `UC-34` to `UC-38` | Config/profile / read-write | View Configuration; Configuration Chain Integrity; Validate Config at Startup; Config Rebuild Trigger; View Feature Flags | `admin` write; `read-only` masked read | API, WebUI, MCP | existing config CRUD tests |
| `FR-39` to `FR-44` / `UC-39` to `UC-44` | Metadata / read-update-search | View Table Metadata; Update Table Metadata; Search Tables; View Sample Data; View Field Descriptions; Context Admin Coverage | `read-only` read; `read-write` update | API, WebUI, MCP, A2A | existing metadata/context tests |
| `FR-45` to `FR-51` / `UC-45` to `UC-51` | Observability / read-clear | View Health Status; View Server Status; View Activity Statistics; View Logs; Download Logs; Clear Logs; API Readiness Contract | public health; `audit-log`/`admin` logs | API, WebUI | existing health/log tests |
| `FR-52` to `FR-63` / `UC-52` to `UC-63` | WebUI pages/actions | Web UI Dashboard; Query Panel; Jobs Panel; Data Context Panel; Configuration Panel; Authentication Panel; Activity Panel; Logs Panel; Tables Panel; API Document Panel; MCP Test Panel; A2A Test Panel | `admin`, `read-write`, `read-only` by page/action | WebUI | existing Playwright; PS-77 UI branch is OUT_OF_SCOPE_WITH_OWNER W28K-1404f |
| `FR-64` to `FR-72` / `UC-64` to `UC-72` | MCP lifecycle/tools | MCP Initialize; Tools List; Tool Call; Resources List/Read; Streamable HTTP; HTTP JSON-RPC; Legacy SSE; Stdio Mode; Async Wait=False | `service`, `read-write`, `read-only` | MCP | existing MCP suites |
| `FR-73` to `FR-76` / `UC-73` to `UC-76` | A2A actions | A2A WebSocket Connection; A2A Query Submission; A2A Custom Messages; A2A Real-Time Updates | `service`, `read-write` | A2A | existing A2A suites |
| `FR-77` to `FR-83` / `UC-77` to `UC-83` | Operations / lifecycle | Start Servers; Stop Servers; Restart Servers; View Server Status; Docker Fast-Fail Profile; Docker Full Profile; LLM Model Swap | Platform Ops, `admin` | process, API | G1-G8 chain; existing lifecycle tests |
| `FR-84` to `FR-87` / `UC-84` to `UC-87` | i18n / query-context | Query in Non-English Language; Spanish Discovery; Spanish Legacy Fallback; Multi-Language Context Generation | `read-write`, `admin` | API, WebUI | existing i18n AT suites |
| `CFG-01` to `CFG-13` | Profile/user/group/API-key CRUD | Config CRUD Coverage (CFG-01 through CFG-13) | `admin`; non-admin denied | API, WebUI, MCP, A2A events | existing config/admin tests |
| `CFG-09` + `CFG-13` + PS-82 cascade | GroupMember -> DatabaseProfile read | Group CRUD shall be available to system admins, including member/admin membership management; Config CRUD shall enforce RBAC so only system admins can mutate or enumerate admin config resources | `group-admin` adds; member is `profile-scoped` | API/MCP/A2A/WebUI via backend guard path | `tests/smoke/test_w28a_748_sql_idam_cascade.py::test_group_membership_cascade_grants_and_revokes_sql_profile_read` |
| `CS-001` | Auth denial | Anon attempts data read | `anon` | API, MCP, A2A, WebUI | `UT1.131`; live W28A-733 proof |
| `CS-002` | Write denial | read-only attempts write | `read-only` | API, MCP | W28A-733 flat-role tests |
| `CS-003` | Validation denial | Missing required param | `admin` | API | existing API validation tests |
| `CS-004` | Privileged denial | Wrong-role privileged op | `read-write` | MCP | existing admin/RBAC tests |

## 3.1 W28E-1806A Stream-A Role And Use-Case Mapping

The rows below bind the 2026-06-18 sqlagent operator notes to existing service roles and use cases. They are design bindings only; no role model or permission implementation changed in this lane.

| Observation | Primary roles | Use cases | Requirement binding | Surfaces |
|---|---|---|---|---|
| Async/sync query and job UX | `read-write`, `job-control`, `service` | `UC-01`, `UC-02`, `UC-19` to `UC-27` | `FR-01`, `FR-02`, `FR-19` to `FR-27` | API, WebUI, MCP, A2A |
| Result downloads and job record presentation | `read-only`, `read-write`, `audit-log` | `UC-03`, `UC-21`, `UC-49` | `FR-03`, `FR-88` to `FR-90` | API, WebUI |
| Context viewer/lifecycle and system context | `admin`, `read-only`, `read-write` | `UC-09` to `UC-18` | `FR-09` to `FR-18`, `FR-91` to `FR-95` | API, WebUI, MCP |
| Metadata and tables browser | `admin`, `read-only`, `read-write`, `profile-scoped` | `UC-17`, `UC-39` to `UC-44`, `UC-60` | `FR-17`, `FR-39` to `FR-44`, `FR-96` to `FR-99` | API, WebUI, MCP, A2A |
| i18n lifecycle | `admin`, `read-write` | `UC-84` to `UC-87` | `FR-84` to `FR-87`, `FR-100` to `FR-103` | API, WebUI |
| Configuration/settings and profile CRUD | `admin`, `group-admin`, `service` | `UC-34` to `UC-38`, `UC-56` | `FR-34` to `FR-38`, `FR-56`, `CFG-01` to `CFG-13` | API, WebUI, MCP, A2A |
| Dashboard, logs, and audit correlation | `admin`, `audit-log`, `read-only` | `UC-45` to `UC-52` | `FR-45` to `FR-52`, `FR-106`, `FR-107`, `NF-019` | API, WebUI, internal |
| API/A2A/MCP docs and console surfaces | `admin`, `read-write`, `service` | `UC-61` to `UC-76` | `FR-61` to `FR-76` | WebUI, API, MCP, A2A |
| About/profile/session identity | `admin`, `read-write`, `read-only`, `restricted` | `UC-28` to `UC-33`, `UC-57` | `FR-28` to `FR-33`, `FR-57` | WebUI, API |
| Tool-call cache governance | `admin`, `service`, `read-write` | `UC-01`, `UC-09`, `UC-66` | `CACHE-01` to `CACHE-12`, `NF-013` | API, MCP, internal |

## 4. T0-T3 Test List

| ID | Tier | Asserts | Surface |
|---|---|---|---|
| `T0-SQL-HEALTH` | smoke | `/health` 200 and service status is observable | API |
| `T0-SQL-QUERY` | smoke | basic SQL query path returns a job/result envelope | API/MCP/WebUI |
| `T1-SQL-AUTH` | common IDAM | anonymous principal denied; forged session denied; config admin is not synthesised | API/WebUI |
| `T1-SQL-BASELINE` | common IDAM | flat roles use shared RBACEngine and shared user baseline | API/WebUI |
| `T2-SQL-RBAC` | RBAC by role | read-only cannot write; non-admin cannot access admin CRUD; secrets are masked | API/MCP/WebUI |
| `T3-SQL-CASCADE` | business + cascade | group binding grants one `database_profile` read, filters list ids, denies write/other profile, and revokes on removal | shared IDAM resolver; API/MCP/A2A/WebUI consume backend decision |

## 5. WebUI Justification

| WebUI page/action | Use case | Role |
|---|---|---|
| Dashboard | `UC-52`, `UC-46`, `UC-47` | `read-only`, `read-write`, `admin` |
| Query panel | `UC-01`, `UC-02`, `UC-53` | `read-write`, `admin`; `read-only` view-only |
| Jobs panel | `UC-19` to `UC-27`, `UC-54` | `read-only` read; `job-control`/`admin` control |
| Data Context | `UC-09` to `UC-18`, `UC-55` | `read-only` read; `admin` rebuild/update |
| Config/profiles | `UC-34` to `UC-38`, `CFG-01` to `CFG-04`, `UC-56` | `admin` write; non-admin masked read where exposed |
| Login/session | `UC-28`, `UC-29`, `UC-57` | all authenticated principals |
| Logs/activity | `UC-45` to `UC-50`, `UC-58`, `UC-59` | `audit-log`, `admin`; own/service logs for `user` |
| Tables | `UC-17`, `UC-39`, `UC-42`, `UC-60` | `read-only`, `read-write`, `admin` |
| API docs | `UC-61` | `user` baseline and above |
| MCP/A2A test panels | `UC-62`, `UC-63` | `read-write`, `admin`, service diagnostics |
| Admin users/groups/API keys/roles | `UC-33`, `CFG-08` to `CFG-10` | `admin`; `group-admin` scoped membership/binding workflows |

No orphan WebUI page is claimed: every listed page maps to a REQUIREMENTS use case above. The PS-77 DataTable/EntityDialog branch `w28a-847-sql-agent-ps77` remains owned by W28K-1404f per W28A-937 and is not silently merged here.

## 6. Gaps And Routing

| Gap | Decision |
|---|---|
| W28A-936 `W28A-733-R5` active-owner row | FOLDED_LIVE by accepted W28A-733-R5; current sql-agent `origin/main` contains commits `54bf089`, `5cb01f1`, `d11f7d6`, and `a27f06a`. |
| W28A-937 `cloud-dog-ai-ui-monorepo/w28a-847-sql-agent-ps77` | OUT_OF_SCOPE_WITH_OWNER: UI monorepo PS-77 work is routed to W28K-1404f. |
| W28A-937 `docs-webui-814 sql-agent` | OUT_OF_SCOPE_WITH_OWNER/DOCS_ONLY: not a deployed product gap. |
| Runtime resource cascade | PORT_IN_THIS_LANE: `src/auth/resource_bindings.py`, `src/auth/user_db.py`, and `tests/smoke/test_w28a_748_sql_idam_cascade.py`. |


<!-- W28C-1710b design-delta additions (2026-06-14T18:01:23Z) -->

## Cross-surface UC mappings (W28C-1710b)

Per T-RUC v1.1 + PS-REQ-TEST-TRACE §3.5, every UC-NNN maps to one OR MORE FR-NNN across surfaces.

This service's surface set: **api, mcp, a2a, webui**.

Detailed UC-by-UC operator-review pass + per-FR cross-surface mapping deferred to W28C-1711. The cross-surface declarations are enabled here.

```yaml
# Schema for every UC-NNN (default; operator amends per UC):
surfaces: ['api', 'mcp', 'a2a', 'webui']
roles: [admin, read-write, read-only, anon]
FR-mapping: []  # populated by W28C-1711
```
