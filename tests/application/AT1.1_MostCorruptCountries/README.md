# AT1.1 - Most Corrupt Countries Test Suite

## Overview
Comprehensive application test for "Identify the most corrupt countries" query. This test validates end-to-end SQL generation, execution, and result validation via the API server.

## Test Specification

**Test ID:** AT1.1  
**Test Type:** Application Test (AT)  
**Status:** ✅ Maintained (configuration-driven, schema-agnostic prompts)  

## Related Documentation

- **Requirements:** UC1.1 (User queries database in natural language), FR1.34 (SQL generation from natural language)
- **Tasks:** T1.0 (System prompt refactoring)
- **Architecture:** CC2.1 (SQL Agent), CC4.1 (API Server)
- **Tests:** AT1.1 (this test)

## Test Files

### test_comprehensive.py
**Purpose:** Standalone comprehensive test runner with 5 test cases (3 positive, 2 negative)

**Features:**
- Forensic-level validation (structure, format, content, quality)
- Zero errors and warnings checks
- JSON report generation with timestamped filenames
- Full monitoring and logging
- API-only access (no direct database or class instantiation)
- 100% configuration-driven (no hardcoded values)

**Test Cases:**
1. **Basic Query** - "Identify the most corrupt countries" → expects 10 rows, 2 columns
2. **With Limit** - "Show me the top 5 most corrupt countries" → expects 5 rows, 2 columns
3. **Empty Query** (Negative) - Empty string → should fail or reject
4. **Invalid Syntax** (Negative) - Gibberish query → should fail or reject
5. **Least Corrupt** (Reverse) - "Identify the least corrupt countries" → expects 10 rows, DESC order

**Usage:**
```bash
python3 tests/application/AT1.1_MostCorruptCountries/test_comprehensive.py --env <env-file>
```

### test_queries.py
**Purpose:** Pytest-compatible test using shared async helpers

**Features:**
- Uses pytest fixtures from conftest.py
- Shared async helpers from AT1_SHARED_ASYNC_HELPER.py
- Configuration from --env parameter via pytest
- Forensic validation of all output fields
- Log file and query response validation

**Usage:**
```bash
python3 -m pytest --env <env-file> tests/application/AT1.1_MostCorruptCountries/test_queries.py -v -s
```

## Environment Configuration

**Required Env File:** `<env-file>`

**Configuration Hierarchy:**
1. OS environment variables (highest priority)
2. Env file (`--env <env-file>`)
3. config.yaml
4. defaults.yaml (lowest priority)

**Critical Settings:**
- `CLOUD_DOG__API_SERVER__URL` - API server base URL (no default)
- `CLOUD_DOG__API_SERVER__API_KEY` - API authentication key (no default)
- `CLOUD_DOG__DB__URI` - Database connection string
- `CLOUD_DOG__LLM__BASE_URL` - LLM service URL
- `CLOUD_DOG__LLM__MODEL` - LLM model name
- `CLOUD_DOG__TEST__TIMEOUT` - Test timeout in seconds (default: 360)
- `CLOUD_DOG__TEST__LOG_LINES` - Log lines to retrieve for validation (default: 100)

## Validation Criteria

### Critical Validations (Must Pass)
1. **Job Submission** - Query accepted by API server
2. **Job Status** - Job completes successfully (status=completed)
3. **SQL Query** - Valid SQL generated with correct ORDER BY direction
4. **Answer** - Natural language answer provided (>50 characters)
5. **Data Results** - Correct number of rows and columns returned

### Optional Validations (Should Pass)
6. **Thinking Process** - LLM reasoning documented with discovery/tool/SQL phases
7. **Log Files** - Job recorded in server logs without errors
8. **Query Responses** - Response saved to query_responses folder

## Expected Results

### Query: "Identify the most corrupt countries"

**Expected SQL Pattern (schema-agnostic):**
- Produces a valid `SELECT` statement
- Filters to the most recent reporting period (latest available)
- Orders results so the **most corrupt** appear first (lowest score/index first)
- Returns a fixed-size top-N list (defaults to 10, or respects the requested N)

**Expected Output:**
- 10 rows
- 2 fields (country + corruption score/index)
- Ordered ASC (lowest score/index = most corrupt)
- Latest reporting period only

## Test Reports

Reports are saved to: `test_results/AT1.1_comprehensive_report_YYYYMMDD_HHMMSS.json`

**Report Structure:**
```json
{
  "test_suite": "AT1.1_MostCorruptCountries",
  "timestamp": "ISO-8601 timestamp",
  "environment": "env file path",
  "summary": {
    "total": 5,
    "passed": 5,
    "failed": 0,
    "success_rate": 100.0,
    "total_errors": 0,
    "total_warnings": 0
  },
  "results": [
    {
      "test": "positive_basic",
      "query": "Identify the most corrupt countries",
      "job_id": "JOB-xxxxx",
      "validation": { ... },
      "pass": true
    },
    ...
  ]
}
```

## Compliance Checklist

- [x] **100% API Usage** - No direct database access, no class instantiation
- [x] **Zero Hardcoded Values** - All values from configuration hierarchy
- [x] **--env Flag Required** - Hard fails without environment file
- [x] **No Mocking/Stubbing** - Tests real API server and LLM
- [x] **Forensic Validation** - Structure, format, content, quality checks
- [x] **CRUD Operations** - Query submission (CREATE), status check (READ)
- [x] **Error Handling** - Negative tests for empty and invalid queries
- [x] **Logging & Monitoring** - Full visibility of test execution
- [x] **Configuration-Driven** - Uses get_config() for ALL values
- [x] **Async Patterns** - Uses httpx.AsyncClient from src/ codebase

## Dependencies

**Python Packages:**
- `pytest` - Test framework
- `httpx` - Async HTTP client (used by src/)
- `requests` - Sync HTTP client (for validation only)
- Project's `src/config/config_manager.py` - Configuration management
- Shared helpers from `tests/application/AT1_SHARED_ASYNC_HELPER.py`

**External Services:**
- API Server running on configured URL (from env file)
- Database accessible via configured URI
- LLM service accessible via configured base URL

## Troubleshooting

### Test Fails with "env_file parameter is required"
**Solution:** Always provide `--env <env-file>`

### Test Fails with "API server not responding"
**Solution:** 
1. Check API server is running: `./server_control.sh --env <env-file> status`
2. Verify URL in env file matches the running server
3. Check API key matches server configuration

### Test Timeout
**Solution:**
1. Increase timeout in env file: `CLOUD_DOG__TEST__TIMEOUT=600`
2. Check LLM service is responding
3. Verify database connection

### SQL Validation Fails
**Solution:**
1. Check context is built and validated: `GET /context/validate`
2. Ensure latest context build completed successfully

## Maintenance

**Update Frequency:** After any changes to:
- API endpoints or response format
- SQL generation prompts
- Context structure
- Database schema

**Version History:**
- 2025-12-25: Initial comprehensive test implementation (5 test cases)
- 2026-01-02: Removed hardcoded fallbacks (env-driven configuration)

## Success Criteria

Test suite passes when:
1. All 5 test cases complete successfully
2. Zero errors reported across all tests
3. Zero warnings reported across all tests
4. All critical validations pass for positive tests
5. Negative tests correctly reject invalid inputs
6. Report generated with 100% success rate
