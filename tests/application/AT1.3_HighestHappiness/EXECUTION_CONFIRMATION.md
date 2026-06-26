# AT1.3 - Execution Confirmation (Sanitised)

**Test Suite:** AT1.3 - Highest Happiness Scores  
**Purpose:** Confirm the end-to-end API contract for ranking “happiness-style” scores (highest/top and lowest/bottom).  
**Status:** ✅ Verified (real API + real DB + real LLM; stop-on-fail)

## What was executed

- **Pytest contract test**: `tests/application/AT1.3_HighestHappiness/test_queries.py`
- **Comprehensive suite**: `tests/application/AT1.3_HighestHappiness/test_comprehensive.py`

## Evidence produced (where to look)

- **Terminal output** from the runs (real-time; includes job IDs, SQL, rows/fields, sample rows).
- **Per-test “Result Summary” blocks** emitted via `print_job_result_summary` (question + SQL + row/field counts + sample rows).

## How to re-run (required)

```bash
python3 -m pytest --env private/env-<profile> -v -s -x tests/application/AT1.3_HighestHappiness/test_queries.py
python3 tests/application/AT1.3_HighestHappiness/test_comprehensive.py --env private/env-<profile>
```

## Notes (RULES.md alignment)

- This confirmation is **sanitised** by design: it intentionally avoids embedding any dataset-specific table/column names or hardcoded numeric values.
- Validation focuses on **contract-level behaviours**:
  - SQL contains the correct ordering intent (`ORDER BY` direction) and bounded output (`LIMIT`/`TOP`)
  - Returned data contains a country identifier + numeric score
  - Returned scores are sorted in the expected direction

