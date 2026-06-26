---
template-id: T-TSS
template-version: 1.0
project: sql-agent-mcp-server
doc-last-updated: 2026-06-22T16:17:06.540682+00:00
doc-git-commit: 1f253257c9d88805cd1a2190bda353b0288b662e
doc-git-branch: main
doc-age-policy: 30d
doc-conformance-stamp: 2026-06-22T16:17:06.540682+00:00
---

# sql-agent-mcp-server — TEST-STATUS

> **Template version:** T-TSS v1.0 — overwritten by `scripts/update-test-state.py`. Do not hand-edit.

## 1. Latest run

- **Run timestamp:** 2026-06-22T16:17:06.540682+00:00
- **Commit:** `1f253257c9d88805cd1a2190bda353b0288b662e` (`main`)
- **Totals:** 58 tests | 58 passed | 0 failed | 0 skipped

## 2. Per-test status

| Test ID | Tier | Status | Last run | Commit | Known issue |
|---|---|---|---|---|---|
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.0 — Wait for service ready (context build complete)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.0b — Create profiles (10-table and 48-table)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.1 — Add group "test_query_group"` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.10 — Log verification (API log entries present)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.2 — Add user "test_query" in group` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.3 — Mint API key for test_query` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.4 — RBAC denial: test_query against unbound 48-table profile` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.5 — Bind test_query_group to 10-table profile` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.6 — Async query against bound 10-table profile` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.7 — Sync query via /query-sync` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.8 — Remove user, verify No Auth` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `01-api-base.spec.ts::Section 1 — API Base Tests › S1.9 — Remove API key and group, verify gone` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `02-webui-base.spec.ts::Section 2 — WebUI Base Tests › S2.1 — Login as admin via WebUI` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `02-webui-base.spec.ts::Section 2 — WebUI Base Tests › S2.10 — Non-admin submits query against bound profile` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `02-webui-base.spec.ts::Section 2 — WebUI Base Tests › S2.11 — Admin verifies logs in WebUI` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `02-webui-base.spec.ts::Section 2 — WebUI Base Tests › S2.2 — Navigate every page, verify no errors` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `02-webui-base.spec.ts::Section 2 — WebUI Base Tests › S2.3 — List page exercises (sort, pagination)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `02-webui-base.spec.ts::Section 2 — WebUI Base Tests › S2.4 — Create group, user, API key via WebUI` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `02-webui-base.spec.ts::Section 2 — WebUI Base Tests › S2.5 — Logout admin, login as test_query_ui` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `02-webui-base.spec.ts::Section 2 — WebUI Base Tests › S2.6 — Non-admin cannot see admin menu items` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `02-webui-base.spec.ts::Section 2 — WebUI Base Tests › S2.7 — Non-admin query against unbound profile denied` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `02-webui-base.spec.ts::Section 2 — WebUI Base Tests › S2.9 — Admin binds test user to 10-table profile` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.a — Users DataTable` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.b — Groups DataTable` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.c — API Keys DataTable` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.d — RBAC DataTable` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.e — Logs page with surface filter` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.f — Settings page (PS-73 + PS-80)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.g — Docs page (PS-74)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.h — Jobs page (PS-75 + PS-76)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.i — Login/Logout/Session/About/Menu (PS-77)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.j — MCP Console (PS-72)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.k — A2A Console (PS-72)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `03-common-conformance.spec.ts::Section 3 — Common WebUI Conformance › S3.l — Code-Viewer Widget (PS-84)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `04-project-specific.spec.ts::Section 4 — Project-Specific WebUI Tests › S4.a — Query submission async + job tracking` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `04-project-specific.spec.ts::Section 4 — Project-Specific WebUI Tests › S4.c — Results download (JSON/ASCII/CSV)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `04-project-specific.spec.ts::Section 4 — Project-Specific WebUI Tests › S4.d — Context viewer (context.json)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `04-project-specific.spec.ts::Section 4 — Project-Specific WebUI Tests › S4.f — system_context.md view` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `04-project-specific.spec.ts::Section 4 — Project-Specific WebUI Tests › S4.h — Tables browser` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `04-project-specific.spec.ts::Section 4 — Project-Specific WebUI Tests › S4.j — Config page structured` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `04-project-specific.spec.ts::Section 4 — Project-Specific WebUI Tests › S4.k — Dashboard health and metrics` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `04-project-specific.spec.ts::Section 4 — Project-Specific WebUI Tests › S4.l Phase 1 — 10-table context quality gate` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `04-project-specific.spec.ts::Section 4 — Project-Specific WebUI Tests › S4.m — Log verification` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `05-mcp-a2a.spec.ts::Section 5 — MCP/A2A WebUI E2E › S5.a — MCP Console page loads with status` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `05-mcp-a2a.spec.ts::Section 5 — MCP/A2A WebUI E2E › S5.b — MCP immediate tool call (list_tables)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `05-mcp-a2a.spec.ts::Section 5 — MCP/A2A WebUI E2E › S5.f — A2A Console page loads` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `05-mcp-a2a.spec.ts::Section 5 — MCP/A2A WebUI E2E › S5.j — Admin removes RBAC binding` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `05-mcp-a2a.spec.ts::Section 5 — MCP/A2A WebUI E2E › S5.m — Admin log verification for MCP/A2A actions` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `05-mcp-a2a.spec.ts::Section 5 — MCP/A2A WebUI E2E › S5.n — Cleanup test users` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `06-phase2-scale.spec.ts::Phase 2 — 48-table Production Profile Scale Test › P2.0 — Wait for 48-table context build` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `06-phase2-scale.spec.ts::Phase 2 — 48-table Production Profile Scale Test › P2.1 — All 48 tables have complete context` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `06-phase2-scale.spec.ts::Phase 2 — 48-table Production Profile Scale Test › P2.2 — No tables skipped, timed out, or empty` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `06-phase2-scale.spec.ts::Phase 2 — 48-table Production Profile Scale Test › P2.3 — Multi-table join query` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `06-phase2-scale.spec.ts::Phase 2 — 48-table Production Profile Scale Test › P2.4 — system_context.md covers all 48 tables` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `06-phase2-scale.spec.ts::Phase 2 — 48-table Production Profile Scale Test › P2.5 — Context viewer handles 48 tables (no freeze)` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `06-phase2-scale.spec.ts::Phase 2 — 48-table Production Profile Scale Test › P2.6 — Tables browser shows 48+ tables` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `07-url-style-a11y.spec.ts::Section 7 — URL, style, and accessibility › S7.a — legacy browser aliases redirect to canonical URLs` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |
| `07-url-style-a11y.spec.ts::Section 7 — URL, style, and accessibility › S7.b — canonical WebUI routes render with no legacy nav hrefs and zero serious axe findings` | UT/ST/IT | pass | 2026-06-22 | `1f253257` | |

## 3. Failures (detail)

_None._
