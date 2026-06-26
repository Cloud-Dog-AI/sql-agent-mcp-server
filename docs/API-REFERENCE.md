---
template-id: T-API
template-version: 1.0
applies-to: docs/API-REFERENCE.md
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

# API Reference

Last updated: 2026-03-12

## REST API

Auth:
- Protected endpoints require `X-API-Key`.
- Primary schema: `docs/openapi.json` and runtime `/openapi.json`.

### API Server Endpoints (authoritative backend)

| Method | Path | Source |
|---|---|---|
| `GET` | `/` | `start_api_server.py:1641` |
| `GET` | `/openapi.json` | `start_api_server.py:1680` |
| `GET` | `/health` | `start_api_server.py:1712` |
| `GET` | `/servers/mcp/status` | `start_api_server.py:1857` |
| `GET` | `/servers/a2a/status` | `start_api_server.py:1863` |
| `GET` | `/servers/web/status` | `start_api_server.py:1869` |
| `GET` | `/status` | `start_api_server.py:1875` |
| `POST` | `/stop` | `start_api_server.py:1967` |
| `POST` | `/query` | `start_api_server.py:2314` |
| `POST` | `/query-sync` | `start_api_server.py:2395` |
| `GET` | `/context` | `start_api_server.py:2508` |
| `GET` | `/config` | `start_api_server.py:2535` |
| `GET` | `/context/full` | `start_api_server.py:2620` |
| `GET` | `/context/i18n/status` | `start_api_server.py:2635` |
| `POST` | `/context/i18n/build` | `start_api_server.py:2677` |
| `POST` | `/context/i18n/remove` | `start_api_server.py:2765` |
| `GET` | `/admin/metadata/text` | `start_api_server.py:2967` |
| `PUT` | `/admin/metadata/text` | `start_api_server.py:2998` |
| `GET` | `/admin/metadata/records/{table_name}` | `start_api_server.py:3036` |
| `PUT` | `/admin/metadata/records/{table_name}` | `start_api_server.py:3099` |
| `GET` | `/admin/users` | `start_api_server.py:3302` |
| `POST` | `/admin/users` | `start_api_server.py:3317` |
| `POST` | `/admin/users/{user_id}/disable` | `start_api_server.py:3360` |
| `POST` | `/admin/users/{user_id}/enable` | `start_api_server.py:3375` |
| `GET` | `/admin/users/{user_id}/api-keys` | `start_api_server.py:3390` |
| `POST` | `/admin/users/{user_id}/api-keys` | `start_api_server.py:3405` |
| `GET` | `/context/system_context` | `start_api_server.py:3424` |
| `GET` | `/context/build_status` | `start_api_server.py:3464` |
| `GET` | `/context/validate` | `start_api_server.py:3478` |
| `GET` | `/context/validate-fixes` | `start_api_server.py:3552` |
| `GET` | `/context/validate/database` | `start_api_server.py:3704` |
| `GET` | `/context/validate/keywords` | `start_api_server.py:3745` |
| `GET` | `/context/validate/system_context` | `start_api_server.py:3787` |
| `GET` | `/context/validate/semantic` | `start_api_server.py:3844` |
| `GET` | `/context/validate/{table_name}` | `start_api_server.py:3901` |
| `GET` | `/context/validate/table/{table_name}/field/{field_name}` | `start_api_server.py:3994` |
| `GET` | `/context/test/initialization` | `start_api_server.py:4089` |
| `GET` | `/context/test/analysis` | `start_api_server.py:4201` |
| `GET` | `/context/test/enhancement` | `start_api_server.py:4315` |
| `GET` | `/context/test/finalisation` | `start_api_server.py:4425` |
| `GET` | `/context/test/keyword_resolution` | `start_api_server.py:4524` |
| `GET` | `/context/test/overlap_prevention` | `start_api_server.py:4587` |
| `POST` | `/context/validate/test/{test_name}` | `start_api_server.py:4747` |
| `GET` | `/context/debug/{table_name}` | `start_api_server.py:4870` |
| `GET` | `/context/table/{table_name}` | `start_api_server.py:4920` |
| `GET` | `/context/table/{table_name}/full` | `start_api_server.py:4965` |
| `GET` | `/context/database` | `start_api_server.py:4999` |
| `GET` | `/measurement_terms/detect_language` | `start_api_server.py:5036` |
| `GET` | `/measurement_terms/get` | `start_api_server.py:5059` |
| `POST` | `/measurement_terms/generate` | `start_api_server.py:5104` |
| `GET` | `/search/stem` | `start_api_server.py:5154` |
| `POST` | `/search/tables` | `start_api_server.py:5201` |
| `POST` | `/test/validate_sql` | `start_api_server.py:5269` |
| `POST` | `/test/search` | `start_api_server.py:5324` |
| `POST` | `/test/column_selection` | `start_api_server.py:5556` |
| `GET` | `/search/config` | `start_api_server.py:5701` |
| `GET` | `/field/{table_name}/{field_name}/gaps` | `start_api_server.py:5723` |
| `POST` | `/field/{table_name}/{field_name}/gaps` | `start_api_server.py:5782` |
| `GET` | `/field/{table_name}/{field_name}/analysis` | `start_api_server.py:5825` |
| `GET` | `/config/zero_as_missing` | `start_api_server.py:5882` |
| `POST` | `/config/zero_as_missing` | `start_api_server.py:5898` |
| `DELETE` | `/context/table/{table_name}` | `start_api_server.py:5935` |
| `POST` | `/context/fix_keyword_overlaps/{table_name}` | `start_api_server.py:5995` |
| `POST` | `/context/rebuild/{table_name}` | `start_api_server.py:6050` |
| `POST` | `/context/collate_from_artefact/{table_name}` | `start_api_server.py:6126` |
| `POST` | `/context/rebuild_system_context` | `start_api_server.py:6157` |
| `POST` | `/context/rebuild_database_metadata` | `start_api_server.py:6210` |
| `POST` | `/context/mark_stale/{table_name}` | `start_api_server.py:6248` |
| `POST` | `/context/fill_gaps` | `start_api_server.py:6296` |
| `POST` | `/context/validate_and_rebuild` | `start_api_server.py:6412` |
| `POST` | `/test/query_context_search` | `start_api_server.py:6510` |
| `POST` | `/jobs/sync` | `start_api_server.py:6610` |
| `GET` | `/jobs` | `start_api_server.py:6653` |
| `GET` | `/jobs/{job_id}` | `start_api_server.py:6780` |
| `GET` | `/jobs/{job_id}/result` | `start_api_server.py:6821` |
| `DELETE` | `/jobs/{job_id}` | `start_api_server.py:6892` |
| `POST` | `/jobs/{job_id}/rerun` | `start_api_server.py:6922` |
| `POST` | `/jobs/{job_id}/stop` | `start_api_server.py:6979` |
| `POST` | `/jobs/{job_id}/cancel` | `start_api_server.py:6980` |
| `GET` | `/history` | `start_api_server.py:7010` |
| `GET` | `/logs` | `start_api_server.py:7032` |
| `GET` | `/api/auto_injection_stats` | `start_api_server.py:7070` |
| `GET` | `/metadata/validate` | `start_api_server.py:7143` |
| `GET` | `/health/context` | `start_api_server.py:7191` |
| `POST` | `/logs/clear` | `start_api_server.py:7264` |
| `GET` | `/activity` | `start_api_server.py:7298` |
| `GET` | `/tables` | `start_api_server.py:7332` |
| `DELETE` | `/tables/{table_name}/records` | `start_api_server.py:7403` |
| `POST` | `/context/update` | `start_api_server.py:7435` |

