---
template-id: T-CHG
template-version: 1.0
project: sql-agent-mcp-server
doc-last-updated: 2026-06-14T17:35:58Z
doc-conformance-stamp: 2026-06-14T17:35:58Z
---

# sql-agent-mcp-server — Changelog

_Created by W28C-1710a recovery to receive carry-forward content from `archive/2026-06-12/`._



<!-- W28C-1710a recovery: full content from archive/2026-06-12/STATUS.md (archived sha256=ac8c3885ed5e, 36 lines) -->

## Recovered domain content — `archive/2026-06-12/STATUS.md` (36 lines)

_This section carries forward the full content of the archived predecessor doc verbatim. Topic checklist + SHA256 chain in `cloud-dog-ai-platform-standards/working/evidence/W28C-1710a/per-doc/sql-agent-mcp-server/STATUS.md.topics.tsv`. Archive contents are unchanged (sha256 stable)._

Updated: 2026-03-10

## Release Candidate Status

- Full 48-table context rebuild completed successfully in local Docker.
- Runtime readiness confirmed on `sql-agent-cleanup-test-48`.
- Context validation passed cleanly (`errors=0`, `warnings=0`).
- MCP mode compliance and stdio coverage are in place.

## Current Verified Result (Model Profiles)

1. Endpoint: `https://llm1.your-domain.com`
- Model: `qwen3.5:9b`
- Scope: full 48-table build and validation
- Result: `PASSED` (`tests_run=1505`, `tests_passed=1505`, `tests_failed=0`)

2. Endpoint: `https://llm2.your-domain.com`
- Model: `qwen3:14b`
- Scope: full 48-table build and validation + AT5.1 targeted app suite
- Result:
  - context: `PASSED` (`tests_run=1505`, `tests_passed=1505`, `tests_failed=0`)
  - AT5.1: `2 passed`

Durability controls now verified for qwen3:14b:
- `agent.model_overrides.qwen3_14b.json_response_format=false`
- `llm.think=false`

Evidence pointers:
- `docs/TESTS.md`
- `CONTEXT_SUMMARY.md`
- `test_results/model_runs/2026-03-10_llm1_qwen3_5_9b_48_success.md`
- `test_results/model_runs/2026-03-10_llm2_qwen3_14b_48_success.md`

## Open Item

1. Re-run full AT model comparison suite across both validated 48-table profiles and publish side-by-side quality/performance deltas.


<!-- W28C-1710a recovery: full content from archive/2026-06-12/TASKS.md (archived sha256=f670eeb45310, 16 lines) -->

## Recovered domain content — `archive/2026-06-12/TASKS.md` (16 lines)

_This section carries forward the full content of the archived predecessor doc verbatim. Topic checklist + SHA256 chain in `cloud-dog-ai-platform-standards/working/evidence/W28C-1710a/per-doc/sql-agent-mcp-server/TASKS.md.topics.tsv`. Archive contents are unchanged (sha256 stable)._

# Tasks

## Current Delivery Tracks
| Workstream | Status | Notes |
|------------|--------|-------|
| Runtime surfaces | Complete | Source files detected: `src/servers/a2a/a2a_server.py`, `src/servers/api/api_server.py`, `src/servers/mcp/mcp_server.py`, `src/servers/web/web_server.py`, `start_a2a_server.py`, `start_api_server.py`, `start_mcp_server.py`, `start_web_server.py`. |
| API documentation | Complete | `docs/API_DOCUMENTATION.md` reviewed against source inventory. |
| MCP documentation | Complete | `docs/MCP_DOCUMENTATION.md` reviewed against source inventory. |
| Configuration reference | Complete | `docs/PARAMETERS.md` and `docs/ENV-REFERENCE.md` regenerated from `defaults.yaml`. |
| Deployment guidance | Complete | `docs/DEPLOY.md` and `docs/DOCKER.md` refreshed with shareable examples. |
| Test catalogue | Complete | `docs/TESTS.md` refreshed from the current repository inventory. |

## Next Review Cycle
1. Re-run the release-relevant test tiers in the intended deployment environment.
2. Update API and MCP inventories whenever routes or tool contracts change.
3. Keep any non-standard topical docs aligned with the canonical set listed in this repository.
