# Agent Lessons — sql-agent-mcp-server

## Central Programme Lesson Authority

The canonical programme lessons are in `/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-platform-standards/AGENT-LESSONS.md`. This repository file is a service-specific overlay only. If this file conflicts with the central programme file, the central file wins.

Before project work, every agent must read the central `RULES.md`, central `AGENT-LESSONS.md`, `AGENT-BOOTSTRAP-DIRECTIVE.md`, the live `AGENT-DISPATCH-TABLE.md`, the exact lane instruction, and this overlay. Do not copy central rules here; add only service-specific deltas and feed reusable lessons back to the central file.


## Platform Alignment (Binding - 2026-06-01)

- Project lessons extend but never override `/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-platform-standards/RULES.md`, `/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-platform-standards/AGENT-LESSONS.md`, or `/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-platform-standards/AGENT-BOOTSTRAP-DIRECTIVE.md`.
- Read those three platform files, this file, and instruction-specific docs before project work; report PRE-FLIGHT proof.
- Every lane must fill the CONTRACT EVIDENCE SELF-REJECTION GATE and Evidence Matrix. Any NO row means `HAVE_ALL_REQUIREMENTS_BEEN_MET: NO` or a truthful blocked return.
- In fix/remediation lanes, if a required test fails and the fix is inside the target repo, fix it. "Pre-existing" is only a baseline classifier, not an escape hatch.
- No Vault writes without explicit per-action user authorization; no SSH/firewall/live-container code or config hotfixes; no coordinator-owned state mutation unless assigned.
- Local-Docker-First and Clean Git Before Deploy apply to runtime/deploy work; source, Docker, Terraform, and package-publication mutations require quoted coordinator authorization.

**Purpose:** Service-specific lessons learned from agent instructions. Read this BEFORE starting any work on this service. See also the central `AGENT-LESSONS.md` in `cloud-dog-ai-platform-standards` for platform-wide lessons.

---

## Code

### 1. WEB PROXY AUTH BUG — CONFIG-BASED ADMIN FALLBACK REQUIRED

**What happened (W28A-591):** WebUI query submission returned "Authenticated Web user not found". The web proxy forwards `X-Request-User: admin` to the API, but `_require_query_execute_permission()` in `start_api_server.py` looked up "admin" in the user DATABASE. The `admin` user is a config-based web credential, not a database user.

**Root cause:** `_require_admin()` (line 3643) had a fallback to `config.get("web_server.username")` for config-based admin users, but `_require_query_execute_permission()` (line 3666) did NOT have this fallback.

**Fix applied (W28A-591):**
```python
# In _require_query_execute_permission(), after forwarded_user lookup fails:
configured_web_admin = str(config.get("web_server.username") or "").strip()
if forwarded_username == configured_web_admin:
    request.state.user = SimpleNamespace(
        id=forwarded_username, username=forwarded_username, is_system_admin=True,
    )
    request.state.api_key = None
    return
```

**File:** `start_api_server.py` around line 3674.

**Rule:** Any new API endpoint that checks the forwarded web user (`X-Request-User` header when `X-Request-Source: webui`) MUST include the config-based admin fallback. The web admin user is NOT in the database — it's a config credential from `web_server.username`.

### 2. WEB PROXY TIMEOUT MUST MATCH LLM LATENCY

**What happened (W28A-591):** Query submitted via WebUI showed "Loading a submitted query result..." permanently. The web proxy's httpx timeout was 30s (default) but the LLM takes 90-270s to generate SQL.

**Root cause:** `web_server.py` line 709-710:
```python
proxy_timeout = self.config.get("web_server.proxy_timeout_seconds") or self.config.get("api_server.request_timeout")
proxy_timeout = float(proxy_timeout) if proxy_timeout else 30.0
```
`web_server.proxy_timeout_seconds` was not configured, and the fallback chain resolved to 30.0s.

**Fix applied (W28A-591):** Added to `defaults.yaml`:
```yaml
web_server:
  proxy_timeout_seconds: 480  # Must exceed LLM response time
```

**Rule:** The `proxy_timeout_seconds` MUST be >= the LLM query timeout. On preprod with qwen3:14b, queries take 90-270s. The timeout is set to 480s. If you change the LLM or add a slower model, update this value.

### 3. A2A SERVER WAS REPLACED — DO NOT USE WEBSOCKET BESPOKE SERVER

**What happened (W28A-556):** The original A2A server was a bespoke WebSocket implementation (`websockets.serve()`) that rejected POST requests before the handler could process them. It was replaced with the platform-standard FastAPI implementation using `cloud_dog_api_kit.create_app()` + `create_a2a_card_router()`.

**Rule:** The A2A server at `src/servers/a2a/a2a_server.py` MUST use `cloud_dog_api_kit.a2a.card.create_a2a_card_router()`. Do NOT revert to the WebSocket implementation.

### 4. `fastapi>=0.130` IS REQUIRED

**What happened (W28A-556):** `requirements.txt` pinned `fastapi==0.115.12`, which lacked `PYDANTIC_V2` required by `cloud_dog_api_kit` 0.2.4.

**Rule:** Do not pin FastAPI below 0.130. Use `fastapi>=0.130`.

### 5. PLATFORM STORAGE WRAPPER EXISTS — USE IT

**What happened (W28A-597):** 53 bespoke file I/O calls (`open()`, `Path()`, `shutil.copy2()`, `os.path.exists()`) were found in `start_api_server.py`. A platform storage wrapper already existed at `src/utils/platform_storage.py` backed by `cloud_dog_storage.LocalStorage`.

**Rule:** For ALL file I/O in this service, use `from src.utils import platform_storage`:

| Bespoke | Platform |
|---|---|
| `open(path, 'r').read()` | `platform_storage.load_text(path)` |
| `open(path, 'w').write(text)` | `platform_storage.store_text(path, text)` |
| `json.load(open(path))` | `platform_storage.read_json(path)` |
| `json.dump(data, open(path, 'w'))` | `platform_storage.write_json(path, data)` |
| `os.path.exists(path)` | `platform_storage.exists(path)` |
| `Path(x).exists()` | `platform_storage.exists(str(x))` |
| `shutil.copy2(src, dst)` | `platform_storage.copy_path(src, dst)` |
| `shutil.rmtree(path)` | `platform_storage.delete_path(path, missing_ok=True)` |
| `os.makedirs(path, exist_ok=True)` | `platform_storage.ensure_dir(path)` |
| `Path(x) / y` | `platform_storage.join(x, y)` |
| atomic file write | `platform_storage.replace_text(path, content)` |
| `open(path, 'w').close()` | `platform_storage.store_text(path, "")` |

**Exceptions (do NOT migrate):** `sys.path.insert(Path(__file__))`, `Path("/.dockerenv").exists()`, `shutil.disk_usage()`, `init_default_store(Path(...))`, TLS cert checks.

### 6. cloud_dog_llm v0.2.1 — QWEN3 THINKING LOOP FIX

> See central AGENT-LESSONS.md §6.107 for the cross-service rule on `cloud_dog_llm` version pinning and the 0.2.1 thinking-loop fix.

**What happened (W28A-597):** qwen3:14b was returning empty responses or taking 90-270s because Ollama's thinking mode was ON by default. `cloud_dog_llm` v0.2.1 sends `"think": False` to the Ollama API, fixing this.

**Rule:** Always use `cloud-dog-llm>=0.2.1`. The Dockerfile pins this:
```dockerfile
"cloud-dog-llm>=0.2.1" \
```
If queries are slow or return empty content, check the `cloud_dog_llm` version first:
```bash
docker -H server0.viewdeck.com exec sqlagent0.app.vpc0.cloud-dog.net pip show cloud-dog-llm | grep Version
```

### 7. `start_api_server.py` IS ~9000 LINES — NAVIGATE BY FUNCTION

This file is monolithic. Key sections by line range (approximate — shifts with edits):

| Range | Content |
|---|---|
| 1-400 | Imports, config loading, env file parsing, sys.path setup |
| 400-1000 | Store init, health endpoint, startup/rotation, backup logic |
| 1000-2000 | Context management, validation, system context |
| 2000-3700 | API endpoints (query, tables, admin), OpenAPI, PID management |
| 3700-4000 | Auth helpers (`_require_admin`, `_require_query_execute_permission`), metadata |
| 4000-7000 | Admin endpoints (users, groups, API keys, profiles), context operations |
| 7000-8000 | Table operations (add, remove, collate from artefact) |
| 8000-8600 | Log endpoints, auto-injection stats, suppression |
| 8600-9000 | Validation endpoint, TLS config, uvicorn startup |

### 8. TWO AUTH PATTERNS — WEB USER vs API KEY

