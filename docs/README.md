# Documentation Index

This folder contains the publication-safe technical documentation set for SQL Agent MCP Server.

## Core
- `docs/REQUIREMENTS.md` - functional/non-functional requirements, MCP mode obligations, quality gates
- `docs/ARCHITECTURE.md` - runtime topology, component layering, MCP transport architecture
- `docs/TESTS.md` - test regime, managed Docker test containers, restart/no-rebuild contract tracking
- `docs/STATUS.md` - current release-candidate status snapshot

## Interfaces
- `docs/API_SERVER.md` - REST API server behaviour and operational contract
- `docs/API_DOCUMENTATION.md` - endpoint-level API reference
- `docs/MCP_SERVER.md` - MCP transport modes and endpoint semantics
- `docs/A2A_SERVER.md` - A2A websocket interface behaviour
- `docs/WEB_UI.md` - web UI behaviour and proxying model

## Operations
- `docs/DOCKER.md` - build/runtime container operations and healthcheck behaviour
- `docs/PARAMETERS.md` - configuration reference
- `docs/CONTEXT_GENERATION.md` - context build pipeline behaviour
- `docs/PROMPTS.md` - prompt layer documentation

## Documentation Standards Applied
- No private environment hostnames or registry endpoints in published docs
- Example credentials are non-secret placeholders only
- Test/process docs aligned with `RULES.md` and current integration/system suites
