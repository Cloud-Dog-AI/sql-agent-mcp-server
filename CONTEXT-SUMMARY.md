# SQL Agent MCP Server - Context Summary

Last updated: 2026-03-30

## Current State

- Latest completed task: `W28A-494` UI Review #2 adoption for `sql-agent-mcp-server`
- Final status: complete with real local and preprod verification
- Local `tests/env-IT` stack is stopped
- No git commit was created for `W28A-494`

## Most Recent Completed Work

### W28A-494

Report:
- [W28A-494-UI-REVIEW2-SQL-AGENT-REPORT.md](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/W28A-494-UI-REVIEW2-SQL-AGENT-REPORT.md)

Core outcome:
- sql-agent monorepo app now adopts the shared `W28A-485` UI Review #2 patterns
- local monorepo Playwright is green
- live preprod monorepo Playwright is green after deploy
- temporary preprod pagination test users were cleaned up and verified removed

### Key Backend Changes

- [start_api_server.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/start_api_server.py)
  - `/status` exposes structured resource and service metrics used by the adopted UI
  - warning-only context validation no longer poisons readiness/status display
- [src/auth/password_manager.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/src/auth/password_manager.py)
  - reduced startup warning noise around password backend fallback
- [src/validation/context_validator.py](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/src/validation/context_validator.py)
  - warning-only validation summary downgraded from noisy warning logging
  - zero-row and sensitive-table sample-data warnings suppressed where appropriate
- [pyproject.toml](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/pyproject.toml)
- [requirements.txt](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/requirements.txt)
  - added `psutil` for real resource metrics

### Key Monorepo App Changes

App repo:
- `/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent`

Important files:
- [App.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/routes/App.tsx)
- [StatusPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/StatusPage.tsx)
- [DocsPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/DocsPage.tsx)
- [AdminPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/AdminPage.tsx)
- [UsersPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/UsersPage.tsx)
- [GroupsPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/GroupsPage.tsx)
- [ApiKeysPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/ApiKeysPage.tsx)
- [JobsPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/JobsPage.tsx)
- [TablesPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/TablesPage.tsx)
- [ContextPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/ContextPage.tsx)
- [ConfigPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/ConfigPage.tsx)
- [LogsPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/LogsPage.tsx)
- [McpPage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/McpPage.tsx)
- [A2APage.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/views/A2APage.tsx)
- [sqlAgentApi.tsx](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/src/lib/sqlAgentApi.tsx)

Playwright additions/stabilisation:
- [playwright.config.ts](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/playwright.config.ts)
- [fixtures.ts](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/e2e/fixtures.ts)
- [ui-review.spec.ts](/opt/iac/Development/cloud-dog-ai/cloud-dog-ai-ui-monorepo/apps/sql-agent/e2e/ui-review.spec.ts)

## Verification Evidence

### Local

- service browser batch executed earlier in `W28A-494` against `tests/env-IT`
  - result: `31 passed, 2 skipped in 171.24s`
- monorepo Playwright:
  - [w28a-494-playwright-local.log](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/w28a-494-playwright-local.log)
  - result: `13 passed (1.9m)`

### Docker / Deploy

- Docker build:
  - [w28a-494-docker-build.log](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/w28a-494-docker-build.log)
- Docker push:
  - [w28a-494-docker-push.log](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/w28a-494-docker-push.log)
  - deployed digest: `sha256:58f74e94f6e77febdfc94e2a2115c8eef906aa406dd2a1dd79897bcc6de9d040`
- Terraform:
  - [w28a-494-terraform-plan.log](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/w28a-494-terraform-plan.log)
  - [w28a-494-terraform-apply.log](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/w28a-494-terraform-apply.log)

### Preprod

- target host: `https://sqlagent0.cloud-dog.net`
- post-deploy health observed:
  - `ready:true`
  - `llm_model:"qwen3:14b"`
  - `context_validation.status:"PASSED"`
  - `tables:55`
- preprod monorepo Playwright:
  - [w28a-494-playwright-preprod.log](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/w28a-494-playwright-preprod.log)
  - result: `13 passed (1.2m)`
- targeted pagination proof:
  - [w28a-494-playwright-preprod-pw03.log](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/w28a-494-playwright-preprod-pw03.log)
  - result: `1 passed`
- post-test admin inventory sanity check:
  - only `admin` and `system` remained in preprod

## Screenshots

- before-screenshot note:
  - [README.md](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/W28A-494-before-screenshots/README.md)
- after screenshots:
  - [W28A-494-after-screenshots](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/W28A-494-after-screenshots)

## Important Operational Notes

- Do not claim exact pre-change before screenshots exist; they do not. This was documented honestly in `W28A-494`.
- No shared-package blocker remains for the sql-agent app under `W28A-494`; the required shared components from `W28A-485` were sufficient.
- If resuming on a new task, treat the current dirty worktree as authorised baseline unless the user says otherwise.
- Do not use SSH for preprod work.
- Do not create custom config or Vault resolvers; use existing `cloud_dog_config` paths only.

## Suggested Restart Point For Next Agent

1. Read [W28A-494-UI-REVIEW2-SQL-AGENT-REPORT.md](/opt/iac/Development/cloud-dog-ai/sql-agent-mcp-server/working/W28A-494-UI-REVIEW2-SQL-AGENT-REPORT.md).
2. Treat `W28A-494` as the latest verified UI/deploy checkpoint.
3. If more preprod work is needed, start from the deployed digest `sha256:58f74e94f6e77febdfc94e2a2115c8eef906aa406dd2a1dd79897bcc6de9d040`.
