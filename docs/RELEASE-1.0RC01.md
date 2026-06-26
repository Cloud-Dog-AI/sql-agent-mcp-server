# sql-agent-mcp-server 1.0RC01 Release Notes

## Stream-C WebUI/E2E

- Canonical W28E WebUI taxonomy is implemented for login, dashboard, query, context, tables, audit log, admin users/groups/API keys/roles/RBAC, developer API/MCP/A2A consoles, system jobs, settings, and about.
- Legacy WebUI aliases now return HTTP 308 to canonical routes while preserving query strings.
- The WebUI bundle uses canonical links for Audit, Developer, Admin, Jobs, Settings, and About surfaces.
- The Roles/RBAC UI has a Web-tier permissions catalogue endpoint for browser parity.
- Style and accessibility fixes cover contrast, upload label, JSON block labelling, tabs roles, and authenticated developer-console fetching.
- Official local Docker Playwright evidence: 58 tests passed, 0 failed, 0 skipped.
- URL/style/a11y evidence: 18 canonical page screenshots, 19 legacy redirect rows, zero serious or critical axe findings, and zero console/network failures in the Section 7 capture.
- Phase 2 scale evidence proves the 48-table production context, no skipped/empty tables, multi-table query execution, and 48-table WebUI browsing.

## Release Proof

The Stream-C evidence pack is under:

`cloud-dog-ai-platform-standards/working/evidence/W28E-1806C/current/`

Release closure requires pushed source/UI/evidence commits, preprod digest parity, preprod smoke, checksum verification, and final evidence validator PASS.
