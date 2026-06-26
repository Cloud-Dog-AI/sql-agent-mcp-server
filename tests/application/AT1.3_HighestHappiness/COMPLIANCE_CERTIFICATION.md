# AT1.3 - Compliance Certification (Sanitised)

**Test ID:** AT1.3 - Highest Happiness  
**Review Date:** 10 January 2026  
**Status:** ✅ Verified (RULES.md-aligned; real execution + code review)

## Certification scope

This certification covers:
- `tests/application/AT1.3_HighestHappiness/test_queries.py` (pytest contract test)
- `tests/application/AT1.3_HighestHappiness/test_comprehensive.py` (7-case suite)
- Supporting documentation in this folder (sanitised to avoid schema-specific examples)

## RULES.md alignment checklist

- **Real systems only**: ✅ API-only execution against a running server (real DB + real LLM via the server)
- **No hardcoded values**: ✅ configuration-driven for URL, API key, timeout, log lines, response folder
- **Stop on failure**: ✅ pytest run uses `-x`; comprehensive script exits non-zero on any failed case
- **Forensic validation**: ✅ validates job status, SQL ordering intent, data shape, and ordering direction
- **End results displayed**: ✅ result summaries printed (question, SQL, row/field counts, sample rows)

## Notes

- This file is **sanitised** to avoid embedding dataset-specific schema details (table/column names) or hardcoded numeric outputs.

