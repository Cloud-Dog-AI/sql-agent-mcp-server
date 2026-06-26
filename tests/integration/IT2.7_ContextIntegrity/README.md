# IT2.7 Context Integrity Integration Tests

## Overview

This test suite validates critical architectural requirements for context management:

1. **In-Memory Context Usage** (IT2.7.1) - Application MUST use in-memory context, NEVER read from file after startup
2. **Incremental Saves** (IT2.7.2) - Context MUST be saved at every checkpoint during build
3. **Resume from Checkpoint** (IT2.7.3) - System MUST resume from last checkpoint after interruption
4. **File/Memory Consistency** (IT2.7.4) - In-memory and file contexts MUST remain synchronized

## Environment

- **Config File:** `private/env-test-it27`
- **Cache Directory:** `test_cache_it27`
- **Tables:** 10 (subset for fast testing)
- **Duration:** ~10-15 minutes per test

## Prerequisites

1. API server NOT running (tests will start/stop as needed)
2. Environment file exists: `private/env-test-it27`
3. Database accessible
4. LLM service accessible

## Running Tests

### Run All Tests
```bash
cd <repo-root>
pytest tests/integration/IT2.7_ContextIntegrity/ -v -s
```

### Run Individual Tests
```bash
# Test 1: In-Memory Context Usage
pytest tests/integration/IT2.7_ContextIntegrity/test_it2_7_1_inmemory_context_usage.py -v -s

# Test 2: Incremental Saves
pytest tests/integration/IT2.7_ContextIntegrity/test_it2_7_2_incremental_saves.py -v -s

# Test 3: Resume from Checkpoint
pytest tests/integration/IT2.7_ContextIntegrity/test_it2_7_3_resume_checkpoint.py -v -s

# Test 4: File/Memory Consistency
pytest tests/integration/IT2.7_ContextIntegrity/test_it2_7_4_file_memory_consistency.py -v -s
```

## Test Details

### IT2.7.1 - In-Memory Context Usage

**Objective:** Prove that application uses in-memory context, not file

**Method:**
1. Build context
2. Corrupt context.json file
3. Query API multiple times
4. Verify API returns valid data (proves using memory)
5. Verify file corruption persists (proves file not read)

**Success Criteria:**
- API returns valid context after file corruption
- Tools work with corrupted file
- File corruption marker never removed

### IT2.7.2 - Incremental Saves at Checkpoints

**Objective:** Verify context saved at all required checkpoints

**Method:**
1. Delete cache
2. Trigger fresh build
3. Monitor health endpoint
4. Check file exists after each checkpoint
5. Verify checkpoint markers present

**Success Criteria:**
- File exists after relationship_analysis stage
- File updated every 5 tables
- build_in_progress flag tracked correctly
- Final save has build_in_progress=false

### IT2.7.3 - Resume from Checkpoint

**Objective:** Verify system resumes after interruption

**Method:**
1. Start build
2. Wait until mid-way
3. Kill server process
4. Verify incomplete state saved
5. Restart server
6. Verify resume from checkpoint (not restart)

**Success Criteria:**
- Incomplete context has build_in_progress=true
- Server logs show "Resuming"
- Build continues from checkpoint, not from 0
- Final build completes successfully

### IT2.7.4 - File/Memory Consistency

**Objective:** Verify file and memory stay synchronized

**Method:**
1. Complete build
2. Compare memory vs file (should match)
3. Update single table
4. Verify both file and memory updated
5. Verify timestamps match

**Success Criteria:**
- Initial state: memory == file
- After update: both updated
- Timestamps synchronized
- Validation uses memory

## Expected Results

All tests should PASS with:
- 0 errors
- 0 warnings
- Clear console output showing each test step
- Detailed logging for debugging

## Troubleshooting

### Test 1 Fails (In-Memory Usage)
- Check if tools are reading from file instead of `start_api_server.context`
- Audit StructuredContextTool, ContextQueryTool for file reads

### Test 2 Fails (Incremental Saves)
- Check `_save_to_cache()` calls in context_builder.py
- Verify checkpoint markers being written
- Check file permissions on cache directory

### Test 3 Fails (Resume)
- Check if build_in_progress flag is set
- Verify stages_completed array is tracked
- Check startup logic for resume detection

### Test 4 Fails (Consistency)
- Check if context updates propagate to global variable
- Verify reload_context() called after updates
- Check file write operations

## Compliance

Tests follow TEST-SCRIPT.md requirements:
- ✅ Use API server (no stubbing)
- ✅ No hard-coded values
- ✅ Config from env files
- ✅ Full CRUD operations where applicable
- ✅ Comprehensive positive/negative cases
- ✅ Detailed console output
- ✅ Test logs saved
- ✅ One test at a time execution

## Documentation

- Test results: `test_results/IT2.7_SUMMARY_TABLE.md`
- Test logs: `test_results/IT2.7_<test_name>.log`
- Environment: `private/env-test-it27`
