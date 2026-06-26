# Changelog

## 0.3.4 - 2026-04-05
- Added `trace_id` and `request_id` emission in the audit schema and audit logger defaults.
- Normalised audit middleware actor roles from `roles` and `groups`, propagated `user-agent`, and enforced default actor role/IP fields in package-managed audit payloads.
- Bound integrity verifier app-log emissions to the configured service name, service instance, and environment.
- Enforced `0700` permissions on log directories and `0600` on audit and integrity files, while preserving `0644` for application log files.

## 0.3.1 - 2026-03-25
- Added public publication documentation set for package release readiness.
- Normalised package ignore rules for working, private, archive, logs, dist, and database artefacts.
- Reviewed source for publish-safety blockers.