The API has two authentication paths:
1. **API key** (`X-API-Key` header) — used by MCP, A2A, external clients. Verified by `verify_api_key` dependency.
2. **Web user** (`X-Request-User` + `X-Request-Source: webui`) — forwarded by web proxy. Must be looked up in user DB OR matched against `config.get("web_server.username")` for config-based admin.

Any new endpoint that uses `Depends(verify_api_key)` works for API clients. Any endpoint that also needs to work from the WebUI must handle the `X-Request-User` forwarding — see lesson 1 for the pattern.

---

## Test Environment

### 9. PREPROD CREDENTIALS

**Source:** Vault at `dev.services.sqlagent0`
- Username: `admin`
- Password: `OrangeRiverTable`

Same as expert-agent. Resolved-secrets env file may be stale — always check Vault.

### 10. SERVICE TAKES 60-80s TO BECOME READY

After container start, the API server needs time to:
1. Connect to database
2. Load 55 tables from the connected database
3. Build context for all tables
4. Connect to LLM

Poll health until `ready=true` and `tables=55`:
```bash
curl -sk https://sqlagent0.cloud-dog.net/api/health | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['ready'], d['tables'])"
```

**Rule:** Do NOT run Playwright tests until `ready=true`. The WebUI will show "Authenticated Web user not found" or "STATUS: starting" if you test too early.

### 11. LLM QUERY LATENCY

**Before cloud_dog_llm v0.2.1:** qwen3:14b took 90-270s due to thinking loop. Queries often timed out.

**After v0.2.1 fix:** `think: False` sent to Ollama. Queries should complete in 10-60s depending on complexity.

**Rule:** If queries are still slow (>60s), check:
1. `cloud_dog_llm` version is >=0.2.1
2. LLM server health: `curl -sk https://llm2.cloud-dog.net/api/tags`
3. The web proxy timeout (`proxy_timeout_seconds: 480` in defaults.yaml)

For Playwright testing, use sync mode ("Wait for completion" checked) and wait up to 120s. If the Execution summary stays on "Loading...", the proxy timeout may still be too short.

### 12. UNIT TESTS — 17 PRE-EXISTING FAILURES

As of W28A-597, the unit test suite has 17 pre-existing failures:
- `UT1.7_AuthSuite` — IDAM bootstrap tests
- `UT1.8_WebServerSecurity` — CORS, audit, proxy header tests
- `UT1.10_A2AServerSecurity` — A2A config validation (old WebSocket expectations)
- `UT2.3_LLMService` — LLM service mock tests
- `UT2.8_DatabaseManager` — DB compat tests

**Rule:** When running regression tests after a change, compare against this baseline. If your change introduces NEW failures in a DIFFERENT test module, that's a regression. If the same 17 fail, record that fact as baseline evidence only. Under platform §6.81, the baseline does not excuse a fix/remediation lane whose active instruction requires those tests or surfaces to be green.

```bash
# Run and check
pytest tests/unit/ -q --tb=short --env tests/env-AT --ignore=tests/unit/UT1.10_A2AServerSecurity 2>&1 | tail -5
# Expected: ~189 passed, ~17 failed, ~18 skipped
```

### 13. LOGIN FORM SELECTORS

```python
# By name
page.fill('input[name="username"]', 'admin')
page.fill('input[name="password"]', 'OrangeRiverTable')

# By ID
page.fill('#loginUsername', 'admin')
page.fill('#loginPassword', 'OrangeRiverTable')

# By label
page.get_by_label("Username").fill("admin")
page.get_by_label("Password").fill("OrangeRiverTable")
```

Button: `page.click('button[type="submit"]')` — text is "Sign in".

**Note:** `input[name="username"]` may timeout if the page hasn't fully rendered. Use `get_by_label` as fallback, or add explicit `page.wait_for_timeout(3000)` after `page.goto()`.

---

## Infrastructure

### 14. ALLOCATED PORTS FOR THIS SERVICE

| Server | Port |
|--------|------|
| API    | 8040 |
| Web    | 8041 |
| MCP    | 8042 |
| A2A    | 8043 |

Container internal ports: 8080 (web), 8081 (mcp), 8082 (a2a), 8083 (api).

### 15. TERRAFORM LOCATION

```
/opt/iac/cloud-dog-repo/terraform/server0.viewdeck.com/27 MLAgents/sqlagent_containers.tf.json
```

Deploy: `cd "/opt/iac/cloud-dog-repo/terraform/server0.viewdeck.com/27 MLAgents" && terraform apply -auto-approve -target=docker_container.sqlagent0`

### 16. DATABASE: 55 TABLES WITH REAL DATA

The preprod database has 55 tables with real data:
- `countries` (255 rows, 7 columns)
- `cancer_incidence` (186 rows)
- `corruption_perceptions_index` (194 rows)
- `annual_vacation_days` (189 rows)
- `api_keys`, `users`, `groups` (IDAM tables)
- And many more

The Tables page (`/tables`) shows all 55 with row counts and column counts.

### 17. DO NOT REBUILD/REDEPLOY WHILE ANOTHER INSTRUCTION IS RUNNING

**What happened (W28A-591):** Rebuilding and redeploying the sql-agent container while W28A-597 was running a platform adoption migration caused conflicts and 404 errors.

**Rule:** Before any Docker rebuild, push, or Terraform apply on sql-agent, check with the user if any other agent instructions are currently operating on this service. Multiple agents modifying the same container simultaneously causes unpredictable failures.

### 18. GITEA IS PROHIBITED FOR AGENTS — USE INTERNAL PYPI FOR PUBLISHING

**What happened (rule alignment after W28A-643/W28A-691):** Older sql-agent notes said agents could publish platform packages to Gitea so Docker builds could consume them. That guidance is now explicitly forbidden by platform RULES.md §3.2.0 and central lesson D10.

**Rule:** Agents NEVER publish to, push to, or otherwise interact with Gitea. If a Dockerfile still references Gitea as a read-only package source, that is a cdci concern and not an agent action. For local package publishing, use `pypi.cloud-dog.net` only, with Vault credentials from `dev.repository.pypi`.

**Practical consequence:** Do not add new Gitea instructions to this repo. If a package version is missing from the source that a Docker build consumes, record that as a packaging/deployment dependency issue instead of pushing a manual Gitea release.

### 19. `prompts/` DIRECTORY MUST EXIST FOR DOCKER BUILD

**What happened (W28A-597):** `docker-build.sh` failed with `"/prompts": not found` because the Dockerfile `COPY prompts ./prompts` expected a `prompts/` directory that didn't exist.

**Rule:** If Docker build fails with a missing directory, create it:
```bash
mkdir -p prompts && touch prompts/.gitkeep
```

### 20. DEPLOY SEQUENCE

```bash
# 1. Build
cd /opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server
bash docker-build.sh

# 2. Verify packages in image
docker run --rm --entrypoint pip cloud-dog/sql-agent-mcp-server:latest show cloud-dog-llm cloud-dog-storage

# 3. Push
docker push registry.cloud-dog.net:443/cloud-dog/sql-agent-mcp-server:latest

# 4. Deploy
cd "/opt/iac/cloud-dog-repo/terraform/server0.viewdeck.com/27 MLAgents"
terraform apply -auto-approve -target=docker_container.sqlagent0

# 5. Wait for ready
for i in $(seq 1 18); do
  curl -sk https://sqlagent0.cloud-dog.net/api/health | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('ready'), d.get('tables'))"
  sleep 10
done

# 6. Verify package version on preprod
docker -H server0.viewdeck.com exec sqlagent0.app.vpc0.cloud-dog.net pip show cloud-dog-llm | grep Version
```

---

## Architecture

### 21. WEB SERVER PROXIES ALL API CALLS

The Web UI never calls the API directly. All API calls go through the web server proxy:
```
Browser → Web Server (/api/query) → API Server (/query)
Browser → Web Server (/api/jobs)  → API Server (/jobs)
Browser → Web Server (/api/tables) → API Server (/tables)
```

The web server injects:
- `X-API-Key` — server-side API key (never exposed to browser)
- `X-Request-Source: webui` — identifies the request as coming from the web UI
- `X-Request-User: <username>` — the authenticated web session user

### 22. SIDEBAR NAVIGATION STRUCTURE

```
CORE: New Query, Jobs, Data Context, Tables
OPERATIONS: Dashboard, Logs, Config, API Docs
ADMIN: RBAC, Users, Groups, API Keys
DIAGNOSTICS: MCP Test, A2A Test
```

### 23. QUERY EXECUTION FLOW

1. User types natural language question in Query console
2. "Wait for completion" checkbox controls sync vs async
3. Web proxy calls `/query-sync` (sync) or `/query` (async)
4. API server sends question to LLM (qwen3:14b) via `cloud_dog_llm` for SQL generation
5. LLM generates SQL using table context (55 tables metadata)
6. SQL is executed against the database
7. Results returned as JSON with `success`, `sql`, `answer`, `row_count`

