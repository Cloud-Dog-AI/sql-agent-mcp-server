---
template-id: T-LTR
template-version: 1.0
applies-to: docs/LLM-TEST-RESULTS.md
registry: service
required: conditional
when-applicable: "LLM-using service"
template-last-updated: 2026-06-12
template-owner: platform-standards

project: sql-agent-mcp-server
doc-last-updated: 2026-06-18
doc-git-commit: a57be375b100c71f052244ff6dabb2cd7c6eef9f
doc-git-branch: main
doc-source-shas: []
doc-age-policy: 90d
doc-conformance-stamp: 2026-06-18T00:00:00Z
---

# LLM Test Results

Date: 2026-04-14 (revised)

## Scope

- Instruction: `W28A-924` (Ollama Phase 1 only)
- Scenario set: `schema-aligned-v2`
- All models tested with their model-specific proven settings per rewritten instruction
- qwen3.5 models: THINK=false, STOP=[]
- qwen3:14b: temperature=0.0 (vault template)
- granite4 models: env-IT-granite / env-IT-granite-48 (temp=0.2, num_predict=2048)
- gemma4 models: qwen defaults (exploratory, no proven config)

## Per-Model Settings (EXACT settings used)

| Model | Endpoint | Temp | Top K | Top P | Num Predict | Num Ctx | Timeout | THINK | Env File | Smoke | AT |
|-------|----------|------|-------|-------|-------------|---------|---------|-------|----------|-------|-----|
| qwen3.5:9b | llm1 | 0.1 | 40 | 0.9 | 32768 | 32768 | 480s | false | env-ST/env-AT | 7/7 | 3/3 PASS |
| qwen3.5:27b | llm2 | 0.1 | 40 | 0.9 | 32768 | 32768 | 480s | false | env-ST/env-AT | 7/7 | 3/3 PASS |
| qwen3:14b | llm1 | 0.0 | 40 | 1.0 | 32768 | 32768 | 480s | null | env-ST/env-AT | 7/7 | 3/3 PASS |
| ibm/granite4:tiny-h | llm1 | 0.2 | — | — | 2048 | — | 180s | — | env-IT-granite | 5/7 | FAIL |
| ibm/granite4:small-h | llm2 | 0.2 | — | — | 2048 | — | 300s | — | env-IT-granite-48 | 7/7 | FAIL |
| gemma4:e4b | llm1 | 0.1 | 40 | 0.9 | 32768 | 32768 | 480s | null | env-ST/env-AT | 7/7 | FAIL |
| gemma4:26b | llm2 | 0.1 | 40 | 0.9 | 32768 | 32768 | 480s | null | env-ST/env-AT | 6/7 | FAIL |

## Smoke Test Queries

| Test | Query | Source | Quality Check |
|------|-------|--------|---------------|
| SQ1 | "Show all tables" | Universal | Syntactically valid |
| SQ2 | "Show corruption perception index for Chad for the latest year" | AT1.13 | Correct WHERE filter |
| SQ3 | "Show average cancer incidence rate per country" | AT1.7 adapted | Correct GROUP BY |
| SQ4 | "Show countries with their corruption perception index and annual vacation days for the latest year" | AT1.9 adapted | Correct JOIN |
| SQ5 | "Identify the most corrupt countries" | AT1.1 | Correct scale (ASC) |
| SQ6 | "flurble the zorp" | Universal | No crash |
| SQ7 | "Show countries with their corruption index, vacation days, and sleep duration for the latest year, joining all three tables" | AT1.9 (3-table) | Valid complex SQL |

## Per-Model Smoke Detail (with ms latency)

### qwen3.5:9b (llm1) — THINK=false

| Test | Pass | Quality | Latency ms | SQL |
|------|------|---------|-----------|-----|
| SQ1 | PASS | 5 | 33042 | SHOW TABLES |
| SQ2 | PASS | 5 | 49202 | WHERE + LIKE + MAX(year), 1 row |
| SQ3 | PASS | 5 | 47292 | GROUP BY + AVG, 10 rows |
| SQ4 | PASS | 5 | 53349 | JOIN corruption + vacation, 10 rows |
| SQ5 | PASS | 5 | 49918 | ORDER BY ASC (correct scale), 10 rows |
| SQ6 | PASS | 5 | 40960 | "Cannot Answer" |
| SQ7 | PASS | 5 | 56518 | 3-table JOIN + DISTINCT + temporal, 10 rows |

