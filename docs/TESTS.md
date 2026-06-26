---
template-id: T-TST
template-version: 1.1
applies-to: docs/TESTS.md
project: sql-agent-mcp-server
doc-last-updated: 2026-06-18T00:00:00Z
doc-git-commit: 753dfaff09991da469be648db68c92ec34c736e8
doc-git-branch: main
doc-age-policy: 90d
doc-conformance-stamp: 2026-06-12T16:37:17Z
req-trace-version: 1.0
total-tests: 0
coverage-percent: 0
---

# Tests

## Service Scope
Natural-language-to-SQL orchestration with API, Web, MCP, and A2A contracts, context inspection, and governed execution controls.

## Test Inventory
| Tier | Present | Traces To | Notes |
|------|---------|-----------|-------|
| `quality` | Yes | `NFR-1`, `NFR-2` | Repository contains the `quality` test tier. |
| `unit` | Yes | `FR-1`, `FR-2`, `NFR-3` | Repository contains the `unit` test tier. |
| `system` | Yes | `FR-3`, `NFR-4` | Repository contains the `system` test tier. |
| `integration` | Yes | `FR-4`, `FR-5`, `R-DB-1` | Repository contains the `integration` test tier. |
| `application` | Yes | `FR-6`, `FR-7`, `NFR-5` | Repository contains the `application` test tier. |
| `business` | Yes | `FR-8` | Repository contains the `business` test tier. |
| `fixtures` | Yes | `NFR-6` | Repository contains the `fixtures` test tier. |

## Current Evidence Model
- The repository keeps execution evidence in repo-local working reports and rerunnable pytest suites.
- Before release, rerun the relevant `QT`, `UT`, `ST`, `IT`, and `AT` tiers against the intended environment overlays.
- This document records the current catalogue rather than claiming a release verdict.

## W28E-1806C Stream-C WebUI/E2E Release Evidence

| Test ID | Tier | Requirement | Surface | Command | Latest result |
|---|---|---|---|---|---|
| `W28E-1806C-PW-LOCAL-DOCKER` | AT | `FR-52` to `FR-63`, `CSR-035`, `WSC-001` to `WSC-020`, `WURL-001` to `WURL-014` | WebUI/API/MCP/A2A | `cd tests/e2e/w28e && npx playwright test` | 58 passed, 0 failed, 0 skipped; JUnit: `cloud-dog-ai-platform-standards/working/evidence/W28E-1806C/current/07-local-docker-playwright-junit.xml` |
| `W28E-1806C-PW-URL-A11Y` | AT | `PS-WEBUI-URL-CANONICAL`, `PS-WEBUI-STYLE-COMPONENTS` | WebUI | `npx playwright test 07-url-style-a11y.spec.ts` | 18 canonical page captures, 19 legacy 308 redirect rows, zero serious or critical axe findings |
| `W28E-1806C-PW-SCALE` | AT | `FR-104`, `FR-105`, `UC-81`, `UC-82`, `UC-83` | WebUI/API | `npx playwright test 06-phase2-scale.spec.ts` | 48-table production context gate passed; no skipped or empty tables |
| `W28E-1806C-PW-MCP-A2A` | AT | `UC-62`, `UC-63`, `UC-64` to `UC-76` | WebUI/MCP/A2A | `npx playwright test 05-mcp-a2a.spec.ts` | MCP console, A2A console, RBAC cleanup, and audit checks passed |

## W28A-748 IDAM Thread-B Tests

| Test ID | Tier | Requirement | Surface | Command |
|---|---|---|---|---|
| `T0-SQL-IDAM-SCHEMA` | smoke | service DB creates shared `rbac_bindings`, `resource_types`, and `resource_instances` tables | local DB/schema | `python3 -m pytest tests/smoke/test_w28a_748_sql_idam_cascade.py --env tests/env-UT -q` |
| `T3-SQL-CASCADE` | smoke/e2e basis | group-admin membership cascade grants one `database_profile` read, list filters to that profile, write/other-profile denied, removal revokes | shared IDAM resolver used by API/MCP/A2A/WebUI backend decisions | `python3 -m pytest tests/smoke/test_w28a_748_sql_idam_cascade.py --env tests/env-UT -q` |
| `T2-SQL-ADMIN-WILDCARD` | smoke | admin wildcard remains all-resource while group-scoped member is restricted | shared IDAM resolver | `python3 -m pytest tests/smoke/test_w28a_748_sql_idam_cascade.py --env tests/env-UT -q` |