### Web Server Endpoints (UI + API proxy)

| Method | Path | Source |
|---|---|---|
| `GET` | `/login` | `src/servers/web/web_server.py:453` |
| `POST` | `/login` | `src/servers/web/web_server.py:651` |
| `GET` | `/logout` | `src/servers/web/web_server.py:725` |
| `GET` | `/` | `src/servers/web/web_server.py:734` |
| `GET` | `/home` | `src/servers/web/web_server.py:743` |
| `GET` | `/health` | `src/servers/web/web_server.py:791` |
| `GET` | `/test-auth` | `src/servers/web/web_server.py:796` |
| `POST` | `/test-auth-login` | `src/servers/web/web_server.py:813` |
| `GET` | `/api/docs` | `src/servers/web/web_server.py:842` |
| `GET` | `/test` | `src/servers/web/web_server.py:870` |
| `GET` | `/api/mcp/health` | `src/servers/web/web_server.py:1180` |
| `POST` | `/api/mcp/messages` | `src/servers/web/web_server.py:1185` |
| `GET` | `/api/auth/status` | `src/servers/web/web_server.py:1190` |
| `GET` | `/api/health` | `src/servers/web/web_server.py:1206` |
| `GET` | `/api/status` | `src/servers/web/web_server.py:1211` |
| `GET` | `/api/servers/mcp/status` | `src/servers/web/web_server.py:1216` |
| `GET` | `/api/servers/a2a/status` | `src/servers/web/web_server.py:1221` |
| `GET` | `/api/context` | `src/servers/web/web_server.py:1226` |
| `GET` | `/api/context/full` | `src/servers/web/web_server.py:1231` |
| `GET` | `/api/context/validate` | `src/servers/web/web_server.py:1236` |
| `GET` | `/api/context/validate/{table_name}` | `src/servers/web/web_server.py:1241` |
| `GET` | `/api/context/validate/table/{table_name}/field/{field_name}` | `src/servers/web/web_server.py:1246` |
| `GET` | `/api/context/validate/database` | `src/servers/web/web_server.py:1251` |
| `GET` | `/api/context/validate/keywords` | `src/servers/web/web_server.py:1256` |
| `GET` | `/api/context/validate/system_context` | `src/servers/web/web_server.py:1261` |
| `GET` | `/api/context/validate/semantic` | `src/servers/web/web_server.py:1266` |
| `GET` | `/api/context/i18n/status` | `src/servers/web/web_server.py:1272` |
| `POST` | `/api/context/i18n/build` | `src/servers/web/web_server.py:1277` |
| `POST` | `/api/context/i18n/remove` | `src/servers/web/web_server.py:1282` |
| `GET` | `/api/admin/users` | `src/servers/web/web_server.py:1288` |
| `POST` | `/api/admin/users` | `src/servers/web/web_server.py:1294` |
| `POST` | `/api/admin/users/{user_id}/disable` | `src/servers/web/web_server.py:1299` |
| `POST` | `/api/admin/users/{user_id}/enable` | `src/servers/web/web_server.py:1304` |
| `GET` | `/api/admin/users/{user_id}/api-keys` | `src/servers/web/web_server.py:1309` |
| `POST` | `/api/admin/users/{user_id}/api-keys` | `src/servers/web/web_server.py:1314` |
| `GET` | `/api/admin/metadata/text` | `src/servers/web/web_server.py:1320` |
| `PUT` | `/api/admin/metadata/text` | `src/servers/web/web_server.py:1325` |
| `GET` | `/api/admin/metadata/records/{table_name}` | `src/servers/web/web_server.py:1330` |
| `PUT` | `/api/admin/metadata/records/{table_name}` | `src/servers/web/web_server.py:1335` |
| `GET` | `/api/jobs` | `src/servers/web/web_server.py:1341` |
| `POST` | `/api/jobs/sync` | `src/servers/web/web_server.py:1354` |
| `GET` | `/api/jobs/{job_id}` | `src/servers/web/web_server.py:1359` |
| `GET` | `/api/jobs/{job_id}/result` | `src/servers/web/web_server.py:1364` |
| `DELETE` | `/api/jobs/{job_id}` | `src/servers/web/web_server.py:1369` |
| `POST` | `/api/jobs/{job_id}/rerun` | `src/servers/web/web_server.py:1374` |
| `POST` | `/api/jobs/{job_id}/stop` | `src/servers/web/web_server.py:1379` |
| `GET` | `/api/history` | `src/servers/web/web_server.py:1384` |
| `GET` | `/api/logs` | `src/servers/web/web_server.py:1394` |
| `POST` | `/api/logs/clear` | `src/servers/web/web_server.py:1399` |
| `GET` | `/api/activity` | `src/servers/web/web_server.py:1404` |
| `GET` | `/api/config` | `src/servers/web/web_server.py:1409` |
| `GET` | `/openapi.json` | `src/servers/web/web_server.py:1414` |
| `GET` | `/openapi.json.old` | `src/servers/web/web_server.py:1419` |
| `GET` | `/api/tables` | `src/servers/web/web_server.py:1566` |
| `POST` | `/api/query` | `src/servers/web/web_server.py:1571` |
| `POST` | `/api/query-sync` | `src/servers/web/web_server.py:1576` |
| `POST` | `/api/stop` | `src/servers/web/web_server.py:1581` |
| `POST` | `/api/context/update` | `src/servers/web/web_server.py:1587` |
| `POST` | `/api/context/rebuild/{table_name}` | `src/servers/web/web_server.py:1593` |
| `POST` | `/api/context/rebuild_database_metadata` | `src/servers/web/web_server.py:1598` |
| `POST` | `/api/context/rebuild_system_context` | `src/servers/web/web_server.py:1603` |