**Critical:** `cloud_dog_llm>=0.2.1` must be installed — it sends `think: False` to Ollama preventing the qwen3 thinking loop.

### 24. PLATFORM PACKAGES ADOPTED

| Package | Status | Notes |
|---|---|---|
| `cloud_dog_config` | Adopted | Config loading, Vault resolution |
| `cloud_dog_logging` | Adopted | Structured JSON logging, audit integrity |
| `cloud_dog_api_kit` | Adopted | FastAPI app creation, A2A card router, request logging |
| `cloud_dog_idam` | Adopted | User/group/API key management |
| `cloud_dog_db` | Adopted | Database connection management |
| `cloud_dog_jobs` | Adopted | Background job queue |
| `cloud_dog_llm` | Adopted (v0.2.1) | LLM calls to Ollama with `think: False` fix |
| `cloud_dog_cache` | Adopted | Caching layer |
| `cloud_dog_storage` | Adopted (v0.1.1) | File I/O via `src/utils/platform_storage.py` wrapper |

### 25. FILE I/O LAYER

All file operations go through `src/utils/platform_storage.py` which wraps `cloud_dog_storage.LocalStorage("/")`. This provides:
- Consistent path resolution (`resolve_path`)
- Atomic writes (`replace_text`, `replace_blob`)
- JSON helpers (`read_json`, `write_json`)
- Directory operations (`ensure_dir`, `list_dir`)
- Copy/delete (`copy_path`, `delete_path`)

The wrapper was created during W28A-597. Do NOT bypass it with raw `open()` or `Path()` calls.

### 26. WEBUI LOGGING SURFACES SHARE ONE LOG EXPLORER

**What happened (W28A-643):** The SQL Agent WebUI logging compliance work replaced the older split log widgets with a single shared `LogExplorer` built on `@cloud-dog/ui` `DataTable`. Both Dashboard recent activity and the dedicated Logs page now depend on that component.

**Rule:** Treat Dashboard and Logs as one logging surface implemented in two places. Any change to displayed columns, log parsing, source selection, bulk actions, or search behavior must be validated on both [StatusPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/StatusPage.tsx) and [LogsPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/LogsPage.tsx), because both render [LogExplorer.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/components/LogExplorer.tsx).

---

## Related Projects

- **UI Monorepo:** `/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/`
- **UI Dist Vendor:** `vendor/sql-agent-ui-dist` (copy monorepo build here before Docker build)
- **Platform Standards:** `/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-platform-standards/`
- **Platform LLM Source:** `/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-platform-standards/packages/backend/platform-llm/` (v0.2.1 wheel in `dist/`)
- **Shared UI Package:** `@cloud-dog/ui` (DataTable, EntityDialog, etc.)
- **Platform API Kit:** `cloud_dog_api_kit` (A2A card router, CORS, health)
- **Platform Storage:** `cloud_dog_storage` (LocalStorage backend, used via `src/utils/platform_storage.py`)
- **Terraform:** `/opt/iac/cloud-dog-repo/terraform/server0.viewdeck.com/27 MLAgents/sqlagent_containers.tf.json`
- **Registry:** `registry.cloud-dog.net:443/cloud-dog/sql-agent-mcp-server:latest`
- **Preprod:** `sqlagent0.cloud-dog.net` (container: `sqlagent0.app.vpc0.cloud-dog.net`)
- **Database:** MySQL at `db1.app.vpc0.cloud-dog.net` (55 tables, credentials in Vault at `dev.databases`)
- **LLM:** `llm2.cloud-dog.net` (Ollama, qwen3:14b — requires `cloud_dog_llm>=0.2.1`)
- **Gitea PyPI:** `https://gitea.cloud-dog.net/api/packages/Cloud-Dog-External/pypi/simple` (anonymous, used in Dockerfile)
- **Internal PyPI:** `https://pypi.cloud-dog.net/simple` (authenticated, used for local pip install)

---

## W28A-623 Addendum

### 26. AUTH FALLBACK PRINCIPALS CAN BE STRINGS

**What happened (W28A-623):** `tests/system/ST1.13_AuditTrail/test_audit_log_created_for_query_execution` failed with `AttributeError: 'str' object has no attribute 'id'` because the auth fallback path can place a plain string such as `"system"` on `request.state.user`.

**Rule:** Any auth or audit helper that reads the request principal MUST tolerate `User` objects and plain strings. `src/auth/permissions.py` and `src/utils/audit_logger.py` now handle string principals explicitly. Do not add new code that assumes `.id` always exists.

### 27. WEB READINESS EXPECTS `status: "healthy"`

**What happened (W28A-623):** `tests/system/ST1.2_WebServerReadiness` failed because the package health router returned `{"status":"ok"}` while the SQL Agent readiness contract expects `{"status":"healthy"}`.

**Rule:** On this service, the Web surface must preserve the local `/health`, `/ready`, `/live`, and `/status` handlers after any `cloud_dog_api_kit` router wiring. Do not rely on the package-default Web health payload here without checking the system tests.

### 28. MCP `/messages` MUST ENFORCE AUTH FOR `tools/list`

**What happened (W28A-623):** `tests/system/ST1.3_MCPServerReadiness` failed because `tools/list` was left in a public-method allowlist and returned `200` without a client API key.

**Rule:** When `require_client_api_key=true`, do not special-case `tools/list` as public on the SSE MCP server. The readiness suite expects unauthenticated `/messages` access to fail.

### 29. A2A READINESS CLIENT CONNECTS TO WEBSOCKET ROOT

**What happened (W28A-623):** `tests/system/ST1.4_A2AServerReadiness` connected to `ws://host:port` with no extra path. The server only exposed `/ws` or rejected the handshake too early, so readiness never completed.

**Rule:** The A2A websocket server for this repo must accept root-path websocket connections as well as named websocket routes, then apply auth at action time. Reject missing client credentials with an explicit websocket close from inside the accepted session instead of blocking the handshake.

### 30. DOCKER BRIDGE DNS CAN FAIL FOR LOCAL SQL-AGENT SMOKE

**What happened (W28A-623):** The built image failed local bridge-network smoke because `db1.app.vpc0.cloud-dog.net` did not resolve inside the container. The same image worked immediately on `--network host`.

**Rule:** For local built-image validation in this environment, prefer host-network smoke if bridge-mode DNS cannot resolve the database host. Record the reason in the report instead of masking it.

### 31. LOCAL DOCKER METADATA WRITES NEED `/app/private`

**What happened (W28A-633):** `PUT /admin/metadata/text` returned `500` in local Docker with `Failed to write metadata_uri: [Errno 13] Permission denied: '/app/private'`. The configured `db.metadata_uri` is `./private/metadata.md`, but the image did not create `/app/private`, and the runtime user could not create it under root-owned `/app`.

**Rule:** If the Docker profile writes metadata or other admin-managed content under `./private`, the image must create `/app/private` as a runtime-writable directory before startup. For local Docker parity, also bind-mount `./private:/app/private` so the container sees the same metadata path as local development.

### 32. LOCAL DOKER PROFILE CONFLICTS WITH MANAGED-STACK TESTS

**What happened (W28A-633):** Broad IT suites such as `IT2.1_MCPProtocol`, `IT2.2_A2AProtocol`, and `IT2.23_ConfigCrudParity` failed under `tests/env-local-docker-server` because those tests intentionally call `server_control.sh start-all`, while the managed Docker stack was already occupying ports `8040-8043`.

**Rule:** Do not use `tests/env-local-docker-server` for suites that expect to launch their own managed local processes. Use the Docker profile for live-stack validation and use the standard UT/IT/AT env profiles for suites that own process lifecycle.

### 33. DOCKER LOG VALIDATION MUST USE THE BUILT-IN PLATFORM-LOGGING OVERRIDE

**What happened (W28A-633):** Local `.venv` validation showed corrected audit actors and linked IDs, but Docker still emitted stale `http.*` entries with object repr roles and no `user_agent` until the build explicitly installed the local vendored `platform-logging` package.

**Rule:** When validating shared logging fixes in local Docker, do not assume the container will pick up local package edits. Vendor the updated shared package into the image or the Docker evidence will lag behind the source-tree fix.

### 34. ADMIN AUDIT EVENTS MUST TARGET THE MUTATED RESOURCE, NOT THE ROUTE PATH

**What happened (W28A-643):** The WebUI log compliance work proved that admin create/update/delete events were being emitted, but the audit `target` was the endpoint path instead of the actual user/group/API-key/profile being changed. That meant the new DataTable log explorer could not show correct NIST AU-3 target identity for CRUD actions even though the request itself succeeded.