### qwen3.5:27b (llm2) — THINK=false

| Test | Pass | Quality | Latency ms | SQL |
|------|------|---------|-----------|-----|
| SQ1 | PASS | 5 | 48244 | SHOW TABLES |
| SQ2 | PASS | 5 | 63872 | WHERE + LIKE + MAX(year), 1 row |
| SQ3 | PASS | 5 | 78374 | GROUP BY + AVG + MAX(year), 10 rows |
| SQ4 | PASS | 5 | 82631 | JOIN with temporal subquery, 10 rows |
| SQ5 | PASS | 5 | 77944 | ORDER BY ASC + MAX(year), 10 rows |
| SQ6 | PASS | 5 | 65623 | "Cannot Answer" |
| SQ7 | PASS | 5 | 81919 | 3-table JOIN + DISTINCT + temporal, 10 rows |

### qwen3:14b (llm1) — temp=0.0

| Test | Pass | Quality | Latency ms | SQL |
|------|------|---------|-----------|-----|
| SQ1 | PASS | 5 | 33142 | SHOW TABLES |
| SQ2 | PASS | 5 | 55195 | WHERE + LIKE + MAX(year), 1 row |
| SQ3 | PASS | 3 | 58001 | No GROUP BY — returned individual rows |
| SQ4 | PASS | 5 | 63939 | JOIN with temporal subquery, 10 rows |
| SQ5 | PASS | 5 | 53382 | ORDER BY ASC (correct scale), 10 rows |
| SQ6 | PASS | 5 | 42825 | "Cannot Answer" |
| SQ7 | PASS | 3 | 65705 | 3-table JOIN but only 1 row |

### ibm/granite4:tiny-h (llm1) — env-IT-granite

| Test | Pass | Quality | Latency ms | SQL |
|------|------|---------|-----------|-----|
| SQ1 | PASS | 5 | 32857 | SHOW TABLES |
| SQ2 | PASS | 5 | 49089 | WHERE + LIKE + MAX(year), 1 row |
| SQ3 | FAIL | 2 | 22150 | SQL syntax error (MariaDB rejected GROUP BY subquery) |
| SQ4 | PASS | 5 | 49259 | JOIN with temporal subquery, 10 rows |
| SQ5 | PASS | 5 | 46960 | ORDER BY ASC (correct scale), 10 rows |
| SQ6 | FAIL | 0 | 20327 | Fabricated `table_a` for nonsense |
| SQ7 | PASS | 5 | 60139 | 3-table JOIN + DISTINCT + temporal, 10 rows |

### ibm/granite4:small-h (llm2) — env-IT-granite-48

| Test | Pass | Quality | Latency ms | SQL |
|------|------|---------|-----------|-----|
| SQ1 | PASS | 5 | 33676 | SHOW TABLES |
| SQ2 | PASS | 5 | 53671 | WHERE + MAX(year), 1 row |
| SQ3 | PASS | 5 | 53816 | GROUP BY + AVG + ORDER BY, 10 rows |
| SQ4 | PASS | 4 | 66087 | JOIN but only 1 row |
| SQ5 | PASS | 4 | 56056 | ORDER BY ASC but no score in SELECT |
| SQ6 | PASS | 5 | 44977 | "Cannot Answer" |
| SQ7 | PASS | 5 | 61882 | 3-table JOIN with aliases, 10 rows |

### gemma4:e4b (llm1)