## MCP Interface

### Transport Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | MCP health status |
| `GET` | `/sse` | Legacy SSE bootstrap |
| `POST` | `/messages` | JSON-RPC over HTTP |
| `POST` | `/mcp` | Streamable HTTP JSON-RPC |
| `DELETE` | `/mcp` | Streamable HTTP session termination |

### MCP Tools

| Tool | Parameters | Returns |
|---|---|---|
| `query_database` | `query`, optional `wait` | Query result or job reference payload |
| `get_context` | none | Current context summary/content |
| `get_schema` | none | Schema summary |
| `list_tables` | none | Tables list |
| `get_table_details` | `table_name` | Detailed table metadata |
| `clear_history` | none | History clear status |

### MCP Resources

| Resource URI | Description |
|---|---|
| `schema://` | Schema summary JSON |
| `context://` | Full context JSON |
| `tables://` | Tables listing JSON |

## A2A Interface

Transport:
- WebSocket server (`a2a_server`)

Supported action payloads:
- `query`
- `get_context`
- `get_status`
- `list_tables`
- `get_job`
- `ping`
- `custom_message`

Each action returns JSON objects with `status` and action-specific payload/error fields.

## OpenAPI

- Static: `docs/openapi.json`
- Runtime: `GET /openapi.json`

## MCP Compliance Notes

