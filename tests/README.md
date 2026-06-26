# Tests Directory

**Purpose:** Automated test suite for validating SQL Agent MCP Server functionality, performance, and reliability using pytest.

This directory contains comprehensive tests organized by test type: unit, system, integration, and application tests.

---

## Test Organization

### Directory Structure

```
tests/
├── conftest.py              # Pytest configuration and fixtures
├── base_test_client.py      # Base class for sequential interface testing
├── unit/                    # Unit tests (UT)
│   ├── UT1.2_OllamaManager/
│   ├── UT1.3_OllamaInference/
│   ├── UT1.4_OllamaCheckModel/
│   ├── UT1.5_OllamaContextInference/
│   ├── UT1.6_LlamaIndexBasic/
│   └── UT1.7_AuthSuite/
├── system/                  # System tests (ST)
│   ├── ST2.2_ContextGeneration/
│   ├── ST2.3_ContextQuality/
│   ├── ST6.1_LLMCapabilities/
│   └── ST6.2_LLMCapabilitiesEnhanced/
├── integration/             # Integration tests (IT)
│   ├── IT2.2_A2AProtocol/
│   └── IT2.3_SQLGeneration/
├── application/             # Application/Business tests (AT)
│   ├── AT1.1_MostCorruptCountries/
│   ├── AT1.2_CompareCountries/
│   └── ... (18 application test folders)
├── setup/                   # Test setup utilities
│   ├── test_database.py
│   └── enhanced_test_database.py
├── fixtures/                # Test fixtures and data
├── schema/                  # Test database schemas
├── test_results/            # Test output, reports, logs
├── test_logs/               # Test execution logs
└── archive/                 # Archived/retired test files
```

---

## Test Categories

### 🔧 Unit Tests (`unit/`)

**Purpose:** Test individual components in isolation.

- **UT1.2** - Ollama Manager Tests
- **UT1.3** - Ollama Inference Tests
- **UT1.4** - Ollama Check Model Tests
- **UT1.5** - Ollama Context Inference Tests
- **UT1.6** - LlamaIndex Basic Tests (Optional)
- **UT1.7** - Auth Suite Tests

### 🖥️ System Tests (`system/`)

**Purpose:** Test system-level functionality, context generation, validation, and server boot processes.

- **ST2.2** - Context Generation Tests
- **ST2.3** - Context Quality Tests
- **ST6.1** - LLM Capabilities Tests
- **ST6.2** - Enhanced LLM Capabilities Tests

### 🔗 Integration Tests (`integration/`)

**Purpose:** Test cross-server, multi-model, and end-to-end workflows.

- **IT2.2** - A2A Protocol Tests
- **IT2.3** - SQL Generation Integration Tests

### 💼 Application Tests (`application/`)

**Purpose:** Test real-world business scenarios and use cases (A1-A18 from tasks.md).

- **AT1.1** - Most Corrupt Countries
- **AT1.2** - Compare Countries
- **AT1.3** - Highest Happiness
- **AT1.4a** - Top 5 Highest Obesity
- **AT1.4b** - Top 5 Lowest Obesity
- **AT1.5** - Most Vacation Days
- **AT1.6** - Least Environmentally Vulnerable
- **AT1.7** - Regional Averages PM2.5
- **AT1.8** - Top/Bottom N Democracy
- **AT1.9** - Correlation Happiness vs Corruption
- **AT1.10** - Highest Obesity Comparison
- **AT1.11** - Financial Inclusion
- **AT1.12** - Time Trend Freedom House
- **AT1.13** - Year Context Disambiguation
- **AT1.14** - Zero Value Handling
- **AT1.15** - Edge Case Political Index
- **AT1.17** - Nested Derived Tables
- **AT1.18** - Country Name Recognition

---

## Running Tests

### Quick Start

```bash
# Run all tests
pytest tests/

# Run specific category
pytest tests/unit/
pytest tests/system/
pytest tests/integration/
pytest tests/application/

# Run specific test file
pytest tests/application/AT1.1_MostCorruptCountries/test_queries.py

# Run with verbose output
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=src --cov-report=html
```

### CI/CD Pipeline

```bash
# 1. Model check
pytest tests/unit/UT1.4_OllamaCheckModel/ || exit 1

# 2. Unit tests
pytest tests/unit/ || exit 1

# 3. System tests
pytest tests/system/ || exit 1

# 4. Integration tests
pytest tests/integration/ || exit 1

# 5. Application tests (sequential, may take longer)
pytest tests/application/ || exit 1
```

---

## Test Numbering Convention

Tests are organized using the following numbering scheme:

- **UT** (Unit Tests): UT1.1, UT1.2, UT1.3...
- **ST** (System Tests): ST1.1, ST2.1, ST2.2...
- **IT** (Integration Tests): IT1.1, IT2.1, IT2.2...
- **AT** (Application Tests): AT1.1, AT1.2, AT1.3...

Each test has a numbered folder matching its test identifier in `docs/TESTS.md`.

---

## Sequential Testing Protocol

### Process

1. **API Test First**: Run test via REST API (`/query` or `/query_json_structured` endpoint)
2. **Validate Results**: Use LLM to validate results match expected outcome
3. **If 100% Correct**: Proceed to test same query sequentially across:
   - **MCP** (Model Context Protocol)
   - **A2A** (Agent-to-Agent WebSocket)
   - **WEB** (Web UI interface)
4. **Confirm Consistency**: All interfaces must return the same/correct result with the same tool sequence

### Test Execution Mode

- **JSON Approach** (default): Uses structured JSON query flow with discovery/tool phases
- **Default Approach**: Standard non-directed natural language query (optional flag)

---

## Test Results

Test results, logs, and database files are stored in:
- `test_results/` - Test output, reports, database files
- `test_logs/` - Test execution logs

---

## Documentation

For detailed test documentation, see:
- `docs/TESTS.md` - Complete test documentation with requirements mapping
- `docs/TASKS.md` - Task list with test references
- `docs/REQUIREMENTS.md` - Requirements with test mappings

---

*Last updated: 2 December 2025*