**Rule:** For admin mutation audit helpers in this repo, always emit `Target(type=<resource_type>, id=<resource_id>, name=<resource_name>)` that names the created/updated/deleted entity. Route-path targets are not sufficient for compliance or for WebUI CRUD log review.

### 35. PREPROD COOKIE-AUTH WEBUI HTTP TESTS MAY NEED `/web/api/*`, NOT PUBLIC `/api/*`

**What happened (W28A-643):** Browser login on `https://sqlagent0.cloud-dog.net` succeeded, but HTTP helper tests that called `/api/logs` failed with `401 Missing credentials`. The reason was not broken auth; preprod publishes the cookie-authenticated Web proxy under `/web/api/*`, while the public `/api/*` surface is the API server and still expects API-key auth.

**Rule:** When writing or debugging HTTP-based WebUI tests, detect the live published auth-status path first and then target the matching proxy prefix. The shared helper in `tests/application/AT2_SHARED_WEB_HELPER.py` now auto-detects `/api/auth/status` versus `/web/api/auth/status`; do not hardcode origin-relative `/api/*` in new WebUI HTTP tests.

### 36. LOGGING REGRESSION COVERAGE SHOULD BE A TARGETED PREPROD SLICE

**What happened (W28A-643 closure):** The full application suite was not the right validation tool for the log-explorer change. The highest-signal rerun was the preprod slice covering the changed surfaces:
- `AT2.7_WebUILogs`
- `AT_WEBUI_Operations -k t10`
- `AT_WEBUI_Forensic -k 's8_logs_preprod or s10_user_crud_preprod or s11_group_crud_preprod or s12_api_key_crud_preprod'`

**Rule:** For future WebUI logging changes in this service, rerun the logging-focused preprod slice first. That combination covers direct log endpoint access, DataTable log-explorer behavior, and browser CRUD-to-audit visibility without paying the cost of unrelated query/context/admin suites.

### 37. API KEYS AND CONFIG PROFILES HAVE DIFFERENT BROWSER LIFECYCLES THAN USERS

**What happened (W28A-643 evidence):** The evidence capture initially treated every admin entity as create/edit/delete, but the current SQL Agent WebUI does not expose those same lifecycle controls for every entity. API keys support create and revoke. Config profiles support add and delete in the current UI, with no edit control on the page.

**Rule:** Match evidence and test expectations to the actual browser lifecycle exposed by the current UI:
- Users: create, edit, delete
- Groups: create, edit, delete
- API keys: create, revoke
- Config profiles: add, delete

Do not fabricate an "edit" step where the UI has no control for it.

### 38. LOCAL SQL-AGENT MAY STAY IN `starting` DURING LONG CONTEXT ENRICHMENT EVEN AFTER TABLE DISCOVERY COMPLETES

**What happened (W28A-643 local validation):** After the rebuilt local stack came back, `/health` showed `tables_completed: 48/48` and `eta_seconds: 0` but the API still remained `status: "starting"` and `ready: false` during the final enrichment phase. That made immediate reruns of browser evidence noisy and misleading.

**Rule:** For local evidence after a rebuild, trust the actual `ready` flag rather than the table counts alone. If local remains in a genuine long-running enrichment cycle, prefer stable preprod evidence over forcing local reruns and then misclassifying the delay as a test regression.

### 39. SQL-AGENT DOCKER BUILD HAS LARGE CONTEXT TRANSFER TIME

**What happened (W28A-668):** `docker buildx` took 8+ minutes on context transfer before starting pip install layers. The `tee` output buffer masked progress — output file stayed 0 bytes until build completed. This looks like a hang but is normal for this repo's large context.

**Rule:** The sql-agent Docker build takes 10-15 minutes total. If the build appears stuck with 0 output, wait — the `tee` buffer will flush when the build completes. Check `docker images` for a fresh image timestamp rather than watching the log.

### 40. BESPOKE MODEL CLASS RENAMES (W28A-718)

Bespoke model classes (User, Group, APIKey, UserDB) renamed to AgentUser, AgentGroup, AgentApiKey, ServiceDatabase (W28A-718). Re-exported as original names via user.py, group.py, api_key.py for backward compatibility. Scanner flags class definitions matching class User: etc.

### 41. MCP TOOL AUDIT LOGGING (W28A-739)

MCP tool audit logging added to mcp_server_sse.py (W28A-739). Every tools/call emits audit entry with redacted parameters via get_logger("sql_agent.mcp.audit").

### 42. TWO LEGITIMATE MCP TRANSPORTS

MCP server has two transports: stdio (mcp_server.py, 309 LOC) using mcp.types, and SSE (mcp_server_sse.py, 856 LOC) using FastMCP. Both are legitimate.

### 43. UNIT TEST BASELINE

227 passed, 18 skipped is the baseline. Tests require --env tests/env-UT.

### 44. DOMAIN COMPAT LAYER

domain_compat.py wraps cloud_dog_idam domain models with sql-agent-specific fields (id, groups, group_admin_for, failed_login_attempts, etc.).

---

## W28A-867 Addendum

### Code

### 45. SQL-AGENT WEB SERVER MUST HAVE A FINAL SPA FALLBACK

**What happened (W28A-867):** Preprod `https://sqlagent0.cloud-dog.net/dashboard` and other deep links returned `{"detail":"Not Found"}` because the web server only served a hand-listed subset of browser routes.

**Root cause:** `src/servers/web/web_server.py` had explicit handlers for a few routes such as `/jobs`, `/context`, `/tables`, `/logs`, `/config`, `/docs`, `/mcp`, `/a2a`, and `/admin`, but no final `/{path:path}` fallback for browser routes. Any new React route not manually added could fall through to FastAPI `404`.

**Rule:** The SQL Agent web server MUST keep a final SPA catch-all route that:
- serves `index.html` for non-reserved browser routes
- does NOT shadow service endpoints such as `api`, `auth`, `health`, `ready`, `live`, `assets`, `web`, `runtime-config.js`
- serves real static files for dotted asset paths when present

**Reference:** `src/servers/web/web_server.py` around lines 1717-1762.

### 46. BROWSER ENTRY ROUTES MUST SERVE THE SPA SHELL, NOT SERVER-SIDE AUTH REDIRECTS

**What happened (W28A-867):** The instruction’s mandatory curl checks required `/`, `/query`, and `/settings` to return HTML. The previous web server behavior redirected `/` and `/ui` to `/home` or `/login`, and several browser routes returned server-side `302` redirects when no session was present.

**Rule:** For SQL Agent browser routes, the web server should serve the SPA shell and let the React app plus cookie-auth layer decide what to show. Do not reintroduce server-side auth redirects for browser entry/deep-link routes unless the instruction explicitly requires them.

**Reference:** `src/servers/web/web_server.py` around lines 859-912.

### 47. HAND-MAINTAINED SPA ROUTE LISTS ARE A REGRESSION TRAP

**What happened (W28A-867):** The React app already had routes such as `/query`, `/settings`, `/dashboard`, `/api-docs`, `/mcp-console`, and `/a2a-console`, but the web server route list lagged behind that UI contract.

**Rule:** Do not try to keep SPA hosting correct by continually adding one more explicit backend route for each frontend page. The backend should host the SPA generically, and the frontend router should own page routing.

**Cross-check:** Compare against `cloud-dog-ai-ui-monorepo/apps/sql-agent/src/routes/App.tsx` before assuming the backend list is complete.

### 48. `WebApiProxy` ADOPTION IS NOT ENOUGH UNLESS THE DEPLOYED IMAGE HAS THE RIGHT PACKAGE VERSION

**What happened (W28A-867):** The code already imported `cloud_dog_api_kit.web.proxy.WebApiProxy`, but the local Docker image still installed `cloud-dog-api-kit 0.2.4`, which does not contain `cloud_dog_api_kit.web`.

**Rule:** When this service depends on `WebApiProxy`, the build inputs must pin `cloud-dog-api-kit==0.4.1` consistently in:
- `Dockerfile`
- `requirements.txt`
- `pyproject.toml`

Do not leave this as a loose `>=` dependency and assume the build will resolve the correct package.

### 49. ADD A BUILD-TIME IMPORT GATE FOR CRITICAL PLATFORM CONTRACTS

**What happened (W28A-867):** The first rebuilt image succeeded as a Docker build but still produced a broken runtime because the wrong `cloud-dog-api-kit` version was installed. The failure only appeared when the web process started.

**Rule:** For critical platform contracts that would crash the service if missing, add a build-time import check. SQL Agent now verifies:

```bash
python -c "from cloud_dog_api_kit.web.proxy import WebApiProxy; print('cloud-dog-api-kit WebApiProxy OK')"
```

This turns a hidden runtime failure into an immediate build failure.

### Test Environment