- Supported modes: `legacy_sse`, `http_jsonrpc`, `streamable_http`, `stdio`, and async `wait=false`.
- Required lifecycle: `initialize` -> `notifications/initialized` -> `tools/list` -> `tools/call` -> structured invalid-method error path.
- Async tool calls must return `job_id`/`guid` and resolve through API polling (`/jobs/{job_id}`).



<!-- W28C-1710a recovery: full content from archive/2026-06-12/API_DOCUMENTATION.md (archived sha256=a7d8006721de, 256 lines) -->

## Recovered domain content — `archive/2026-06-12/API_DOCUMENTATION.md` (256 lines)

_This section carries forward the full content of the archived predecessor doc verbatim. Topic checklist + SHA256 chain in `cloud-dog-ai-platform-standards/working/evidence/W28C-1710a/per-doc/sql-agent-mcp-server/API_DOCUMENTATION.md.topics.tsv`. Archive contents are unchanged (sha256 stable)._

# API Documentation

## Base URLs
- Local development: `http://localhost:8083`
- Deployed: `https://sql-agent.your-domain.com`

## Authentication
Use a session cookie for interactive administration or `Authorization: Bearer <your-api-key>` for API, MCP, and A2A calls.

## Verification Basis
- Source files reviewed: `src/servers/a2a/a2a_server.py`, `src/servers/api/v1/api_server.py`, `src/servers/mcp/mcp_server.py`, `src/servers/web/web_server.py`, `start_a2a_server.py`, `start_api_server.py`, `start_mcp_server.py`, `start_web_server.py`
- Route inventory size: 217
- MCP stdio tools: 6
- MCP streamable/SSE tools: 19
- MCP resources: 3

## MCP Capability Inventory
- Stdio tools: `query_database`, `get_context`, `get_schema`, `list_tables`, `get_table_details`, `clear_history`
- Streamable/SSE tools: `query_database`, `get_context`, `get_schema`, `list_tables`, `get_table_details`, `clear_history`, `admin_list_profiles`, `admin_create_profile`, `admin_update_profile`, `admin_delete_profile`, `admin_list_users`, `admin_create_user`, `admin_list_groups`, `admin_create_group`, `admin_update_group`, `admin_delete_group`, `admin_list_api_keys`, `admin_create_api_key`, `admin_revoke_api_key`
- Resources: `schema://`, `context://`, `tables://`

