# AT1.3 - Ready for Production (Sanitised)

**Suite:** AT1.3 - Highest Happiness Scores  
**Status:** ✅ Verified by execution (stop-on-fail; real systems)

## What “ready” means here

- The test suite validates a **stable API contract** for ranking queries:
  - Highest/top rankings use DESC ordering
  - Lowest/bottom rankings use ASC ordering
  - Output is bounded (`LIMIT`/`TOP`)
  - Output contains a country identifier and a numeric score

## Compliance alignment

- **Rule source**: `RULES.md`
- **No hardcoded values**: API URL, API key, timeouts, and log limits are configuration-driven
- **Real systems only**: API-only tests against a running server (real DB + real LLM behind it)
- **Forensic output visibility**: each test prints an end-result summary (question, SQL, row/field counts, sample rows)

## How to run

```bash
python3 -m pytest --env private/env-<profile> -v -s -x tests/application/AT1.3_HighestHappiness/test_queries.py
python3 tests/application/AT1.3_HighestHappiness/test_comprehensive.py --env private/env-<profile>
```

