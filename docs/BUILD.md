---
template-id: T-BLD
template-version: 1.0
applies-to: docs/BUILD.md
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

# Build Guide

Last updated: 2026-03-12

## Prerequisites

- Python 3.12+
- `pip`
- Docker with buildx
- Vault bootstrap file at `.env.local`

## Local Python Environment

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Platform-package dev install (when enabled for this repo):
```bash
pip install -e ".[dev]" --index-url https://your-package-index/simple/
```

## Run Locally

```bash
./server_control.sh --env tests/env-IT start api
./server_control.sh --env tests/env-IT start web
./server_control.sh --env tests/env-IT start mcp
./server_control.sh --env tests/env-IT start a2a
```

## Build Docker Image

Use the project-mandated build script:
```bash
./docker-build.sh <version-tag>
```

Examples:
```bash
./docker-build.sh latest
./docker-build.sh rc-20260312
```

## Lint and Type Checking

```bash
python3 -m pytest tests/unit --env tests/env-UT -q
```

(Additional lint/type tooling can be added when standardised in this repo.)

## Test by Tier

```bash
python3 -m pytest tests/quality --env tests/env-QT -q
python3 -m pytest tests/unit --env tests/env-UT -q
python3 -m pytest tests/system --env tests/env-ST -q
python3 -m pytest tests/integration --env tests/env-IT -q
python3 -m pytest tests/application --env tests/env-AT -q
```

## Notes

- Always pass `--env`.
- Follow fail-fast protocol in `RULES.md`.

## Publication Build Reference

### Dockerfile Location

- Dockerfile: `Dockerfile`
- Build script: `docker-build.sh`
- Primary compose/runtime file: `docker-compose.yml`

### Registry Push

```bash
cd ./sql-agent-mcp-server
set -a; source .env.local
bash docker-build.sh latest
docker push registry.example.com/cloud-dog/sql-agent-mcp-server:latest
```

### Standard Build Arguments and Prerequisites

- `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` when required by the host environment
- Cloud-Dog CA bundle if private trust material is needed
- Vault-backed credentials for private package indexes and registry access
- BuildKit-enabled Docker where the project build script expects it