## Route Inventory
| Method | Path | Notes |
|--------|------|-------|
| GET | `/` | Handler `root` in `start_api_server.py`. |
| GET | `/openapi.json` | Handler `get_openapi` in `start_api_server.py`. |
| GET | `/health` | Handler `health` in `start_api_server.py`. |
| GET | `/api/v1/health` | Handler `api_health` in `start_api_server.py`. |
| GET | `/ready` | Handler `ready` in `start_api_server.py`. |
| GET | `/live` | Handler `live` in `start_api_server.py`. |
| GET | `/servers/mcp/status` | Handler `server_status_mcp` in `start_api_server.py`. |
| GET | `/servers/a2a/status` | Handler `server_status_a2a` in `start_api_server.py`. |
| GET | `/servers/web/status` | Handler `server_status_web` in `start_api_server.py`. |
| GET | `/status` | Handler `status` in `start_api_server.py`. |
| POST | `/stop` | Handler `stop_query` in `start_api_server.py`. |
| POST | `/query` | Handler `query` in `start_api_server.py`. |
| POST | `/query-sync` | Handler `query_sync` in `start_api_server.py`. |
| GET | `/context` | Handler `get_context` in `start_api_server.py`. |
| GET | `/config` | Handler `get_config_endpoint` in `start_api_server.py`. |
| GET | `/context/full` | Handler `get_full_context` in `start_api_server.py`. |
| GET | `/context/i18n/status` | Handler `get_i18n_status` in `start_api_server.py`. |
| POST | `/context/i18n/build` | Handler `build_i18n_language_endpoint` in `start_api_server.py`. |
| POST | `/context/i18n/remove` | Handler `remove_i18n_language_endpoint` in `start_api_server.py`. |
| GET | `/admin/metadata/text` | Handler `admin_get_metadata_text` in `start_api_server.py`. |
| PUT | `/admin/metadata/text` | Handler `admin_put_metadata_text` in `start_api_server.py`. |
| GET | `/admin/metadata/records/{table_name}` | Handler `admin_get_metadata_record` in `start_api_server.py`. |
| PUT | `/admin/metadata/records/{table_name}` | Handler `admin_put_metadata_record` in `start_api_server.py`. |
| GET | `/admin/profiles` | Handler `admin_list_profiles` in `start_api_server.py`. |
| POST | `/admin/profiles` | Handler `admin_create_profile` in `start_api_server.py`. |
| GET | `/admin/profiles/{profile_id}` | Handler `admin_get_profile` in `start_api_server.py`. |
| PUT | `/admin/profiles/{profile_id}` | Handler `admin_update_profile` in `start_api_server.py`. |
| DELETE | `/admin/profiles/{profile_id}` | Handler `admin_delete_profile` in `start_api_server.py`. |
| GET | `/admin/users` | Handler `admin_list_users` in `start_api_server.py`. |
| POST | `/admin/users` | Handler `admin_create_user` in `start_api_server.py`. |
| GET | `/admin/users/{user_id}` | Handler `admin_get_user` in `start_api_server.py`. |
| PUT | `/admin/users/{user_id}` | Handler `admin_update_user` in `start_api_server.py`. |
| DELETE | `/admin/users/{user_id}` | Handler `admin_delete_user` in `start_api_server.py`. |
| POST | `/admin/users/{user_id}/disable` | Handler `admin_disable_user` in `start_api_server.py`. |
| POST | `/admin/users/{user_id}/enable` | Handler `admin_enable_user` in `start_api_server.py`. |
| GET | `/admin/groups` | Handler `admin_list_groups` in `start_api_server.py`. |
| POST | `/admin/groups` | Handler `admin_create_group` in `start_api_server.py`. |
| GET | `/admin/groups/{group_id}` | Handler `admin_get_group` in `start_api_server.py`. |
| PUT | `/admin/groups/{group_id}` | Handler `admin_update_group` in `start_api_server.py`. |
| DELETE | `/admin/groups/{group_id}` | Handler `admin_delete_group` in `start_api_server.py`. |
| GET | `/admin/api-keys` | Handler `admin_list_api_keys` in `start_api_server.py`. |
| POST | `/admin/api-keys` | Handler `admin_create_api_key` in `start_api_server.py`. |
| GET | `/admin/api-keys/{api_key_id}` | Handler `admin_get_api_key` in `start_api_server.py`. |
| PUT | `/admin/api-keys/{api_key_id}` | Handler `admin_update_api_key` in `start_api_server.py`. |
| DELETE | `/admin/api-keys/{api_key_id}` | Handler `admin_delete_api_key` in `start_api_server.py`. |
| GET | `/admin/users/{user_id}/api-keys` | Handler `admin_list_user_api_keys` in `start_api_server.py`. |
| POST | `/admin/users/{user_id}/api-keys` | Handler `admin_create_user_api_key` in `start_api_server.py`. |
| GET | `/context/system_context` | Handler `get_system_context` in `start_api_server.py`. |
| GET | `/context/build_status` | Handler `get_build_status` in `start_api_server.py`. |
| GET | `/context/validate` | Handler `validate_context_endpoint` in `start_api_server.py`. |
| GET | `/context/validate-fixes` | Handler `validate_fixes_endpoint` in `start_api_server.py`. |
| GET | `/context/validate/database` | Handler `validate_database_endpoint` in `start_api_server.py`. |
| GET | `/context/validate/keywords` | Handler `validate_keywords_endpoint` in `start_api_server.py`. |
| GET | `/context/validate/system_context` | Handler `validate_system_context_endpoint` in `start_api_server.py`. |
| GET | `/context/validate/semantic` | Handler `validate_semantic_endpoint` in `start_api_server.py`. |
| GET | `/context/validate/{table_name}` | Handler `validate_table_endpoint` in `start_api_server.py`. |
| GET | `/context/validate/table/{table_name}/field/{field_name}` | Handler `validate_field_endpoint` in `start_api_server.py`. |
| GET | `/context/test/initialization` | Handler `test_initialization_endpoint` in `start_api_server.py`. |
| GET | `/context/test/analysis` | Handler `test_analysis_endpoint` in `start_api_server.py`. |
| GET | `/context/test/enhancement` | Handler `test_enhancement_endpoint` in `start_api_server.py`. |
| GET | `/context/test/finalisation` | Handler `test_finalisation_endpoint` in `start_api_server.py`. |
| GET | `/context/test/keyword_resolution` | Handler `test_keyword_resolution_endpoint` in `start_api_server.py`. |
| GET | `/context/test/overlap_prevention` | Handler `test_overlap_prevention_endpoint` in `start_api_server.py`. |
| POST | `/context/validate/test/{test_name}` | Handler `validate_test_endpoint` in `start_api_server.py`. |
| GET | `/context/debug/{table_name}` | Handler `debug_table_endpoint` in `start_api_server.py`. |
| GET | `/context/table/{table_name}` | Handler `check_table_in_context` in `start_api_server.py`. |
| GET | `/context/table/{table_name}/full` | Handler `get_table_full_details` in `start_api_server.py`. |
| GET | `/context/database` | Handler `get_database_context` in `start_api_server.py`. |
| GET | `/measurement_terms/detect_language` | Handler `detect_language_endpoint` in `start_api_server.py`. |
| GET | `/measurement_terms/get` | Handler `get_measurement_terms_endpoint` in `start_api_server.py`. |
| POST | `/measurement_terms/generate` | Handler `generate_measurement_terms_endpoint` in `start_api_server.py`. |
| GET | `/search/stem` | Handler `stem_word_endpoint` in `start_api_server.py`. |
| POST | `/search/tables` | Handler `search_tables_endpoint` in `start_api_server.py`. |
| POST | `/test/validate_sql` | Handler `test_validate_sql` in `start_api_server.py`. |
| POST | `/test/search` | Handler `test_search_endpoint` in `start_api_server.py`. |
| POST | `/test/column_selection` | Handler `test_column_selection_endpoint` in `start_api_server.py`. |
| GET | `/search/config` | Handler `get_search_config` in `start_api_server.py`. |
| GET | `/field/{table_name}/{field_name}/gaps` | Handler `get_field_gaps` in `start_api_server.py`. |
| POST | `/field/{table_name}/{field_name}/gaps` | Handler `set_field_gaps` in `start_api_server.py`. |
| GET | `/field/{table_name}/{field_name}/analysis` | Handler `get_field_analysis` in `start_api_server.py`. |
| GET | `/config/zero_as_missing` | Handler `get_zero_as_missing_config` in `start_api_server.py`. |
| POST | `/config/zero_as_missing` | Handler `set_zero_as_missing_config` in `start_api_server.py`. |
| DELETE | `/context/table/{table_name}` | Handler `remove_table_from_context` in `start_api_server.py`. |
| POST | `/context/fix_keyword_overlaps/{table_name}` | Handler `fix_keyword_overlaps_for_table` in `start_api_server.py`. |
| POST | `/context/rebuild` | Handler `rebuild_all_context` in `start_api_server.py`. |
| POST | `/context/rebuild/{table_name}` | Handler `rebuild_table_context` in `start_api_server.py`. |
| POST | `/context/collate_from_artefact/{table_name}` | Handler `collate_from_artefact` in `start_api_server.py`. |
| POST | `/context/rebuild_system_context` | Handler `rebuild_system_context_endpoint` in `start_api_server.py`. |
| POST | `/context/rebuild_database_metadata` | Handler `rebuild_database_metadata_endpoint` in `start_api_server.py`. |
| POST | `/context/mark_stale/{table_name}` | Handler `mark_table_stale` in `start_api_server.py`. |
| POST | `/context/fill_gaps` | Handler `fill_gaps_endpoint` in `start_api_server.py`. |
| POST | `/context/validate_and_rebuild` | Handler `validate_and_rebuild_endpoint` in `start_api_server.py`. |
| POST | `/test/query_context_search` | Handler `test_query_context_search` in `start_api_server.py`. |
| POST | `/jobs/sync` | Handler `sync_jobs` in `start_api_server.py`. |
| GET | `/jobs` | Handler `list_jobs` in `start_api_server.py`. |
| GET | `/jobs/{job_id}` | Handler `get_job` in `start_api_server.py`. |
| GET | `/jobs/{job_id}/result` | Handler `get_job_result_formatted` in `start_api_server.py`. |
| DELETE | `/jobs/{job_id}` | Handler `delete_job` in `start_api_server.py`. |
| POST | `/jobs/{job_id}/rerun` | Handler `rerun_job` in `start_api_server.py`. |
| POST | `/jobs/{job_id}/stop` | Handler `stop_job` in `start_api_server.py`. |
| POST | `/jobs/{job_id}/cancel` | Handler `stop_job` in `start_api_server.py`. |
| GET | `/history` | Handler `get_history` in `start_api_server.py`. |
| GET | `/logs` | Handler `get_logs` in `start_api_server.py`. |
| GET | `/api/v1/auto_injection_stats` | Handler `auto_injection_stats` in `start_api_server.py`. |
| GET | `/metadata/validate` | Handler `validate_metadata` in `start_api_server.py`. |
| GET | `/health/context` | Handler `health_check_context` in `start_api_server.py`. |
| POST | `/logs/clear` | Handler `clear_logs` in `start_api_server.py`. |
| GET | `/activity` | Handler `get_activity` in `start_api_server.py`. |
| GET | `/tables` | Handler `list_tables` in `start_api_server.py`. |
| DELETE | `/tables/{table_name}/records` | Handler `delete_table_records` in `start_api_server.py`. |
| POST | `/context/update` | Handler `update_context` in `start_api_server.py`. |
| GET | `/login` | Handler `login_page` in `src/servers/web/web_server.py`. |
| POST | `/login` | Handler `login` in `src/servers/web/web_server.py`. |
| POST | `/auth/login` | Handler `auth_login` in `src/servers/web/web_server.py`. |
| GET | `/auth/me` | Handler `auth_me` in `src/servers/web/web_server.py`. |
| POST | `/auth/logout` | Handler `auth_logout` in `src/servers/web/web_server.py`. |
| GET | `/logout` | Handler `logout` in `src/servers/web/web_server.py`. |
| GET | `/` | Handler `root` in `src/servers/web/web_server.py`. |
| GET | `/ui` | Handler `ui_root` in `src/servers/web/web_server.py`. |
| GET | `/runtime-config.js` | Handler `runtime_config` in `src/servers/web/web_server.py`. |
| GET | `/home` | Handler `home` in `src/servers/web/web_server.py`. |
| GET | `/ready` | Handler `ready` in `src/servers/web/web_server.py`. |
| GET | `/live` | Handler `live` in `src/servers/web/web_server.py`. |
| GET | `/test-auth` | Handler `test_auth` in `src/servers/web/web_server.py`. |
| POST | `/test-auth-login` | Handler `test_auth_login` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/docs` | Handler `api_docs_page` in `src/servers/web/web_server.py`. |
| GET | `/test` | Handler `test_page` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/mcp/health` | Handler `mcp_health` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/mcp/messages` | Handler `mcp_messages` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/auth/status` | Handler `webui_auth_status` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/health` | Handler `api_health` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/status` | Handler `api_status` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/servers/mcp/status` | Handler `mcp_server_status` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/servers/a2a/status` | Handler `a2a_server_status` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/context` | Handler `api_context` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/context/full` | Handler `api_context_full` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/context/validate` | Handler `api_context_validate` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/context/validate/{table_name}` | Handler `api_context_validate_table` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/context/validate/table/{table_name}/field/{field_name}` | Handler `api_context_validate_field` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/context/validate/database` | Handler `api_context_validate_database` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/context/validate/keywords` | Handler `api_context_validate_keywords` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/context/validate/system_context` | Handler `api_context_validate_system_context` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/context/validate/semantic` | Handler `api_context_validate_semantic` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/context/i18n/status` | Handler `api_i18n_status` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/context/i18n/build` | Handler `api_i18n_build` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/context/i18n/remove` | Handler `api_i18n_remove` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/profiles` | Handler `api_admin_profiles` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/admin/profiles` | Handler `api_admin_create_profile` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/profiles/{profile_id}` | Handler `api_admin_get_profile` in `src/servers/web/web_server.py`. |
| PUT | `/api/v1/admin/profiles/{profile_id}` | Handler `api_admin_update_profile` in `src/servers/web/web_server.py`. |
| DELETE | `/api/v1/admin/profiles/{profile_id}` | Handler `api_admin_delete_profile` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/users` | Handler `api_admin_users` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/admin/users` | Handler `api_admin_create_user` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/users/{user_id}` | Handler `api_admin_get_user` in `src/servers/web/web_server.py`. |
| PUT | `/api/v1/admin/users/{user_id}` | Handler `api_admin_update_user` in `src/servers/web/web_server.py`. |
| DELETE | `/api/v1/admin/users/{user_id}` | Handler `api_admin_delete_user` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/admin/users/{user_id}/disable` | Handler `api_admin_disable_user` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/admin/users/{user_id}/enable` | Handler `api_admin_enable_user` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/users/{user_id}/api-keys` | Handler `api_admin_list_user_keys` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/admin/users/{user_id}/api-keys` | Handler `api_admin_create_user_key` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/groups` | Handler `api_admin_groups` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/admin/groups` | Handler `api_admin_create_group` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/groups/{group_id}` | Handler `api_admin_get_group` in `src/servers/web/web_server.py`. |
| PUT | `/api/v1/admin/groups/{group_id}` | Handler `api_admin_update_group` in `src/servers/web/web_server.py`. |
| DELETE | `/api/v1/admin/groups/{group_id}` | Handler `api_admin_delete_group` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/api-keys` | Handler `api_admin_api_keys` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/admin/api-keys` | Handler `api_admin_create_api_key` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/api-keys/{api_key_id}` | Handler `api_admin_get_api_key` in `src/servers/web/web_server.py`. |
| PUT | `/api/v1/admin/api-keys/{api_key_id}` | Handler `api_admin_update_api_key` in `src/servers/web/web_server.py`. |
| DELETE | `/api/v1/admin/api-keys/{api_key_id}` | Handler `api_admin_delete_api_key` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/metadata/text` | Handler `api_admin_metadata_text` in `src/servers/web/web_server.py`. |
| PUT | `/api/v1/admin/metadata/text` | Handler `api_admin_metadata_text_update` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/admin/metadata/records/{table_name}` | Handler `api_admin_metadata_record_get` in `src/servers/web/web_server.py`. |
| PUT | `/api/v1/admin/metadata/records/{table_name}` | Handler `api_admin_metadata_record_put` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/jobs` | Handler `api_jobs` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/jobs/sync` | Handler `api_jobs_sync` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/jobs/{job_id}` | Handler `api_job_detail` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/jobs/{job_id}/result` | Handler `api_job_result` in `src/servers/web/web_server.py`. |
| DELETE | `/api/v1/jobs/{job_id}` | Handler `api_job_delete` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/jobs/{job_id}/rerun` | Handler `api_job_rerun` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/jobs/{job_id}/stop` | Handler `api_job_stop` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/history` | Handler `api_history` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/logs` | Handler `api_logs` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/logs/clear` | Handler `api_logs_clear` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/activity` | Handler `api_activity` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/config` | Handler `api_config` in `src/servers/web/web_server.py`. |
| GET | `/openapi.json` | Handler `openapi_spec` in `src/servers/web/web_server.py`. |
| GET | `/openapi.json.old` | Handler `openapi_spec_old_minimal` in `src/servers/web/web_server.py`. |
| GET | `/api/v1/tables` | Handler `api_tables` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/query` | Handler `api_query` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/query-sync` | Handler `api_query_sync` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/stop` | Handler `api_stop` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/context/update` | Handler `api_context_update` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/context/rebuild/{table_name}` | Handler `api_context_rebuild_table` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/context/rebuild_database_metadata` | Handler `api_context_rebuild_database_metadata` in `src/servers/web/web_server.py`. |
| POST | `/api/v1/context/rebuild_system_context` | Handler `api_context_rebuild_system_context` in `src/servers/web/web_server.py`. |
| GET | `/` | Handler `root` in `src/servers/api/v1/api_server.py`. |
| POST | `/query` | Handler `query` in `src/servers/api/v1/api_server.py`. |
| GET | `/context` | Handler `get_context` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/metadata` | Handler `get_context_metadata` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/validate` | Handler `validate_full_context` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/validate/database` | Handler `validate_database_context` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/validate/keywords` | Handler `validate_keywords` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/validate/system_context` | Handler `validate_system_context` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/validate/semantic` | Handler `validate_semantic_interpretation` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/validate/{table_name}/{field_name}` | Handler `validate_field` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/validate/{table_name}` | Handler `validate_table` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/full` | Handler `get_full_context` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/system_summary` | Handler `get_system_context_summary` in `src/servers/api/v1/api_server.py`. |
| GET | `/context/raw` | Handler `get_context_raw` in `src/servers/api/v1/api_server.py`. |
| GET | `/lessons` | Handler `get_lessons` in `src/servers/api/v1/api_server.py`. |
| POST | `/context/rebuild/{table_name}` | Handler `rebuild_table` in `src/servers/api/v1/api_server.py`. |
| POST | `/context/rebuild` | Handler `rebuild_all_tables` in `src/servers/api/v1/api_server.py`. |
| POST | `/history/clear` | Handler `clear_history` in `src/servers/api/v1/api_server.py`. |
| GET | `/history` | Handler `get_history` in `src/servers/api/v1/api_server.py`. |
| GET | `/tests/auth/run` | Handler `run_auth_tests` in `src/servers/api/v1/api_server.py`. |
| GET | `/tests/auth/status` | Handler `get_auth_test_status` in `src/servers/api/v1/api_server.py`. |

## Example Request
```bash
curl -H "Authorization: Bearer your-api-key" http://localhost:8083/health
```

## Example Response
```json
{
  "ok": true,
  "result": {
    "status": "healthy"
  }
}
```


<!-- W28C-1710a recovery: full content from archive/2026-06-12/API_SERVER.md (archived sha256=a5c333fa6db2, 43 lines) -->

## Recovered domain content — `archive/2026-06-12/API_SERVER.md` (43 lines)

_This section carries forward the full content of the archived predecessor doc verbatim. Topic checklist + SHA256 chain in `cloud-dog-ai-platform-standards/working/evidence/W28C-1710a/per-doc/sql-agent-mcp-server/API_SERVER.md.topics.tsv`. Archive contents are unchanged (sha256 stable)._

# API Server Documentation (REST)

Last updated: 2026-03-08

## Role

The API server is the authoritative backend. Web, MCP, and A2A are proxy/adapter surfaces to this API contract.

## Lifecycle and Readiness

- Start/stop via `./server_control.sh`.
- API may bind before full readiness while context is building.
- Query paths must enforce non-ready semantics until context build completes.

## Authentication

- API key header: `X-API-Key`
- Public endpoints are limited (for example `/health`)

## Core Behaviors

1. Job-based query flow (`/query`, `/jobs/{id}`)
2. Sync query flow (`/query-sync`) when enabled
3. Context lifecycle (`/context/*`)
4. Schema/table inspection (`/tables`)
5. Admin metadata and rebuild operations

## Operations

```bash
./server_control.sh --env private/env-<profile> start api
./server_control.sh --env private/env-<profile> restart api
./server_control.sh --env private/env-<profile> stop api
```

## Primary Contract Tests

- `tests/integration/IT2.10_CrossInterfaceEquivalence/`
- `tests/integration/IT2.11_CrossInterfaceJobLifecycle/`
- `tests/integration/IT2.12_CrossInterfaceErrorContracts/`
- `tests/integration/IT2.13_CrossInterfaceFormatting/`
- `tests/integration/IT2.19_ApiEndpointCoverage/`
- `tests/integration/IT2.20_ContextAdminCoverage/`
