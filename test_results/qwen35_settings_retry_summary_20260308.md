# qwen3.5:9b Settings Retry Summary (2026-03-08)

## Goal
Retry with multiple settings on a simple/fail-fast profile and validate whether empty-response failures can be overcome.

## Matrix against failing database-metadata prompt
Source prompt: `query_responses/LLM-20260308_132728_959392_ollama_qwen3.5_9b.json`

Primary run (`test_results/qwen35_option_matrix_metadata_prompt.json`):
- `baseline_current` -> HTTP 200, len=2700, 112.66s
- `no_stop` -> HTTP 200, len=2700, 85.54s
- `no_stop_think_false` -> HTTP 200, len=2290, 28.76s
- `no_stop_think_false_det` -> HTTP 200, len=2140, 61.53s

Repeat stability run (`test_results/qwen35_option_matrix_metadata_prompt_repeats.json`):
- `no_stop`: 3/3 non-empty, avg 82.07s
- `no_stop_think_false`: 3/3 non-empty, avg 15.10s

## Runtime settings selected
For validation runs:
- `CLOUD_DOG__LLM__THINK=false`
- `CLOUD_DOG__LLM__STOP=[]`

For fail-fast 10-table container validation:
- `CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED=false`
- `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__ENABLED=false`
- `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_MIN_DESCRIPTION_CHARS=0`
- `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_MIN_KEYWORDS_COUNT=0`
- `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_UPGRADE_TABLE_REGEX=^$`

## Container used
- Name: `sql-agent-cleanup-test-10`
- Mode: docker, `--network host`
- Env base: `private/env-test-it216-qwen3_5-9b-10`
- Status reached: `/health` ready=true

## Test outcomes
- AT5 smoke (simple 10-table-compatible metric): PASS
  - Command used `tests/application/AT5.1_LLMCapabilities/test_llm_smoke_generic.py`
  - Result: `1 passed in 30.65s`
- MCP modes compliance: PASS
  - `tests/integration/IT2.21_MCPModesCompliance/test_mcp_modes_compliance.py`
  - Result: `4 passed in 0.86s`
- MCP application scenarios: PASS
  - `tests/application/AT3.1_MCPApplication/test_mcp_application_scenarios.py`
  - Result: `5 passed in 13.06s`

## Notes
- AT5 initially failed when using a metric not present in the 10-table subset (`happiness score`); rerun with subset-available metric (`corruption perception index`) passed.
- The selected settings remove the observed empty-response failure mode in the tested prompt and improve latency materially.

## Direct API smoke (non-pytest)
- Submitted question via `/query` (job `JOB-003114`)
- Final status: `completed`
- Returned rows: `2`
- Confirms end-to-end API query path is functional on the tuned 10-table run.
