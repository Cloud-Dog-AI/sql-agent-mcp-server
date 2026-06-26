# AT1.3 - Compliance Certification (Sanitised)

**Test Suite:** AT1.3 - Highest Happiness Scores  
**Scope:** Application-level (API contract)  
**Compliance target:** `RULES.md` (no hardcoded values; real systems; stop-on-fail; forensic output validation)

## Certified behaviours

- **Configuration-driven**:
  - Requires `--env <env-file>` (must fail without it)
  - Uses config for API URL, API key, timeouts, and log retrieval limits
- **Real systems only**:
  - Calls the real API server endpoints (`/query`, `/jobs/{id}`, `/jobs/{id}/result?format=json`, `/logs`)
  - Uses the real DB and real LLM via the running server
- **Output validation (forensic)**:
  - Confirms job lifecycle: submitted → completed (or expected failure for negative cases)
  - Confirms SQL shape appropriate for ranking (ordering + bounded output)
  - Confirms data shape: country identifier + numeric score
  - Confirms ordering: DESC for highest/top; ASC for lowest/bottom
- **End results displayed**:
  - Each test prints a result summary (question, SQL, row/field counts, sample rows)

## What is intentionally not embedded here

To remain dataset-agnostic and avoid hardcoded schema/data references, this certification does **not** include:
- Specific table or column names
- Specific country/value examples
- “Exact SQL” snippets tied to one dataset

For full run evidence, use the terminal output produced by the test runs.

