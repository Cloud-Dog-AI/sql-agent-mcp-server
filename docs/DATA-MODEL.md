---
template-id: T-DMT
template-version: 1.0
applies-to: docs/DATA-MODEL.md
project: sql-agent-mcp-server
doc-last-updated: 2026-06-14
doc-git-branch: main
doc-age-policy: indefinite
doc-conformance-stamp: 2026-06-14T00:00:00Z
---

# sql-agent-mcp-server - Data Model

## 1. Purpose

This document records persisted identity, SQL profile, job, context, audit, and resource-binding data owned or extended by sql-agent.

## 2. IDAM Schema

| Table | Purpose | Owned by | Notes |
|---|---|---|---|
| `users` | Local user principals | sql-agent | Password/session user store. |
| `groups` | Local groups and flat role carriers | sql-agent | Names include `admin`, `read-write`, `read-only`, and business groups. |
| `user_groups` | User to group membership | sql-agent | `is_admin` marks group-admin scope. This is the membership edge used by W28A-748. |
| `api_keys` | API/service principal keys | sql-agent | Key hashes only; clear secrets are reveal-once only at creation. |
| `api_key_groups` | API key to groups | sql-agent | Gives service keys group scope. |
| `roles` | Shared role catalogue | `cloud_dog_idam` | Seeded by `SqlAlchemyRoleStore.seed_baseline()`. |
| `permissions` | Shared permission catalogue | `cloud_dog_idam` | Created with the role store. |
| `role_permissions` | Role to permission rows | `cloud_dog_idam` | Shared roles page backing store. |
| `resource_types` | Registered resource types | `cloud_dog_idam` | Created in the service DB by W28A-748. |
| `resource_instances` | Concrete resource registry | `cloud_dog_idam` | Created in the service DB by W28A-748. |
| `rbac_bindings` | Subject to resource permission grants | `cloud_dog_idam` | Created in the service DB by W28A-748. Used for group -> SQL resource cascade. |

## 3. Domain Schema

| Object | Storage | Schema | Notes |
|---|---|---|---|
| DatabaseProfile | `db_profiles` | `id`, `name`, `description`, `database_target`, `connection_uri`, `allowed_schemas`, `allowed_tables`, `read_only`, `query_timeout`, `max_result_rows`, `llm_model_override`, timestamps | Main SQL resource type: `database_profile`. Connection URI is masked at API boundaries. |
| APIKeyProfile | `api_key_profiles` | `api_key_id`, `profile_id` | Key-to-profile authorization compatibility table. |
| Context cache | cache directory | context JSON, system context markdown, validation artefacts | Context resource type: `context`. Do not edit cache files directly. |
| QueryJob | jobs DB | job id, app id, status, payload/result metadata | Job resource type: `job`. Managed by platform jobs compatibility layer. |
| AccessLog | `access_logs` | `user_id`, `api_key_id`, username, endpoint, method, status, timestamp | Auth/access observability. |
| PasswordHistory | `password_history` | `user_id`, `password_hash`, `created_at` | Password reuse enforcement support. |
| Audit events | JSONL audit log | actor, action, target, outcome, timestamps, request context | PS-40 audit record path. |

## 4. Resource Binding Model

The SQL cascade uses the existing shared IDAM binding table, not a new FK on `db_profiles`.

| Binding field | SQL-agent value |
|---|---|
| `subject_type` | `group` |
| `subject_id` | local `groups.id` as a string |
| `project` | `sql-agent` |
| `resource_type` | `database_profile`, `context`, or `job` |
| `resource_id` | concrete profile/context/job id, or `*` |
| `permission` | `sql.read`, `sql.write`, `context.read`, `job.dispatch` |

Cascade:

`users.id -> user_groups.user_id -> user_groups.group_id -> rbac_bindings(subject_type='group', subject_id=group_id) -> database_profile/context/job`

Revocation is live because removing the `user_groups` row removes the path to the group binding on the next authorization request.

## 5. Migrations And Creation

There is no standalone migration directory for these tables. `src/auth/user_db.py` creates the service-local auth tables and the required shared IDAM role/resource tables with SQLAlchemy `create_all(checkfirst=True)`.

## 6. Cross-References

- `src/auth/storage_models.py`
- `src/auth/user_db.py`
- `src/auth/resource_bindings.py`
- `src/config/profile_manager.py`
- `cloud_dog_idam.rbac.grants`
- `docs/ROLES-AND-USECASES.md`