## Standard Commands
```bash
python3 -m pytest tests/quality --env tests/env-QT -q
python3 -m pytest tests/unit --env tests/env-UT -q
python3 -m pytest tests/system --env tests/env-ST -q
python3 -m pytest tests/integration --env tests/env-IT -q
python3 -m pytest tests/application --env tests/env-AT -q
```

## Notes
- Top-level test directories present: `__pycache__`, `application`, `archive`, `business`, `fixtures`, `integration`, `quality`, `schema`, `setup`, `system`, `test_logs`, `test_results`, `unit`.
- Environment overlays and private credentials are intentionally not published in this document set.

## Recent Execution Evidence

### W28A-413-B - Cache Decorator Integration
- No-LLM verification gate:
  - command: `./.venv/bin/python -m pytest tests/ --env tests/env-UT -m "not llm and not heavy" -x -q`
  - result: `123 passed, 17 skipped, 434 deselected, 21 warnings in 11.48s`
  - evidence: `working/w28a-413b-ut.log`
- Cache integration suite:
  - command: `./.venv/bin/python -m pytest tests/integration/IT_CacheIntegration/ --env <your-it-env-file> -v --tb=short`  (supply backend credentials via the environment)
  - result: `8 passed in 205.10s`
  - evidence: `working/w28a-413b-it-cache.log`
- Cache performance suite:
  - command: `./.venv/bin/python -m pytest tests/integration/IT_CachePerformance/ --env <your-it-env-file> -v --tb=short -s`  (supply backend credentials via the environment)
  - result: `5 passed in 206.81s`
  - evidence: `working/w28a-413b-it-performance.log`
- Performance highlights:
  - single-query cold vs hot: `5.510s` -> `0.000s`
  - batch-10 average hot path: `5.530s` cold -> `0.000s` cached
  - stats delta: `{'hits': 5, 'misses': 1, 'entries': 1}`, hit rate `83.33%`
  - invalidation proof: `5.540s` cold -> `0.000s` cached -> `5.140s` after invalidation

### IT2.24 - Tier 2 LLM Granite
- Suite: `tests/integration/IT2.24_LLMTier2Granite/`
- 10-table granite baseline:
  - command: `python3 -m pytest tests/integration/IT2.24_LLMTier2Granite/ --env tests/env-IT-granite -v --tb=short -s`
  - result: `5 passed in 89.11s`
  - evidence: `working/w28a-414-tier2-new-tests.log`
- 48-table granite rerun:
  - command: `./.venv/bin/python -m pytest tests/integration/IT2.24_LLMTier2Granite/ --env tests/env-IT-granite-48 -v --tb=short -s`
  - result: `5 passed in 100.79s`
  - evidence: `working/w28a-414-r2-tier2-48.log`
- Precheck evidence:
  - `granite4:tiny-h` confirmed on `https://llm.example.com/api/tags`
  - live database table count: `56`
  - workload cap for rerun: `CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT=48`

---

## W28A-888 Test Gap Summary (2026-04-10)

### Tests Needed for New Requirements

| FR ID | Section | Test Type | Description | Priority |
|-------|---------|-----------|-------------|----------|
| FR-88 | c | Playwright | CSV download from query results panel | HIGH |
| FR-89 | c | Playwright | ASCII download from query results panel | MEDIUM |
| FR-90 | c | Playwright | Download buttons in Jobs detail dialog | HIGH |
| FR-91 | e | Playwright + IT | Rebuild single table from Context page | HIGH |
| FR-92 | e | Playwright + IT | Gap fill action on Context page | MEDIUM |
| FR-93 | e | Playwright | Validation drill-down (per-table, per-field) | MEDIUM |
| FR-94 | f | Playwright | Rendered markdown viewer for system_context | HIGH |
| FR-95 | f | Playwright + IT | Regenerate system context button | HIGH |
| FR-96 | g | Playwright + IT | Per-table metadata editing | HIGH |
| FR-97 | g | Playwright + IT | Global metadata editor | MEDIUM |
| FR-98 | h | Playwright | Field-level schema detail display | MEDIUM |
| FR-99 | h | Playwright | Sample data preview action | LOW |
| FR-100 | i | Playwright | Dedicated i18n management page | HIGH |
| FR-101 | i | Playwright + IT | Language build action | HIGH |
| FR-102 | i | Playwright | Language removal action | MEDIUM |
| FR-103 | i | Playwright | Translation coverage metrics | MEDIUM |
| FR-104 | l | ST + AT | 10-table context scale test | HIGH |
| FR-105 | l | ST + AT | 48-table context scale test | HIGH |
| FR-106 | m | Playwright | Query event correlation filter | MEDIUM |
| FR-107 | m | Playwright | Context rebuild event correlation | MEDIUM |

