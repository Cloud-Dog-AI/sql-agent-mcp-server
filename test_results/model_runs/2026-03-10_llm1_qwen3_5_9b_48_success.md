# Model Run Record - 2026-03-10

## Profile

- Endpoint: `https://llm1.cloud-dog.net`
- Model: `qwen3.5:9b`
- Env profile: `private/env-test-it216-qwen3_5-9b-48`
- Container: `sql-agent-cleanup-test-48`

## Setup Conditions Required

- Dedicated cache paths:
  - `CLOUD_DOG__APP__CACHEFOLDER=working/cache_it216_qwen35_local_48`
  - `CLOUD_DOG__CONTEXT__CACHE_DIR=working/cache_it216_qwen35_local_48`
- JSON response channel stability:
  - `CLOUD_DOG__CONTEXT__ENHANCEMENT__FORCE_THINK_FALSE=true`
- Startup timeout for remote LLM:
  - `CLOUD_DOG__LLM__STARTUP_TIMEOUT=300`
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
  "message": null,
  "server_busy": false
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

3. Log cleanliness check:
- `logs/api_server.log`, `logs/mcp_server.log`, `logs/web_server.log`, `logs/a2a_server.log`
- Warning/error grep count: `0`

## Operational Notes

- Database metadata stage completed with strict JSON call and quality checks.
- 48-table enrichment completed and server transitioned to ready state.
- This run is the baseline to mirror when swapping to `llm2.cloud-dog.net` + `qwen3:14b`.
