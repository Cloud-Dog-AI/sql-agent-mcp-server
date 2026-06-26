---
template-id: T-A2A
template-version: 1.0
applies-to: docs/A2A-REFERENCE.md
registry: service
required: must-have
when-applicable: ""
template-last-updated: 2026-06-12
template-owner: platform-standards

project: sql-agent-mcp-server
doc-last-updated: 2026-06-12
doc-git-commit: f742f5f30d4f0b20a0a43c35f6691057b8edcff7
doc-git-branch: main
doc-source-shas: []
doc-age-policy: 90d
doc-conformance-stamp: 2026-06-12T12:00:00Z
---

# sql-agent-mcp-server — A2A-REFERENCE

> **Template version:** T-A2A v1.0 — Agent-to-Agent endpoint surface.

## 1. Auth model
A2A auth (`api_key` typically); service-key vs role-key forwarding; RBAC enforcement point.

## 2. Endpoints

| Method | Path | Auth | RBAC | Summary |
|---|---|---|---|---|

## 3. Message envelope
A2A request/response shape; correlation IDs; streaming behaviour.

## 4. Tools (re-exposed)
List of tools available via A2A and their MCP-equivalent.

## 5. Examples
**You MUST include:** at least one worked A2A call from an upstream service.

## 6. Cross-references
- [API-REFERENCE.md](API-REFERENCE.md)
- [MCP-REFERENCE.md](MCP-REFERENCE.md)
- PS-72-mcp-a2a-webui.md
- PS-72b-agent-to-agent.md

## 7. Project-specific notes



<!-- W28C-1710a recovery: full content from archive/2026-06-12/A2A_SERVER.md (archived sha256=7b2743c010d0, 35 lines) -->

## Recovered domain content — `archive/2026-06-12/A2A_SERVER.md` (35 lines)

_This section carries forward the full content of the archived predecessor doc verbatim. Topic checklist + SHA256 chain in `cloud-dog-ai-platform-standards/working/evidence/W28C-1710a/per-doc/sql-agent-mcp-server/A2A_SERVER.md.topics.tsv`. Archive contents are unchanged (sha256 stable)._

# A2A Server Documentation

Last updated: 2026-03-08

## Overview

The A2A server provides websocket agent-to-agent access and proxies query/job operations to the API server.

## Configuration Keys

- `a2a_server.host`
- `a2a_server.port`
- `a2a_server.tls`
- `a2a_server.require_client_api_key`
- `a2a_server.client_api_key_header`
- `a2a_server.api_base_url`

## Runtime Contract

1. Authenticated websocket session handling when enabled.
2. API-aligned job lifecycle contracts (status, completion, error semantics).
3. Request provenance tagging toward API backend.

## Security

- No backend credentials are exposed to A2A clients.
- API key enforcement is config-driven.
- TLS behaviour is certificate/config controlled.

## Coverage

- `tests/integration/IT2.2_A2AProtocol/test_a2a_protocol_comprehensive.py`
- `tests/system/ST1.4_A2AServerReadiness/test_a2a_server_readiness.py`
- `tests/system/ST1.9_A2AStreamingLoadSoak/test_a2a_streaming_load_soak.py`
- `tests/application/AT4.1_A2AApplication/test_a2a_application_scenarios.py`
