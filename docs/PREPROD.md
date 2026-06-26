---
template-id: T-PRE
template-version: 1.0
applies-to: docs/PREPROD.md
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

# PREPROD Deployment — SQL Agent MCP Server

This document describes the pre-production operator/deployment overlay for this service. The Terraform container environment is the runtime source of truth, and `private/env-PREPROD` is the operator/test overlay used for local control commands and pytest runs against the deployed preprod service. Defaults and non-preprod settings remain documented in `docs/ENV-REFERENCE.md`, `docs/ARCHITECTURE.md`, and `defaults.yaml`.

## 1. Overview
- Service URL: `https://sqlagent0.your-domain.com`
- Container hostname: `sqlagent0.internal.example`
- Health endpoint verified during W28A-241: `https://sqlagent0.your-domain.com/api/health`
- Docker image: `registry.example.com/cloud-dog/sql-agent-mcp-server:latest`
- Active Terraform container definition: `terraform/primary-environment/sqlagent_containers.tf.json`
- Legacy/parallel Terraform definition to cross-check when investigating drift: `terraform/legacy-environment/sqlagent_containers.tf.json`
- Operator overlay file: `./sql-agent-mcp-server/private/env-PREPROD`

### Port allocation
| Surface | Internal port | External URL |
|---|---:|---|
| Web UI | 8080 | `https://sqlagent0.your-domain.com` |
| MCP | 8000 | `https://sqlagent0.your-domain.com/mcp` |
| A2A | 8082 | `wss://sqlagent0.your-domain.com/a2a` |
| API | 8083 | `https://sqlagent0.your-domain.com/api` |

## 2. Configuration
Section 2 documents the full preprod environment surface that differs from or materially specialises the defaults. Use it together with `defaults.yaml` and `docs/ENV-REFERENCE.md` when tracing a value through the precedence chain `os.environ -> --env file -> config.yaml -> defaults.yaml`.

### Server and routing settings
| Setting(s) | Default / baseline | Preprod source | Preprod change? | Notes |
|---|---|---|---|---|
| `CLOUD_DOG__API_SERVER__ENABLED/PORT`, `...WEB_SERVER__ENABLED/PORT`, `...MCP_SERVER__ENABLED/PORT`, `...A2A_SERVER__ENABLED/PORT` | all enabled on 8083/8080/8081/8082 in defaults | Terraform + `private/env-PREPROD` | Yes | Preprod retains all four surfaces but MCP is exposed on internal port `8000`. |
| External URL fields (`...BASE_URL`, `...EXTERNAL_URL`) | localhost defaults or blank | `private/env-PREPROD` | Yes | Public routes go through Traefik. |
| `CLOUD_DOG__WEB_SERVER__API_BASE_URL`, `...MCP_PROXY_URL`, `...A2A_PROXY_URL` | localhost defaults | Terraform | Partial | Container runtime still proxies internally via localhost; operator overlay only needs the public URLs. |

### Database and LLM settings
| Setting(s) | Default / baseline | Preprod source | Preprod change? | Notes |
|---|---|---|---|---|
| `CLOUD_DOG__DB__URI`, `CLOUD_DOG__DB__METADATA_TABLE` | blank URI and optional metadata table | Vault-backed Terraform + `private/env-PREPROD` | Yes | Preprod points to the live SQL agent MySQL database and metadata table. |
| `CLOUD_DOG__LLM__PROVIDER/BASE_URL/MODEL` | Ollama localhost, blank model | Vault-backed Terraform + `private/env-PREPROD` | Yes | Preprod pins the shared `qwen3:14b` model. |
| `CLOUD_DOG__LLM__IGNORE_TLS`, `...MAX_CONCURRENT_REQUESTS`, temperature/top-p/top-k/repeat-penalty/seed | dev-safe defaults | Terraform + `private/env-PREPROD` | Yes | Preprod explicitly tunes inference and concurrency. |
| `CLOUD_DOG__LLM__QUERY_TIMEOUT`, `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_TIMEOUT`, `...TARGET_SIZE_TOKENS` | defaults 480 / 240 / implicit | Terraform + `private/env-PREPROD` | Yes | Preprod keeps long-running context rebuilds within strict but realistic limits. |