### Existing Test Coverage Summary

| Tier | Suites | Approx Tests | Status |
|------|--------|-------------|--------|
| Quality | 4 | 20+ | Passing |
| Unit | 20 | 200+ | 17 pre-existing failures |
| System | 12+ | 50+ | Passing |
| Integration | 26 | 100+ | Passing |
| Application | 70+ | 150+ | Passing |
| Playwright | 5 files | 16+ | Passing |

## 2. Coverage map

Mandatory 10-column schema per PS-REQ-TEST-TRACE v1.0 §4.2. Active pytest collection now requires tier, surface, and `@pytest.mark.req(...)` bindings; W28E-1806A retired the remaining active orphan decorators by binding them to existing `FR`, `CS`, or `NF` rows.

| Test ID | Tier | Use case | Requirement | Surface | Scenario | Variants | Env files | Known issue | Last run commit |
|---|---|---|---|---|---|---|---|---|---|

## W28E-1806A Stream-A Test Design Catalogue

These rows capture design-level test intent for the 2026-06-18 sqlagent operator notes and E2E list. This lane did not mutate implementation or claim fresh product execution.

| Test ID | Tier | Use case | Requirement | Surface | Scenario | Variants | Env files | Known issue | Last run commit |
|---|---|---|---|---|---|---|---|---|---|
| `W28E-1806A-AT-QUERY-ASYNC` | `AT` | `UC-01`, `UC-19`, `UC-27` | `FR-01`, `FR-19`, `FR-27` | `webui`, `api` | Submit async query, observe non-empty job list, job detail state, poll-to-completion up to 480s, and stable result display. | normal completion; timeout budget; stale refresh guard | `tests/env-AT`, `tests/env-IT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-AT-QUERY-SYNC` | `AT` | `UC-02`, `UC-23`, `UC-25` | `FR-02`, `FR-23`, `FR-25` | `webui`, `api` | Submit sync query, verify timeout/error presentation, cancellation affordance, and deterministic API/WebUI error contract. | success; timeout; cancel | `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-AT-RESULT-DOWNLOADS` | `AT` | `UC-03`, `UC-21` | `FR-03`, `FR-88`, `FR-89`, `FR-90` | `webui`, `api` | Verify JSON, CSV, ASCII, and markdown/download affordances from result and job-detail views, including large result handling. | small result; large result; completed job | `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-IT-CONTEXT-LIFECYCLE` | `IT` | `UC-09` to `UC-18` | `FR-09` to `FR-18`, `FR-91`, `FR-92`, `FR-93` | `api`, `webui` | Build, rebuild, validate, gap-fill, inspect structured context, drill into table/field status, and assert stale-priority ordering. | one-table; ten-table; missing metadata | `tests/env-IT`, `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-AT-SYSTEM-CONTEXT` | `AT` | `UC-12`, `UC-15` | `FR-94`, `FR-95` | `webui`, `api` | Render `system_context` as markdown, trigger regeneration, and verify the primary view is structured for operators rather than raw JSON or field-name dumps. | existing context; regenerated context | `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-IT-METADATA-ADMIN` | `IT` | `UC-39` to `UC-44` | `FR-39` to `FR-44`, `FR-96`, `FR-97` | `api`, `webui` | View/edit global and per-table metadata, run gap analysis, apply zero-as-missing policy, and verify context/query flows consume critical metadata. | global edit; table edit; missing-zero toggle | `tests/env-IT`, `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-AT-TABLES-BROWSER` | `AT` | `UC-17`, `UC-60` | `FR-17`, `FR-60`, `FR-98`, `FR-99` | `webui`, `api` | List all tables, inspect field metadata, preview sample rows, and assert RBAC-sensitive action visibility. | read-only; read-write; admin | `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-IT-I18N-LIFECYCLE` | `IT` | `UC-84` to `UC-87` | `FR-84` to `FR-87`, `FR-100` to `FR-103` | `api`, `webui` | Build language context, view status/coverage, remove cached language data, and submit a non-English query against the active profile. | Spanish; second language; removal | `tests/env-IT`, `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-AT-CONFIG-SETTINGS` | `AT` | `UC-34` to `UC-38`, `UC-56` | `FR-34` to `FR-38`, `FR-56`, `CFG-01` to `CFG-13` | `webui`, `api`, `mcp`, `a2a` | Exercise structured, masked connection profile CRUD and JSON query/widget flows with RBAC denial checks. | admin; non-admin; service principal | `tests/env-AT`, `tests/env-IT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-AT-DASHBOARD-OBSERVABILITY` | `AT` | `UC-45` to `UC-52` | `FR-45` to `FR-52` | `webui`, `api` | Verify live health, readiness, metrics, quick actions, recent activity, and audit status without stale or contradictory state. | ready; startup incomplete; error diagnostics | `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-AT-DOCS-PANELS` | `AT` | `UC-61`, `UC-63`, `UC-73` to `UC-76` | `FR-61`, `FR-63`, `FR-73` to `FR-76` | `webui`, `api`, `a2a` | Render Swagger/OpenAPI and A2A docs from the UI, verify endpoint/action completeness, and assert navigation remains authenticated. | API docs; A2A docs | `tests/env-AT`, `tests/env-IT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-IT-MCP-CONSOLE` | `IT` | `UC-62`, `UC-64` to `UC-72` | `FR-62`, `FR-64` to `FR-72` | `mcp`, `webui` | Verify MCP tool inventory, `get_context`, `list_tables`, structured history timestamps, smart JSON rendering, health layout, and supported transports. | stdio; HTTP JSON-RPC; streamable HTTP; legacy SSE | `tests/env-IT`, `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-AT-PROFILE-ABOUT` | `AT` | `UC-28` to `UC-33`, `UC-57` | `FR-28` to `FR-33`, `FR-57` | `webui`, `api` | Verify profile/about/session views show accurate product identity, URL, version, and current user/RBAC state. | admin; read-only; service denied WebUI session | `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-IT-CACHE-CONTRACT` | `IT` | `UC-01`, `UC-09`, `UC-66` | `CACHE-01` to `CACHE-12`, `NF-013` | `api`, `mcp`, `internal` | Verify cache keying, TTL, context/model/prompt invalidation, manual flush, hit/miss logging, and platform cache package use. | in-memory; Redis/Valkey; disabled cache | `tests/env-IT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-ST-CONTEXT-SCALE` | `ST` | `UC-81`, `UC-82`, `UC-83` | `FR-104`, `FR-105`, `NFR-14` | `api`, `internal` | Build and validate context at 10-table then 48-table scale, recording quality status and duration. | 10 tables; 48 tables; model swap | `tests/env-ST`, `tests/env-IT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |
| `W28E-1806A-QT-AUDIT-CORRELATION` | `QT` | `UC-48`, `UC-49`, `UC-50` | `FR-106`, `FR-107`, `NF-019` | `api`, `webui`, `internal` | Verify audit/log correlation, redaction, append-only persistence, actor/outcome/timestamp fields, and absence of missing or rogue entries. | query; context rebuild; admin mutation | `tests/env-QT`, `tests/env-AT` | Design row only; no product execution in this lane. | `84a130e1120c6dae092240388a083fa800dcc6a5` |


<!-- W28C-1710b design-delta additions (2026-06-14T18:01:23Z) -->

## W28C-1710b design-delta — planned tests catalogue (T-TST v1.1 10-col schema)

Per T-TST v1.1, the planned tests catalogue carries 10 columns: `test-id | tier | use-case | requirement | surface | scenario | variants | env-files | known-issue | last-run-commit`. Test binding (replacement of probe markers with `@pytest.mark.req("FR-NNN")`) is W28C-1711 work.

Consolidation rules (per W28C-1711):

1. One primary test per FR-NNN; variants via `pytest.parametrize`.
2. Common scenarios (login, RBAC matrix, anon-denied) in `tests/helpers/`.
3. Cross-surface FR uses parametrized test file; not duplicate files.
4. Every `surface: webui` FR has a Playwright test (cookie-login + RBAC matrix + screenshot + DOM-assert + console-error-gate + CW-pattern).
5. Every `surface: api|mcp|a2a` FR has a protocol-level test.
6. Every `CS-NNN` binds to `@pytest.mark.negative` test with expected denial code.
7. CRUD-applicable entities have C/R/U/D coverage.
8. Orphan retirement requires knowledge-extract worksheet.