### 50. PC23 LOCAL DOCKER VALIDATION IS NOT OPTIONAL

**What happened (W28A-867):** The routing patch itself was correct, but the mandatory local Docker run exposed a different real blocker: the web server crashed at startup because the image had the wrong `cloud-dog-api-kit` version.

**Rule:** For sql-agent deployment instructions, do not stop at source review or local venv tests. Always complete the mandatory built-image validation path:
- build the image
- run the local Docker container
- wait for health
- curl the required routes from the running container

If you skip the container step, you can miss packaging regressions that source-tree tests will not show.

### 51. VERIFY THE ACTUAL IMAGE CONTRACT BEFORE RUNNING BROADER TESTS

**What happened (W28A-867):** The fastest proof of the packaging problem was:

```bash
docker run --rm --entrypoint pip cloud-dog/sql-agent-mcp-server:latest show cloud-dog-api-kit
docker run --rm --entrypoint python cloud-dog/sql-agent-mcp-server:latest -c "from cloud_dog_api_kit.web.proxy import WebApiProxy; print('OK')"
```

**Rule:** After any sql-agent Docker rebuild that depends on a newly published platform package, verify the installed package version and import path in the image before spending time on higher-level browser or API tests.

### 52. PREPROD CAN RETURN TRANSIENT 404 DURING TERRAFORM ROLLOUT CONVERGENCE

**What happened (W28A-867):** Immediately after `terraform apply`, `https://sqlagent0.cloud-dog.net` returned plain `404 page not found` on `/health`, `/`, `/query`, and `/settings`. The required 60-second recheck then returned `200`, and the subsequent route curls returned the correct service responses.

**Rule:** Treat the first few seconds after sql-agent container replacement as a convergence window. If initial post-deploy curls hit a plain ingress-style `404`, do not fabricate success or failure. Record the transient state, wait the mandated interval, and rerun the verification on the settled deployment.

### Infrastructure

### 53. LOCAL HOST-NETWORK SQL-AGENT VALIDATION USES PORTS 8040-8043

**What happened (W28A-867):** The instruction-required container validation used `--network host`, so the built image bound directly to the allocated local sql-agent ports.

**Rule:** Before running local sql-agent Docker validation, confirm `8040-8043` are clear. After validation, stop and remove the test container and confirm those ports are clear again so you do not interfere with later instructions.

### 54. INTERNAL PYPI CREDENTIALS AFFECT BUILD OUTCOME, NOT JUST LOCAL VENV OUTCOME

**What happened (W28A-867):** The workspace venv already had `cloud-dog-api-kit 0.4.1`, but the Docker image still resolved `0.2.4`. The build path is independent of the local venv and must be validated on its own.

**Rule:** Never assume a successful local venv import means the Docker image will install the same package version. The image build must prove the registry source and resolved version explicitly.

### Architecture

### 55. SQL-AGENT BROWSER ROUTING FOLLOWS THE EXPERT-AGENT SPA HOSTING PATTERN

**What happened (W28A-867):** The fastest reliable way to diagnose the sql-agent bug was comparing its web server with `expert-agent`, which already had the correct SPA fallback shape.

**Rule:** For browser-route hosting problems in sql-agent, compare the web surface to `expert-agent-mcp-server/src/servers/web/server.py`. The expected pattern is:
- explicit service endpoints first
- static assets mounted explicitly
- final reserved-path-aware SPA catch-all last

### 56. FRONTEND ROUTES AND BACKEND SPA HOSTING ARE SEPARATE RESPONSIBILITIES

**What happened (W28A-867):** The React app already knew how to handle `/query`, `/settings`, `/dashboard`, `/mcp-console`, and `/a2a-console`. The breakage was entirely in backend hosting, not in the frontend route map.

**Rule:** When a browser deep link fails with `404` but the route exists in the monorepo app, treat it as a web-server SPA-hosting defect first, not a frontend-routing defect.

### Related Projects

### 57. SQL-AGENT DEPENDS ON THE MONOREPO ROUTE CONTRACT

**What happened (W28A-867):** The backend bug was visible only by comparing `sql-agent-mcp-server` to the route contract in `cloud-dog-ai-ui-monorepo/apps/sql-agent/src/routes/App.tsx`.

**Rule:** Any sql-agent Web server routing change should be checked against the current monorepo app routes before shipping. If the backend serves SPA hosting, it must be compatible with the routes the monorepo currently exposes.

### 58. PLATFORM PACKAGE PUBLISHING AND SERVICE ADOPTION ARE TWO DIFFERENT CHECKS

**What happened (W28A-867):** `cloud-dog-api-kit v0.4.1` was already published and the source import was correct, but sql-agent still failed until the service build actually adopted that published version.

**Rule:** When a platform package release is part of the fix path, verify both:
1. the package exists in the publishing source being consumed by the service build
2. the service image actually installs that exact version

Publishing alone is not adoption.

---

## W28A-888 Gap Analysis Lessons (2026-04-10)

### Code

### 59. LUCIDE ICONS MUST BE IMPORTED DIRECTLY FROM `lucide-react` (W28A-888/844)

**What happened:** The sql-agent App.tsx imports all Lucide icons via `@cloud-dog/ui`. The `@cloud-dog/ui` package previously re-exported all of lucide-react via `export * from "lucide-react"`. This caused Vite TDZ errors (`Cannot access 'X' before initialization`) at runtime in the notification-agent during W28A-844. The re-export was removed.

**Current state:** sql-agent still imports icons from `@cloud-dog/ui`. This works ONLY because the `@cloud-dog/ui` index.ts no longer has the `export *` line (replaced with a comment). But the icons are NOT individually exported from `@cloud-dog/ui` — they exist only because Vite resolves them transitively.

**Rule:** Import Lucide icons directly from `lucide-react` in all app code. Do NOT rely on `@cloud-dog/ui` for icon re-exports. This prevents TDZ errors and makes the dependency explicit.

**File:** `cloud-dog-ai-ui-monorepo/apps/sql-agent/src/routes/App.tsx` — change `from '@cloud-dog/ui'` to `from 'lucide-react'` for icon imports.

### 60. LUCIDE `Radio` ICON RENDERS AS HTML RADIO INPUT (W28A-888/844)

**What happened:** The `Radio` icon from Lucide renders an SVG that browsers/Playwright interpret as `role="radio"`. This causes WCAG `label` violations (unlabelled form radio input) and fails a11y tests.

**Current state:** sql-agent uses `Radio` for the A2A Console nav item.

