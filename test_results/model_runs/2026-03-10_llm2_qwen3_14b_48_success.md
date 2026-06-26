# Model Run Record - 2026-03-10

## Profile

- Endpoint: `https://llm2.cloud-dog.net`
- Model: `qwen3:14b`
- Env profile: `private/env-test-it216-qwen3-14b-48`
- Container: `sql-agent-cleanup-test-48`

## Setup Conditions Required

- Dedicated cache paths:
  - `CLOUD_DOG__APP__CACHEFOLDER=working/cache_it216_qwen314b_llm2_local_48`
  - `CLOUD_DOG__CONTEXT__CACHE_DIR=working/cache_it216_qwen314b_llm2_local_48`
- Query-flow durability switches (generic, model-scoped):
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_RESPONSE_FORMAT=false`
  - `CLOUD_DOG__LLM__THINK=false`
- qwen3:14b model-scoped JSON flow tuning:
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_DISCOVERY_PROMPT_FILENAME=prompts/model_overrides/qwen3_14b/json_discovery_prompt.txt`
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_SQL_GENERATION_PROMPT_FILENAME=prompts/model_overrides/qwen3_5_9b/json_sql_generation_prompt.txt`
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_DISCOVERY_TIMEOUT=480`
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_SQL_GENERATION_TIMEOUT=480`
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_DISCOVERY_NUM_PREDICT=1024`
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_SQL_GENERATION_NUM_PREDICT=3072`
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_STRUCTURED_TOP_K_TABLES=4`
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_STRUCTURED_FIELD_LIMIT=16`
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_AUTO_FIELD_DETAILS_LIMIT=4`
  - `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_SQL_GENERATION_MAX_TOOL_RESULTS_CHARS=18000`
- Full profile completion controls used:
  - `CLOUD_DOG__SKIP_FIELD_ANALYSIS=true`
  - `CLOUD_DOG__LANGUAGES__PREBUILD=`
  - `CLOUD_DOG__LANGUAGES__ENFORCE_BUILT=false`
  - `CLOUD_DOG__LANGUAGES__SUPPORTED=en`

## Success Criteria and Results

1. Health endpoint:
```json
{
  "status": "healthy",
  "ready": true,
  "tables": 48,
  "llm": "connected",
  "database": "connected",
  "server_busy": false,
  "context_updating": false
}
```

2. Validation endpoint:
```json
{
  "status": "PASSED",
  "counts": {
    "errors": 0,
    "warnings": 0,
    "info": 10,
    "debug": 3,
    "tests_run": 1505,
    "tests_passed": 1505,
    "tests_failed": 0
  }
}
```

3. AT5.1 post-fix verification:
- Command:
  - `python3 -m pytest --env private/env-test-it216-qwen3-14b-48 -v -s tests/application/AT5.1_LLMCapabilities/test_llm_smoke_generic.py tests/application/AT5.1_CrossInterfaceReadEquivalence/test_cross_interface_read_equivalence.py`
- Result:
  - `2 passed in 42.17s`

## Code-Level Durability Changes

- `src/agent/sql_agent.py`
  - Added model-scoped `json_response_format` resolution for JSON query flow (`json`/`false` configurable by env/config).
  - Added discovery payload validation to reject template/placeholder payloads before tool execution.
  - Strengthened strict retry instruction for discovery JSON.
- `src/llm/llm_service.py`
  - Added generic empty-response recovery by extracting JSON from Ollama `thinking` field even when top-level `format` is not set.

## Operational Notes

- Full 48-table enrichment completed and service reached ready/healthy state.
- Context file includes 48 tables and expected table set entries.
- This run confirms the model-swap success contract plus AT5.1 pass on `llm2` + `qwen3:14b`.
