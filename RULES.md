# sql-agent-mcp-server — RULES.md

## Common Rules

This project follows the [Cloud-Dog AI Platform Common Rules](../cloud-dog-ai-platform-standards/RULES.md) v2.7+.
Common rules are NOT restated here; consult central for: integrity (§1), environment+config (§2),
server+process management (§3), code+change management (§4), testing (§5), documentation (§6),
repo structure (§7), operational controls (§8), security boundaries (§9), infrastructure
protection (§10), Vault path verification (§11), implementation truthfulness (§12),
sandbox dispatch preconditions (§13, W28A-882 Phase F), completion standards (§14), mandatory reading (§15).

Cross-cutting AGENT-LESSONS.md entries that previously lived here have been rolled up to central:

- Traefik stripprefix gotcha — see central AGENT-LESSONS.md §6.37
- `cloud_dog_llm` 0.2.1 pinning — see central AGENT-LESSONS.md §6.107

## Project-Specific Rules

### Verified Port Assignments

Verified against [tests/env-ST](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/tests/env-ST), which delegates to [private/env-sqlagent0-docker](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/private/env-sqlagent0-docker):

- API server: `8040`
- Web server: `8041`
- MCP server: `8042`
- A2A server: `8043`

Important note:

- [defaults.yaml](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/defaults.yaml) still carries legacy `8080/8081/8082/8083` local defaults. For ST/IT/AT operational truth, use the env file actually selected for the run.

### Configuration Chain Integrity

- Preserve full chain: `os.environ → --env file(s) → config.yaml → defaults.yaml`
- Do not add hardcoded credentials or secrets; load credential values through the approved config/Vault chain
- Validate on **API server startup** that env-file values are applied (fail fast if missing)
- Keep `/config` endpoint reliable even during rebuilds
- Maintain an API-level test that checks **all** `CLOUD_DOG__*` values are present in `/config`

### Context Generation (LLM Required — No Fallbacks)

- Context build **MUST** fail if the LLM is unavailable or output is insufficient
- **NEVER** substitute deterministic or metadata-only fallbacks for LLM outputs
- Server MUST remain not-ready when context build fails (health endpoint reflects failure)
- **NEVER** silently fall back between LLM providers without explicit telemetry / surfaced status; any provider switch must be observable in logs and health/state output

### External Service Interfaces (Single Entry Points)

| External Service | Single Entry Point | Direct calls forbidden |
|-----------------|-------------------|----------------------|
| LLM | `src/llm/llm_service.py` | No direct Ollama/OpenAI calls |
| Context | `src/context/context_store.py` | No direct context file access |
| Database | `src/database/db_service.py` | No direct SQL from business logic |

### SQL-Specific API Endpoints

**Read-only endpoints (for status checks):**

- `GET /health` — server health (public, no auth)
- `GET /context/validate` — context validation (read-only, requires API key)
- `GET /config` — configuration state

**Write endpoints (NEVER use for status checks):**

- `POST /context/update?full_update=true` — context rebuild
- `POST /context/rebuild/*` — WRITE operations

Authentication: `X-API-Key` header, from env var.

### Cache File Management

- **NEVER** edit cache files directly (`cache/context.json`, `cache/system_context.md`, etc.)
- Use API endpoints to rebuild/update context

### Prompts and Examples

- **NEVER** use specific table/column names in prompts or examples
- Use generic placeholders: `table_a`, `col_id`, `col_name`
- Prompts must be dataset-agnostic — no business-specific terminology

### Docker Pre-Production Rules

- **ONLY** interact with pre-production Docker images through Docker interface (`docker -H <host> <command>`)
- **NEVER** access via SSH or other remote file/instance routes unless explicitly approved
- **NEVER** change any part of the running image — read-only access only (`docker exec`, `docker logs`)
- **NEVER** stop, start, remove, or deploy this image unless specifically asked
- Deployment is normally handled by Terraform

### Docker Test Container Naming (10-table / 48-table scale profiles)

- **ALWAYS** use explicit, consistent names for the cleanup test flow:
  - `sql-agent-cleanup-test-10` for the fast-fail 10-table profile
  - `sql-agent-cleanup-test-48` for the full 48-table profile
- **NEVER** use ad-hoc/random names for the cleanup test flow
- **ALWAYS** record active container names and image tags in `docs/TESTS.md`

### Testing — sql-agent specifics

Platform testing rules (central RULES.md §5) apply in full. This project adds:

- Run tests **ONE AT A TIME**, not batched — monitor in real-time
- Docker builds: `./docker-build.sh <version>` — **NEVER** use `docker build` directly

## Incident Records

This service inherits the platform-wide falsification (§1.1), fabrication (§1.3), and production-firewall (§1.5) incident records from central RULES.md. They are directly relevant to sql-agent because:

- **§1.1 Falsification** — context-build status, query results, tool-evidence claims, and report claims
- **§1.3 Fabrication** — model names, SQL context values, prompt filenames, connector names, and port assignments
- **§1.5 Production firewall** — any Docker/Terraform deployment or remote validation involving this service

---

*Last structural update: 2026-06-08 (W28A-882 Phase D trim per W28A-881 rationalisation plan §5).*