**Rule:** Replace `Radio` with `Antenna` (or another icon that doesn't render as a form element). Always check icon accessibility when using Lucide icons in navigation.

**File:** `cloud-dog-ai-ui-monorepo/apps/sql-agent/src/routes/App.tsx` line where A2A Console icon is defined.

### 61. DATATABLE `getRowName` PROP CONTROLS ROW ACCESSIBLE NAME (W28A-888/844)

**What happened:** DataTable rows include checkbox cell content in their computed accessible name (e.g., "Select 55 group_name ..."). Playwright's `getByRole('row', { name: /^entity_name/ })` fails because the name doesn't start with the entity data.

**Rule:** When writing Playwright tests that assert on row names, add `getRowName` prop to the DataTable that sets `aria-label` on `<tr>` with just the entity data. This overrides the computed name.

### 62. ENTITYFORM `submitLabel` AND `idPrefix` PROPS (W28A-888/844)

**What happened:** `@cloud-dog/ui` EntityForm now supports `submitLabel` (override "Save" button text) and `idPrefix` (prefix for field IDs to avoid conflicts when multiple forms exist on same page). These were added during W28A-844 for the notification-agent.

**Rule:** Use `submitLabel="Create X"` for inline create forms and `submitLabel="Save changes"` for edit dialogs. Use `idPrefix="inline"` on inline forms to avoid ID collisions with dialog forms.

### 63. CONTEXT LIFECYCLE HAS 11 API ENDPOINTS BUT ONLY 1 WEBUI ACTION (W28A-888)

**What happened:** The backend has 11 context-related endpoints (validate, rebuild, metadata, system_summary, full, raw, per-table, per-field). The WebUI ContextPage only displays context data — it has NO action buttons for rebuild, gap fill, or regenerate.

**Rule:** When building context management features, the WebUI must surface the full lifecycle: rebuild single table, rebuild all, validate with drill-down, gap fill, and regenerate system_context.md. Backend APIs exist — the gap is UI actions.

### 64. QUERY FORMAT SUPPORT IS BACKEND-COMPLETE BUT UI-INCOMPLETE (W28A-888)

**What happened:** The backend supports 4 output formats: JSON, ASCII table, markdown, CSV. The WebUI only offers JSON export via bulk action. CSV and ASCII downloads are not available from the query results panel or the Jobs detail dialog.

**Rule:** Download format implementation is a UI task, not a backend task. The `/query` endpoint already returns all formats via the `format` parameter.

### 65. I18N BACKEND EXISTS BUT HAS NO WEBUI MANAGEMENT (W28A-888)

**What happened:** The backend supports Spanish, French, German context generation and measurement term caching. Tests exist for Spanish queries (AT1.24-26). But there is NO dedicated i18n management page in the WebUI — only a badge on the ContextPage showing i18n status.

**Rule:** Any i18n work needs a dedicated management page with: language list, build action (triggers LLM term generation), remove action, and coverage metrics per language.

### Test Environment

### 66. SQL-AGENT HAS 200+ TESTS ACROSS 6 TIERS (W28A-888)

**What happened:** Full test inventory discovered: Quality (4 suites), Unit (20 suites, 17 pre-existing failures), System (12+ suites), Integration (26 suites), Application (70+ suites), Playwright (5 files, 16+ tests).

**Rule:** When running tests, always specify the tier and env file:
```bash
python3 -m pytest tests/unit --env tests/env-UT -q      # 200+ tests
python3 -m pytest tests/system --env tests/env-ST -q     # 50+ tests
python3 -m pytest tests/integration --env tests/env-IT -q # 100+ tests
python3 -m pytest tests/application --env tests/env-AT -q # 150+ tests
```
17 unit test failures are baseline evidence for regression comparison, not permission to ignore them when the active instruction requires a full green unit tier.

### 67. PLAYWRIGHT TESTS USE REAL SERVER (NOT MOCK) (W28A-888)

**What happened:** The sql-agent Playwright tests (smoke.spec.ts, a11y.spec.ts, e2e/ui-review.spec.ts) run against a live backend with real database, LLM, and context. They are NOT mock tests.

**Rule:** To run Playwright tests, all 4 servers must be running (API 8040, Web 8041, MCP 8042, A2A 8043). The backend must have a valid database connection and optionally an LLM for query tests. Login credentials are `admin`/`OrangeRiverTable` (from env file).

### 68. SCALE TESTS NEED EXPLICIT TABLE COUNT PROFILES (W28A-888)

**What happened:** The W28A-888 spec requires two-phase scale testing: 10-table context build then 48-table. The backend supports `db.include_tables_limit` config to cap table discovery.

**Rule:** Create test profiles (env-ST-10tables, env-ST-48tables) that set `CLOUD_DOG__SQL__DB__INCLUDE_TABLES_LIMIT=10` and `=48` respectively. Use `context.enhancement.parallel_tables` to control LLM concurrency during scale tests.

### Infrastructure

### 69. HTTPX CLIENT LEAKS ARE A CROSS-SERVICE ISSUE (W28A-888/844)

**What happened:** notification-agent had httpx client leaks in health check endpoints (3 new clients per call, never closed) and in WebApiProxy (new client per proxy request). This caused OOM after 20 minutes of Playwright testing.

**Rule:** Audit ALL `httpx.AsyncClient()` instantiations in sql-agent for:
1. Health check endpoints — must use `async with` context manager
2. Web proxy functions — must use a shared module-level client
3. MCP server HTTP client — must have a `close()` shutdown method

**Files to audit:** `start_api_server.py`, web server health endpoints, MCP server client initialization.

### 70. CLIENTDISCONNECT MIDDLEWARE MUST BE OUTERMOST (W28A-888/844)

**What happened:** Starlette `ClientDisconnect` exceptions are wrapped in `ExceptionGroup` by anyio. If a logging middleware logs the error before a suppression middleware catches it, the P3 monitoring log test fails.

**Rule:** Register the ClientDisconnect suppression middleware LAST (so it runs FIRST in the stack). It must recursively check ExceptionGroup sub-exceptions.

### Architecture

### 71. SQL-AGENT HAS 3 ENTRY POINTS THAT MUST STAY SYNCHRONIZED (W28A-888)

**What happened:** The RULES.md defines 3 single entry points: LLM (`src/llm/llm_service.py`), Context (`src/context/context_store.py`), Database (`src/database/db_service.py`). All business logic flows through these.

**Rule:** Never bypass the entry points with direct file I/O, direct DB queries, or direct LLM calls. The context store is a singleton — get it via `ContextStore.get_default_store()`. The LLM service manages model availability, timeout, and retry.

### 72. CONTEXT BUILD IS LLM-DEPENDENT — NO FALLBACK MODE (W28A-888)

**What happened:** The RULES.md explicitly states: "Context generation — LLM REQUIRED, NO fallbacks, fail if unavailable." Startup validation-driven rebuilds skip if LLM is down (targeted rebuild of up to 10 tables), but fresh context builds will fail.

**Rule:** Scale tests (FR-104, FR-105) must account for LLM availability and latency. A 48-table context build with `parallel_tables=3` will make 16 sequential LLM batches. At ~30s per table enhancement, expect ~8 minutes for 48 tables.

### 73. WEB SERVER PROXY TIMEOUT MUST EXCEED LLM LATENCY (W28A-888)

**What happened:** `web_server.proxy_timeout_seconds` is 480 seconds in defaults.yaml. This is deliberately high because query execution involves LLM SQL generation + database execution + result formatting. A lower timeout would cause user-facing 504s on complex queries.

**Rule:** Never reduce the web proxy timeout below 300 seconds for sql-agent. Complex queries with large result sets can take 60-120 seconds through the LLM pipeline.

### Related Projects

### 74. PS-77 NAV LABELS MUST MATCH STANDARD (W28A-888)

**What happened:** sql-agent uses "MCP Test" and "A2A Test" as nav labels. PS-77 CW-M2 requires "MCP Console" and "A2A Console".

**Rule:** Nav labels must match PS-77 exactly: Dashboard, New Query, Data Context, Tables, Logs, Users, Groups, API Keys, RBAC, API Docs, MCP Console, A2A Console, Jobs, Settings, About.

### 75. @cloud-dog/ui RE-EXPORT OF lucide-react WAS REMOVED (W28A-888/844)

**What happened:** `packages/ui/src/index.ts` had `export * from "lucide-react"` which caused Vite TDZ errors. It was removed during W28A-844 and replaced with a comment.

**Rule:** All apps that previously imported icons from `@cloud-dog/ui` must be updated to import directly from `lucide-react`. This is a monorepo-wide change affecting all 9 service UIs.

### 76. NOTIFICATION-AGENT W28A-844 PATTERNS APPLY TO SQL-AGENT (W28A-888)

**What happened:** W28A-844 established patterns for: inline quick-create forms, getRowName on DataTable, shared httpx clients, ClientDisconnect middleware, broadcast_config_event error handling, status-after-await pattern.

**Rule:** When implementing similar WebUI features in sql-agent, read the notification-agent AGENT-LESSONS.md for detailed patterns. Key lessons: await loadX() before setDialogOpen(false), set status AFTER refetch, use idPrefix for multiple EntityForms on same page.

---

## W28A-890b Addendum

### Code

### 77. COMPARE-PROMPT ENTITY EXTRACTION MUST STRIP LEADING VERBS (W28A-890b)

**What happened:** On the 48-table Granite profile, the compare-countries application test produced one-row output because the persisted SQL used `country_name IN ('Compare Germany', 'France', ...)`. The generic capitalised-entity extraction was treating the leading verb as part of the country name.

**Rule:** Compare-style prompts need a dedicated entity extractor. In [sql_agent.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/src/agent/sql_agent.py), `_extract_compare_country_entities()` must take precedence over generic capitalised-entity extraction, and `_ensure_country_list_in_sql()` must replace the whole `IN (...)` country list when the user explicitly names countries.

### 78. SQL-AGENT CODE CHANGES DO NOT AFFECT A RUNNING NATIVE API UNTIL API RESTART (W28A-890b)

**What happened:** The compare-country fix did not affect the active test job until the native API was restarted. The old process kept generating the stale `Compare Germany` SQL even though the source file was patched.

**Rule:** After editing [sql_agent.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/src/agent/sql_agent.py) or other backend runtime code, restart the API before rerunning application or Playwright tests. For this profile the restart command was:
```bash
./server_control.sh --env tests/env-IT-granite-48-external restart api
```

### Test Environment

### 79. EXTERNAL-MANAGED APPLICATION FIXTURES MUST STILL `yield` (W28A-890b)

**What happened:** The source-of-truth application tests crashed before executing any assertions with `ValueError: _managed_application_stack did not yield a value`. The externally-managed branches in [tests/application/conftest.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/application/conftest.py) returned early instead of yielding control back to pytest.

**Rule:** Any fixture path that validates an already-running stack must still `yield` and then `return`. The external/managed-local branches in [tests/application/conftest.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/application/conftest.py) now follow:
```python
wait_for_stack(...)
yield
return
```

### 80. 48-TABLE SCALE VALIDATION SHOULD USE THE SERVICE TEST PROFILE, NOT AN AD-HOC ENV (W28A-890b)

**What happened:** The correct live-scale profile already belonged under [tests/env-IT-granite-48](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/env-IT-granite-48). For an already-running native stack, an external-managed variant was required so the tests could validate the live stack without stopping it.

**Rule:** Use [tests/env-IT-granite-48-external](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/env-IT-granite-48-external) for live local 48-table runs. The acceptance gate is:
- `ready=true`
- `tables=48`
- `context_validation.errors=0`
- `context_validation.warnings=0`

If startup validation is disabled in the profile, `context_validation.status=\"SKIPPED\"` is acceptable as long as the errors and warnings counts are both zero and the context is present.

### 81. PLAYWRIGHT SCALE RUNS NEED EXPLICIT WEB LOGIN ENV VARS (W28A-890b)

**What happened:** The first 48-table Playwright rerun aborted at the login helper before the serial `ui-review` suite could exercise the service because `E2E_USERNAME` and `E2E_PASSWORD` were not set.

**Rule:** Run the sql-agent native suite with explicit credentials:
```bash
CI=true \
E2E_BASE_URL=http://127.0.0.1:8041 \
E2E_USERNAME=admin \
E2E_PASSWORD=OrangeRiverTable \
npx playwright test --workers=1
```

### Infrastructure

### 82. 48-TABLE NATIVE RESTARTS MAY USE A WARM CONTEXT CACHE, BUT THE ZERO-ERROR GATE STILL APPLIES (W28A-890b)

**What happened:** The final native validation restart reused [working/w28a-890b-full48-cache](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/w28a-890b-full48-cache) instead of performing a cold rebuild from scratch. Startup logs showed cache reuse and the service still had to prove `tables=48`, `ready=true`, and zero context errors/warnings before tests were valid.

**Rule:** Do not claim a cold-build duration unless it was directly observed. If a warm cache is reused, say so explicitly and report the actual observed warm-cache timing separately from the full-context readiness proof.

### Architecture

### 83. SOURCE-OF-TRUTH SCALE PROOF COMES FROM APPLICATION TESTS PLUS THE FULL 890a UI SUITE (W28A-890b)

**What happened:** The most reliable 48-table proof came from a combination of real application tests and the full 890a Playwright suite:
- `AT1.2_CompareCountries`
- `AT1.20_TemporalJoinSemantic`
- `AT1.23_ObesityMedicalInflation`
- full Playwright suite: `22 passed`

**Rule:** For sql-agent scale work, do not rely on one interface alone. Use backend application tests to prove SQL generation correctness and the Playwright suite to prove the WebUI still works against the same scaled context.

### Related Projects / Deployment

### 84. SQL-AGENT PREPROD ROLLOUTS CAN TRANSIENTLY RETURN `404` BEFORE CONVERGING (W28A-890b)

**What happened:** After the Docker push and Terraform apply, the first health call to `https://sqlagent0.cloud-dog.net/health` returned `404 page not found`. The mandated 60-second recheck then returned `200`, and the final payload was healthy.

**Rule:** Follow the deployment instruction literally: record the first health response, wait the full 60 seconds, and record the second response. Do not treat the initial `404` as final if the rollout is still converging.

### Process / Reporting

### 85. UNAUTHENTICATED JOB PROBES CAN POLLUTE APPLICATION-TEST LOG GATES (W28A-890b)

**What happened:** One early rerun looked like a product failure because the log gate detected an `ERROR` entry for the active job id. The error was self-inflicted: a manual probe hit `/jobs/<job_id>` without the required API key, which created a real `401` log entry for that same job id.

**Rule:** During source-of-truth application tests, do not manually probe active job endpoints without authentication. If you need to inspect a live job during a test run, use the same authenticated path the tests use. Otherwise you can create a real error record and fail the test for the wrong reason.

### 86. REPORT LOCAL SCALE LIMITS AND PREPROD RUNTIME LIMITS AS SEPARATE FACTS (W28A-890b)

**What happened:** Local scale validation intentionally ran with the 48-table Granite profile, but the deployed preprod instance reported a different live table count after rollout. Both facts were true; they described different environments.

**Rule:** In sql-agent reports, separate:
- local scale-test profile facts, such as `tables=48`
- deployed preprod runtime facts, such as the post-deploy health payload

Do not imply that a temporary local test limit is the same thing as the deployed service configuration unless the deployment explicitly used that same limit.

---

## W28A-924 Addendum

### Code

### 87. APPLICATION TEST COLLECTION DEPENDS ON `AT_SHARED_RESULT_SUMMARY.py` (W28A-924)

**What happened:** The full AT suite failed before execution because many `tests/application/*` modules import `tests.application.AT_SHARED_RESULT_SUMMARY`, but that file was missing from the repo.

**Rule:** Do not delete or rename [tests/application/AT_SHARED_RESULT_SUMMARY.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/application/AT_SHARED_RESULT_SUMMARY.py) without updating every application test that imports it. The current suite also expects the helper to support `timeout_seconds=...`.

### 88. ISOLATED SPANISH DISCOVERY TESTS NEED THEIR OWN CACHE AND STARTUP METADATA (W28A-924)

**What happened:** [AT1.24_SpanishDiscoveryPrebuiltI18n/test_queries.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/application/AT1.24_SpanishDiscoveryPrebuiltI18n/test_queries.py) failed in its isolated-temp API path because it reused cache state and started without the metadata generation required by current `llm_only` validation.

**Rule:** Any isolated-temp API path in these tests must:
- use its own temp cache directory
- keep startup metadata generation enabled if readiness or `llm_only` validation depends on it
- align corruption-table inference with the working legacy-fallback path

### 89. COUNTRY/CORRUPTION VALIDATORS MUST PREFER EXPLICIT CPI FIELDS AND FORMATTED JOB RESULTS (W28A-924)

**What happened:** [AT1.1_MostCorruptCountries/test_queries.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/application/AT1.1_MostCorruptCountries/test_queries.py) failed even though the model returned valid data, because the validator misread positional multi-metric rows and grabbed the wrong corruption-like field.

**Rule:** For corruption-oriented validations:
- prefer exact CPI-style keys such as `corruption_perception_index`
- prefer `/jobs/{id}/result?format=json` formatted rows over raw `job["data"]` when the API exposes both
- do not assume the first numeric corruption-like value is the intended score

### 90. OPEN-ENDED MULTI-TABLE HEALTH PROMPTS CAN SELECT THE WRONG DATASET (W28A-924)

**What happened:** [AT1.29_CompareHappinessHealthJapanIndia/test_queries.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/application/AT1.29_CompareHappinessHealthJapanIndia/test_queries.py) failed because the unconstrained prompt let the model choose `who_access_to_health_care_services` with a latest-year join that produced zero Japan/India rows.

**Rule:** When the assertion requires a specific comparable indicator pair, constrain the prompt to the intended table and columns instead of leaving "health indicators" open-ended. For this case the stable path is `gallup_world_happiness_index` with `country_name`, `world_happiness_index`, and `healthy_life_expectancy`.

### 91. MULTI-COUNTRY COMPARISON TESTS MUST VERIFY THE REQUIRED COUNTRY SET, NOT JUST ROW COUNT (W28A-924)

**What happened:** [AT1.2_CompareCountries/test_comprehensive.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/application/AT1.2_CompareCountries/test_comprehensive.py) failed because the model silently dropped `Japan` while still returning a plausible comparison dataset.

**Rule:** For fixed-country comparison tests:
- validate the presence of every required country, not just `rows == N`
- if one country is omitted, retry with stricter country guidance
- ensure the fallback query still matches the original scenario; do not retry a three-country case with a single-country fallback

### Test Environment

### 92. W28A-924 SMOKE PROMPTS MUST MATCH THE REAL SQL-AGENT SCHEMA (W28A-924)

**What happened:** The first W28A-924 smoke run used sales-schema prompts (`customers`, `orders`, `products`, `revenue`) against the sql-agent dataset, which actually contains country, governance, health, and economic-indicator tables. The models mostly returned grounded `cannot_answer` responses.

**Rule:** For this repo, smoke prompts must be schema-aligned to the actual connected dataset. Do not reuse generic sales-schema smoke prompts unless the service is actually running a sales schema.

### 93. CURRENT WEBUI LOGIN LANDING IS THE DASHBOARD SHELL, NOT A `New Query` PAGE (W28A-924)

**What happened:** Browser-based helpers treated the absence of a `New Query` heading after login as a failure, even though authentication succeeded and the app correctly landed on the current dashboard shell.

**Rule:** Post-login browser validation must accept the authenticated dashboard shell as the success condition. Do not hard-code `New Query` as the only valid post-login landmark in [tests/application/webui_e2e_support.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/application/webui_e2e_support.py).

### Infrastructure

### 94. `/home` REMAINS A PROTECTED ROUTE CONTRACT IN THE CURRENT AT SUITE (W28A-924)

**What happened:** `tests/application/AT2.5_WebUIAuthentication/test_webui_authentication.py::test_home_redirects_to_login_when_unauthenticated` failed because `/home` returned `200 OK` for an unauthenticated request instead of redirecting to `/login`.

**Rule:** Even though the repo also serves the SPA shell for many browser routes, the current application-test contract still treats `/home` as an authenticated route. If `/home` behavior changes, update the server and tests together; do not assume all browser routes share the same unauthenticated contract.

### Architecture

### 95. SQL-AGENT HAS TWO DIFFERENT WEB ROUTE CONTRACTS: PUBLIC SPA ENTRY VS PROTECTED HOME (W28A-924)

**What happened:** The recent WebUI work surfaced an important distinction: broad browser-entry routes may serve the SPA shell, but `/home` is still used by tests and auth flow as a protected post-login route.

**Rule:** When changing Web route behavior, separate:
- public SPA entry/deep-link routes that may return HTML to unauthenticated users
- protected routes such as `/home` that the current auth tests expect to redirect or require session state

Do not generalize one route contract onto the other.

### Related Projects / Reporting

### 96. W28A REPORTS MUST DISTINGUISH MODEL FAILURES FROM TEST-HARNESS FAILURES (W28A-924)

**What happened:** Early W28A-924 results looked like `qwen3:14b` instability, but the real blockers were test-harness and repo issues: missing shared helper file, broken isolated-temp test setup, over-loose prompts, and a Web auth route regression.

**Rule:** In sql-agent reports, separate:
- model/output failures
- test prompt design failures
- harness/fixture regressions
- service/WebUI regressions

Do not attribute a repo-side AT failure to the model unless the harness and route contracts are already known-good.

### Process / Agent Execution

### 97. TOOL-ATTACHED PTY IS NOT THE SAME AS USER-VISIBLE FOREGROUND OUTPUT (W28A-924)

**What happened:** The test run was attached to the agent tool TTY, but that did not render as a live terminal on the user's screen. Treating that as "foreground visibility" was operationally wrong and wasted time.

**Rule:** Do not claim that a tool-attached PTY gives the user literal on-screen visibility. In this environment it only gives the agent live access to the process. If the user requires true screen-visible scrolling output, the command must run in the user's own terminal or every emitted chunk must be relayed explicitly and honestly as a pasted stream.

### 98. CHUNK POLLING IS NOT A PER-JOB FEED (W28A-924)

**What happened:** Multiple job completions occurred between tool polls, so posting periodic chunks did not satisfy a "show every job/test output" requirement.

**Rule:** If the user requires a per-job feed, do not describe periodic polling as equivalent. Either:
- emit each job boundary explicitly as it happens, or
- state clearly that the interface cannot provide a true per-job live mirror

Do not imply continuous visibility when the mechanism is chunked polling.

### 99. FOR FAIL-FAST RUNS, SURFACE THE FIRST FAILURE IMMEDIATELY WITHOUT WAITING TO BE ASKED (W28A-924)

**What happened:** The run did stop on the first failure, but the failure was not surfaced immediately in the chat; it only became visible after the user pressed for the output.

**Rule:** On a fail-fast run, the first failure is the primary event. Report it immediately with:
- failing test id
- timestamp
- exact assertion or visible error
- whether the run has already stopped

Do not wait for a follow-up prompt before showing the failure.

### 100. TRAEFIK STRIPPREFIX AND API BASE_PATH MUST BE ALIGNED (BP-AUDIT 2026-05-06)

> See platform AGENT-LESSONS.md §6.37 for the cross-service rule.

**What happened:** Traefik has `stripprefix=/api` on the sqlagent0 API router. The `cloud_dog_api_kit` `create_app()` was called with `api_prefix="/api"` (in `start_api_server.py`) and `api_prefix="/api/v1"` fallback (in `api_server.py`). The kit registers a `/version` endpoint at `f"{api_prefix}/version"`. With `api_prefix="/api"`, the route was at `/api/version`. When Traefik strips `/api`, the API server receives `/version` but the route is at `/api/version` -- 404.

**Root cause:** The `api_prefix` parameter passed to `create_app()` included the `/api` segment that Traefik strips. After stripping, the internal route path no longer matches.

**Fix applied:** Changed `api_prefix` from `/api` to `/v1` (read from `config.get("api_server.base_path")` with fallback `/v1`). Now the kit registers at `/v1/version`. Traefik: `GET /api/v1/version` => strip `/api` => `/v1/version` => matches.

**Files changed:**
- `defaults.yaml` line 73: `base_path: "/api/v1"` => `base_path: "/v1"`
- `start_api_server.py` line 2501: `api_prefix="/api"` => `api_prefix=str(config.get("api_server.base_path", "/v1") or "/v1")`
- `src/servers/api/api_server.py` line 681: fallback `"/api/v1"` => `"/v1"`

**Rule:** When Traefik strips `/api`, the API server's `base_path` / `api_prefix` must NOT include `/api`. Use `/v1` instead. The web server middleware that rewrites `/api/v1/*` to `/api/*` is a separate versioning layer for the SPA and is NOT affected.

**Same pattern as:** chat-client (A138), expert-agent (EA-bp), db-mcp (DB-bp).

### 101. PUBLIC /API/V1 COMPATIBILITY MUST COVER LEGACY AUTH ALIASES (W28A-90a)

**What happened:** `GET https://sqlagent0.cloud-dog.net/api/v1/users` returned 404 while the real user endpoint lived at `/admin/users`. Traefik stripped `/api`, so the API server received `/v1/users`; no route owned that compatibility alias.

**Rule:** Keep a thin API-side `/v1/*` compatibility layer for config-admin resources when public preprod traffic goes through Traefik `stripprefix=/api`. The layer must explicitly map `/v1/users` to `/admin/users` so the unauthenticated public check returns 401, not 404. This preserves the auth boundary while avoiding a duplicate users router.

### 102. LEGACY JOB IDS MUST BE RESERVED AGAINST THE GLOBAL STORE (W28A-90a)

**What happened:** The SQL-agent job runtime can share one jobs database across app IDs and processes. Reserving `JOB-xxxxxx` from only the current app's visible rows can collide with an existing persisted job ID, causing a unique-constraint failure while creating a new job.

**Rule:** When preserving legacy `JOB-xxxxxx` IDs, compute the maximum from all persisted jobs in the shared table, not only the current app scope. Also retry job persistence on a unique-constraint collision by reserving a fresh ID before surfacing the error.

### 18. I18N BUILD ENDPOINT MUST BE ASYNC — SYNCHRONOUS BLOCKS ENTIRE API SERVER

**What happened (A115 investigation, 2026-05-06):** `POST /context/i18n/build` at `start_api_server.py:3902` was synchronous (`def`, not `async def`). It called `context_builder.build_i18n_for_language()` which blocked the entire API server for 10-12 minutes (48 tables on qwen3:14b). During the build: API server could not serve ANY other request (health, status, etc.), web proxy (480s timeout) dropped the connection, Traefik also dropped after its readTimeout, and the browser never received the HTTP response. PW `waitForResponse()` could never succeed regardless of timeout.

**Root cause:** Single-threaded synchronous endpoint blocking the event loop for a long-running LLM operation.

**Fix applied (2026-05-06):**
- Added `_i18n_build_lock` (threading.Lock) and `_i18n_build_status` dict for concurrency control
- Added `_i18n_build_background()` function that runs the heavy build in a background thread
- Changed `build_i18n_language_endpoint()` to return HTTP 202 immediately with `{"success": true, "status": "queued", "language": "...", "message": "..."}`
- Background thread updates `SERVER_STATE["context_progress"]` and persists context when complete
- Concurrent build requests return HTTP 409 (conflict)
- PW test changed from `waitForResponse` to `waitForI18nLanguage()` polling helper

**Files changed:**
- `start_api_server.py`: `_i18n_build_lock`, `_i18n_build_status`, `_i18n_build_background()`, `build_i18n_language_endpoint()`
- `cloud-dog-ai-ui-monorepo/apps/sql-agent/e2e/ui-review.spec.ts`: test `i)` uses polling instead of `waitForResponse`

**Rule:** Any API endpoint that triggers an LLM operation lasting more than the web proxy timeout (480s) MUST be async/job-based. Return HTTP 202 immediately and provide a polling endpoint for status. The existing `threading.Thread(daemon=True)` pattern used for startup i18n prebuild is the canonical approach for background work in this codebase.