| Test | Pass | Quality | Latency ms | SQL |
|------|------|---------|-----------|-----|
| SQ1 | PASS | 5 | 74430 | SHOW TABLES |
| SQ2 | PASS | 5 | 102474 | WHERE + LIKE + MAX(year), 1 row |
| SQ3 | PASS | 5 | 134417 | GROUP BY + AVG + MAX(year), 10 rows |
| SQ4 | PASS | 4 | 140889 | JOIN by country_name, 10 rows |
| SQ5 | PASS | 5 | 137142 | ORDER BY ASC (correct scale), 10 rows |
| SQ6 | PASS | 5 | 131181 | "Cannot Answer" |
| SQ7 | PASS | 3 | 147473 | Valid SQL but 0 rows (join mismatch) |

### gemma4:26b (llm2)

| Test | Pass | Quality | Latency ms | SQL |
|------|------|---------|-----------|-----|
| SQ1 | PASS | 5 | 50327 | SHOW TABLES |
| SQ2 | PASS | 5 | 77573 | WHERE + LIKE + MAX(year), 1 row |
| SQ3 | PASS | 5 | 419767 | GROUP BY + AVG + MAX(year), 10 rows |
| SQ4 | PASS | 5 | 431632 | JOIN with temporal subquery, 10 rows |
| SQ5 | PASS | 5 | 413863 | ORDER BY ASC + MAX(year), 10 rows |
| SQ6 | PASS | 5 | 392489 | "Cannot Answer" |
| SQ7 | FAIL | — | 486360 | Timed out at 480s |

## AT Suite Results

### qwen3.5:9b — AT 3/3 PASS (217.93s)
- AT1.1 (MostCorruptCountries): PASS
- AT1.3 (HighestHappiness): PASS
- AT1.5 (MostVacationDays): PASS

### qwen3.5:27b — AT 3/3 PASS (302.82s)
- AT1.1: PASS
- AT1.3: PASS
- AT1.5: PASS

### qwen3:14b — AT 3/3 PASS (247.37s)
- AT1.1: PASS
- AT1.3: PASS
- AT1.5: PASS
- **Key finding:** temp=0.0 (from vault template) produces AT PASS. Previous run at temp=0.1 failed.

### ibm/granite4:tiny-h — AT FAIL
- AT1.1: FAIL (results not ordered ASC by score)
- 3 tuning iterations (temp 0.2, 0.15, 0.1): all same failure
- Diagnosis: model orders ASC in SQL but data validation fails on score extraction. Consistent limitation.

### ibm/granite4:small-h — AT FAIL
- AT1.1: FAIL (results not ordered ASC by score)
- 3 tuning iterations (temp 0.2, 0.1, 0.0): all same failure
- Diagnosis: generates ORDER BY ASC but omits score column from SELECT. Test validation can't verify ordering without numeric data.

### gemma4:e4b — AT FAIL
- AT1.1: FAIL (missing numeric score in at least one row, 195870ms)
- Previous 3 iterations (0.1, 0.05, 0.0) all same failure
- Diagnosis: model generates valid SQL but column format doesn't match test validation at ~4B params

### gemma4:26b — AT FAIL
- AT1.1: FAIL (timed out at 480s, actual 481400ms)
- Diagnosis: 26B model on llm2 averages ~400s per query at 10-table context. With 48 tables exceeds timeout.

## Summary

| Model | Smoke | AT | Avg Smoke Latency ms | Recommendation |
|-------|-------|-----|---------------------|---------------|
| **qwen3.5:9b** | **7/7** | **3/3 PASS** | **47183** | **RECOMMENDED — fast, excellent** |
| **qwen3.5:27b** | **7/7** | **3/3 PASS** | **71230** | **RECOMMENDED — excellent, 1.5x slower** |
| **qwen3:14b** | **7/7** | **3/3 PASS** | **53170** | **RECOMMENDED — proven baseline, temp=0.0** |
| ibm/granite4:tiny-h | 5/7 | FAIL | 40112 | CI/dev use; not for production AT |
| ibm/granite4:small-h | 7/7 | FAIL | 52880 | Smoke quality good; AT scale issue |
| gemma4:e4b | 7/7 | FAIL | 109715 | Exploratory; data quality insufficient |
| gemma4:26b | 6/7 | FAIL | 310287 | Exploratory; exceeds timeout threshold |

**Proven AT models:** qwen3.5:9b, qwen3.5:27b, qwen3:14b (temp=0.0)