### Auth and TLS settings
| Setting(s) | Default / baseline | Preprod source | Preprod change? | Notes |
|---|---|---|---|---|
| `CLOUD_DOG__API_SERVER__API_KEY`, `CLOUD_DOG__WEB_SERVER__USERNAME/PASSWORD` | blank password/key defaults | Vault-backed Terraform + `private/env-PREPROD` | Yes | Required for external access. |
| `CLOUD_DOG__TLS__CA_BUNDLE`, `REQUESTS_CA_BUNDLE`, `SSL_CERT_FILE`, `CURL_CA_BUNDLE` | unset | Terraform + `private/env-PREPROD` | Yes | Ensures trust for outbound HTTPS and registry access. |
| `CLOUD_DOG__WEB_SERVER__SECURE_COOKIES` | false-ish local default | Terraform | Yes | Preprod web cookies stay secure behind TLS. |

## 3. Preprod-Specific Overrides
Only settings that differ materially from defaults or that must be supplied for preprod are listed here. The literal operator/test overlay is `./sql-agent-mcp-server/private/env-PREPROD`.

| Override | Why preprod differs | Source of truth |
|---|---|---|
| MCP port `8000` | Current preprod container exposes MCP on a non-default internal port. | `private/env-PREPROD` + deployment history |
| Public API/Web/MCP/A2A URLs | Traefik public routes differ from localhost defaults. | `private/env-PREPROD` |
| Live MySQL URI and metadata table | Preprod validates against the real SQL data source, not SQLite. | Vault + Terraform |
| Shared remote LLM config | Production-like query behaviour relies on the shared preprod Ollama service. | Vault + Terraform |
| API/web credentials | Required for secured remote use. | Vault + Terraform |

## 4. Vault Configuration
This service reads preprod secrets from the shared Vault config blob at `cloud_dog_ai/config`.

### Required Vault paths
- `dev.services.sqlagent0` for API key and web credentials
- `dev.databases.sqlagent_mysql` for the live DB URI
- `dev.models.ollama_qwen3_14b_llm2` for the active LLM profile

### Operator setup
```bash
set -a; source .env.local
vault kv get -mount=cloud_dog_ai config
```

### Populate or refresh missing entries
Use a merged JSON payload rather than editing Terraform or the running container.

```bash
vault kv put -mount=cloud_dog_ai config   content=@/tmp/cloud-dog-ai-config.preprod.json
```

Example payload fragment:
```json
{
  "dev": {
    "services": {"sqlagent0": {"api_key": "<API_KEY>", "web_username": "<WEB_USER>", "web_password": "<WEB_PASS>"}},
    "databases": {"sqlagent_mysql": {"uri": "mysql://<USER>:<PASS>@<HOST>/<DB>"}}
  }
}
```

## 5. Deployment Steps
The project rules forbid ad-hoc `docker build`; use the repo entrypoint script.

1. Load Vault-backed build credentials.
```bash
set -a; source .env.local
```
2. Build the image.
```bash
cd ./sql-agent-mcp-server && bash docker-build.sh latest
```
3. Tag and push the image.
```bash
docker tag cloud-dog/sql-agent-mcp-server:latest registry.example.com/cloud-dog/sql-agent-mcp-server:latest
docker push registry.example.com/cloud-dog/sql-agent-mcp-server:latest
```
4. Plan and apply the Terraform update from the shared preprod workspace.
```bash
cd 'terraform/60 Cloud-Dog AI Containers'
terraform plan -out=tfplan.out
terraform apply tfplan.out
```
5. Verify the deployed service.
```bash
curl -fsS https://sqlagent0.your-domain.com/api/health
```

## 6. Testing Against Preprod
Use the committed tier env file plus `private/env-PREPROD` as the environment-specific overlay.

1. `pytest tests/system --env tests/env-ST --env private/env-PREPROD -q`
2. `pytest tests/integration --env tests/env-IT --env private/env-PREPROD -q`
3. Application tests against preprod should stay read-heavy unless a dedicated test database snapshot is in place.

Known limitations:
- Long SQL/LLM flows can legitimately run for several minutes; keep client timeouts aligned with the configured 360s/480s values.
- The service was still pending W28A-228-R2 in the deployment summary, so confirm health and readiness before each run.

## 7. Troubleshooting
- `curl -fsS https://sqlagent0.your-domain.com/api/health` should return `ready=true` with connected DB/LLM checks.
- `docker -H your-docker-host logs sqlagent0.internal.example` for runtime logs.
- If `/config` or query flows ignore expected values, inspect `private/env-PREPROD` first and confirm the Vault-backed DB URI resolves correctly.
