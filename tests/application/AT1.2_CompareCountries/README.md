# AT1.2 - Compare Countries Test Suite

## Overview
Comprehensive application test for comparing country metrics (happiness, corruption, health). This test validates end-to-end SQL generation, execution, and result validation via the API server with multiple query patterns.

## Test Specification

**Test ID:** AT1.2  
**Test Type:** Application Test (AT)  
**Status:** ✅ PASSED (100% - 7/7 tests)  
**Last Run:** 25 December 2025  

## Related Documentation

- **Requirements:** UC1.2 (Compare country metrics), FR1.34 (SQL generation from natural language)
- **Tasks:** T1.0 (System prompt refactoring)
- **Architecture:** CC2.1 (SQL Agent), CC4.1 (API Server)
- **Tests:** AT1.2 (this test)

## Test Files

### PRIMARY: test_simple.py (RECOMMENDED)
**Purpose:** Streamlined test with individual country metric queries  
**Size:** 17KB  
**Test Cases:** 7 (5 positive, 2 negative)

**Features:**
- Simple, focused queries (single country, single metric)
- Faster execution (shorter timeouts acceptable)
- 100% API-only access
- Zero hardcoded values
- Forensic validation
- Easy to understand and maintain

**Test Cases:**
1. Germany happiness score
2. France happiness score
3. Germany corruption perception index
4. France corruption perception index
5. Germany healthy life expectancy
6. Non-existent country (negative)
7. Empty query (negative)

**Usage:**
```bash
python3 tests/application/AT1.2_CompareCountries/test_simple.py --env <env-file>
```

### ALTERNATIVE: test_comprehensive.py
**Purpose:** Full-featured test with complex comparison queries  
**Size:** 25KB  
**Test Cases:** 12 (9 positive, 3 negative)

**Features:**
- Complex multi-country comparison queries
- More comprehensive validation
- Report generation with JSON output
- Includes edge cases and error scenarios

**Additional Test Cases:**
- Direct country comparisons
- Multi-metric queries
- Invalid country handling
- Edge case queries

**Usage:**
```bash
python3 tests/application/AT1.2_CompareCountries/test_comprehensive.py --env <env-file>
```

### SUPPLEMENTARY: test_simplified.py
**Purpose:** Intermediate complexity test suite  
**Size:** 24KB  
**Test Cases:** 12 tests

**Usage:**
```bash
python3 tests/application/AT1.2_CompareCountries/test_simplified.py --env <env-file>
```

### SUPPLEMENTARY: test_working.py
**Purpose:** Working reference implementation  
**Size:** 17KB  
**Test Cases:** 8 tests

**Usage:**
```bash
python3 tests/application/AT1.2_CompareCountries/test_working.py --env <env-file>
```

### PYTEST: test_queries.py
**Purpose:** Pytest-compatible test using shared async helpers  
**Usage:**
```bash
python3 -m pytest --env <env-file> tests/application/AT1.2_CompareCountries/test_queries.py -v -s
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
- `CLOUD_DOG__TEST__LOG_LINES` - Log lines to retrieve (default: 100)

## Validation Criteria

### Critical Validations (Must Pass)
1. **Job Submission** - Query accepted by API server
2. **Job Status** - Job completes successfully (status=completed)
3. **SQL Query** - Valid SQL generated with appropriate JOINs
4. **Answer** - Natural language answer provided (>50 characters)
5. **Data Results** - Correct number of rows and columns returned

### Optional Validations (Should Pass)
6. **Thinking Process** - LLM reasoning documented
7. **Log Files** - Job recorded in server logs
8. **Query Responses** - Response saved to query_responses folder

## Expected Results

### Example: "What is Germany's happiness score?"

**Expected SQL Pattern (schema-agnostic):**
- Produces a valid `SELECT` statement
- Filters to the requested country (using canonical country names)
- Uses the latest available reporting period
- Returns at least one numeric metric value

**Expected Output:**
- 1-10 rows (may include multiple years or rankings)
- 1-5 columns (country, score, year, rank, etc.)
- Germany’s happiness score value

### Example: "What is France's corruption perception index?"

**Expected SQL Pattern (schema-agnostic):**
- Produces a valid `SELECT` statement
- Filters to the requested country (using canonical country names)
- Uses the latest available reporting period
- Returns at least one numeric corruption/cleanliness score/index

**Expected Output:**
- 1-10 rows
- 1-5 columns
- France’s corruption score/index value

## Test Strategy

### Why Multiple Test Files?

The AT1.2 test suite evolved with different approaches:

1. **test_simple.py** - Focus on individual metrics (RECOMMENDED for most use cases)
2. **test_comprehensive.py** - Full comparison scenarios (for thorough validation)
3. **test_simplified.py** - Intermediate complexity (balanced approach)
4. **test_working.py** - Reference implementation (proven patterns)

**All files in this folder are intended to be compliant** with `RULES.md` and must remain configuration-driven and schema-agnostic.

### Recommendation

- **Daily Testing:** Use `test_simple.py` (fastest, focused)
- **Release Validation:** Use `test_comprehensive.py` (thorough)
- **Development:** Use any file based on what you're testing

## Compliance Checklist

- [x] **100% API Usage** - No direct database access, no class instantiation
- [x] **Zero Hardcoded Values** - All values from configuration hierarchy
- [x] **--env Flag Required** - Hard fails without environment file
- [x] **No Mocking/Stubbing** - Tests real API server and LLM
- [x] **Forensic Validation** - Structure, format, content, quality checks
- [x] **CRUD Operations** - Query submission (CREATE), status check (READ)
- [x] **Error Handling** - Negative tests for invalid inputs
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
- Database accessible via configured URI (transparentborders3)
- LLM service accessible via configured base URL

## Troubleshooting

### Test Fails with "env_file parameter is required"
**Solution:** Always provide `--env <env-file>`

### Test Fails with "API server not responding"
**Solution:** 
1. Check API server is running: `./server_control.sh --env <env-file> status`
2. Verify URL in env file matches running server
3. Check API key matches server configuration

### Test Timeout
**Solution:**
1. Increase timeout in env file: `CLOUD_DOG__TEST__TIMEOUT=600`
2. Check LLM service is responding
3. Verify database connection
4. Consider using test_simple.py for faster queries

### SQL Validation Fails
**Solution:**
1. Check context.json contains happiness, corruption, and health tables
2. Verify context includes required fields
3. Ensure latest context build completed successfully

## Performance Notes

- **test_simple.py**: ~30-60 seconds (individual queries)
- **test_comprehensive.py**: ~2-5 minutes (complex comparisons)
- **test_simplified.py**: ~1-3 minutes (intermediate)
- **test_working.py**: ~1-2 minutes (working reference)

Times vary based on LLM response time and database performance.

## Maintenance

**Update Frequency:** After any changes to:
- API endpoints or response format
- SQL generation prompts
- Context structure
- Database schema

**Version History:**
- 2025-12-25: Initial implementation with multiple test files
- 2026-01-02: Added env-at1.2, removed hardcoded fallbacks, audit passed 11/11

## Success Criteria

Test suite passes when:
1. All test cases complete successfully
2. Zero errors reported across all tests
3. Zero warnings reported across all tests
4. All critical validations pass for positive tests
5. Negative tests correctly reject invalid inputs
6. Reports generated (where applicable) with 100% success rate

---

**Quality Score:** 11/11 (All 4 test files)  
**Status:** ✅ PRODUCTION READY  
**Last Updated:** 2 January 2026
