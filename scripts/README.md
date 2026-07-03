# Scripts Directory

**Purpose:** Maintenance, administration, and utility scripts for the SQL Agent MCP Server.

This directory contains standalone scripts for database maintenance, context rebuilding, testing, and system administration tasks.

---

## Available Scripts

### Context & Database Management

#### `rebuild_context.py`
**Purpose:** Rebuild database context without restarting the server  
**Usage:**
```bash
python3 scripts/rebuild_context.py
```
**Inputs:**
- Reads from `cache/context.json`
- Uses configuration from `env` file and `defaults.yaml`

**Outputs:**
- Updates `cache/context.json` with fresh context
- Updates `cache/system_context.md`
- Logs to stdout

**When to Use:**
- After database schema changes
- When tables appear stale or outdated
- To refresh LLM context without server restart

---

#### `force_table_rebuild.py`
**Purpose:** Force specific tables to be rebuilt by marking them as stale  
**Usage:**
```bash
# Dry run (show what would happen)
python3 scripts/force_table_rebuild.py table1 table2 table3

# Actually rebuild
python3 scripts/force_table_rebuild.py table1 table2 --execute
```
**Inputs:**
- `cache/context.json` (read/write)
- Table names as command-line arguments

**Outputs:**
- Modified `context.json` with old `analyzed_at` timestamps
- Detailed report of changes

**When to Use:**
- Specific tables have incorrect context
- Table descriptions need regeneration
- Testing context rebuilding for specific tables

---

#### `migrate_database.py`
**Purpose:** Migrate data between database systems (MySQL ↔ PostgreSQL ↔ SQLite)  
**Usage:**
```bash
python3 scripts/migrate_database.py \
  --source mysql://<user>:<redacted>@host/db \
  --target postgresql://<user>:<redacted>@host/db \
  --tables table1,table2
```
**Inputs:**
- Source database URI
- Target database URI
- Optional: specific table list

**Outputs:**
- Migrated data in target database
- Migration report (success/failures)
- Detailed logs

**When to Use:**
- Moving from one database system to another
- Creating test databases from production
- Backup/restore operations

---

### Schema Enhancement

#### `enhance_context_relationships.py`
**Purpose:** Enhance database context with foreign key relationships and indexes  
**Usage:**
```bash
python3 scripts/enhance_context_relationships.py
```
**Inputs:**
- Database connection from config
- Existing `cache/context.json`

**Outputs:**
- Enhanced context with relationship metadata
- Foreign key documentation
- Index information

**When to Use:**
- After adding new foreign keys
- To improve LLM's understanding of table relationships
- Initial context enrichment

---

#### `extract_indexes_fkeys.py`
**Purpose:** Extract and document all indexes and foreign keys from database  
**Usage:**
```bash
python3 scripts/extract_indexes_fkeys.py > indexes_report.txt
```
**Inputs:**
- Database connection from config

**Outputs:**
- Comprehensive index report
- Foreign key relationships
- Performance recommendations

**When to Use:**
- Database documentation
- Performance audits
- Before schema changes

---

#### `suggest_indexes_fkeys.py`
**Purpose:** Analyze queries and suggest missing indexes/foreign keys  
**Usage:**
```bash
python3 scripts/suggest_indexes_fkeys.py
```
**Inputs:**
- Database connection from config
- Query logs (if available)
- Existing schema

**Outputs:**
- Recommended indexes
- Missing foreign key suggestions
- SQL DDL statements to add them

**When to Use:**
- Performance optimization
- After analyzing slow queries
- Database schema improvements

---

### Testing & Validation

#### `run_comprehensive_tests.py`
**Purpose:** Run full test suite across all components  
**Usage:**
```bash
python3 scripts/run_comprehensive_tests.py [--verbose] [--fast]
```
**Inputs:**
- All test files in `tests/` directory
- Test configuration

**Outputs:**
- Test results summary
- Pass/fail status for each test
- Detailed error logs (if --verbose)

**When to Use:**
- Before deploying changes
- CI/CD pipeline integration
- Regression testing

---

#### `test_a2a.py`
**Purpose:** Test Agent-to-Agent (A2A) server functionality  
**Usage:**
```bash
python3 scripts/test_a2a.py
```
**Inputs:**
- A2A server endpoint (from config)
- Test queries

**Outputs:**
- Connection status
- Query execution results
- Performance metrics

**When to Use:**
- Validating A2A server deployment
- Testing WebSocket connectivity
- Integration testing

---

#### `test_mcp.py`
**Purpose:** Test Model Context Protocol (MCP) server functionality  
**Usage:**
```bash
python3 scripts/test_mcp.py
```
**Inputs:**
- MCP server endpoint (from config)
- Test prompts

**Outputs:**
- MCP protocol validation
- Tool calling verification
- Response accuracy

**When to Use:**
- Validating MCP server deployment
- Testing stdio/SSE transport
- Protocol compliance testing

---

#### `test_context_generation.py`
**Purpose:** Test database context generation process  
**Usage:**
```bash
python3 scripts/test_context_generation.py
```
**Inputs:**
- Database connection
- LLM endpoint

**Outputs:**
- Context generation success/failure
- Validation report
- Generated context preview

**When to Use:**
- Testing context builder changes
- Validating LLM connectivity
- Debugging context issues

---

### SSL/TLS Configuration

#### `start_ssl_test.sh`
**Purpose:** Start servers with SSL/TLS enabled for testing  
**Usage:**
```bash
bash scripts/start_ssl_test.sh
```
**Inputs:**
- SSL certificates in `certificates/` or `private/certificates/`
- `env` file with SSL configuration

**Outputs:**
- Servers running with TLS enabled
- SSL validation status

**When to Use:**
- Testing HTTPS configuration
- Certificate validation
- Secure deployment testing

---

#### `test_ssl_config.py`
**Purpose:** Validate SSL/TLS configuration and certificates  
**Usage:**
```bash
python3 scripts/test_ssl_config.py
```
**Inputs:**
- Certificate files
- Server configuration

**Outputs:**
- Certificate validity check
- Configuration validation
- Security recommendations

**When to Use:**
- Before deploying with SSL
- Certificate renewal verification
- Security audits

---

## Common Usage Patterns

### After Database Schema Changes
```bash
# 1. Rebuild specific tables
python3 scripts/force_table_rebuild.py new_table1 new_table2 --execute

# 2. Rebuild full context
python3 scripts/rebuild_context.py

# 3. Enhance with relationships
python3 scripts/enhance_context_relationships.py

# 4. Run tests to validate
python3 scripts/run_comprehensive_tests.py
```

### Before Deployment
```bash
# 1. Run all tests
python3 scripts/run_comprehensive_tests.py

# 2. Test all servers
python3 scripts/test_a2a.py
python3 scripts/test_mcp.py

# 3. Validate SSL (if using)
python3 scripts/test_ssl_config.py
```

### Performance Optimization
```bash
# 1. Analyze current schema
python3 scripts/extract_indexes_fkeys.py

# 2. Get recommendations
python3 scripts/suggest_indexes_fkeys.py

# 3. Implement suggestions (manual)

# 4. Test improvements
python3 scripts/run_comprehensive_tests.py
```

---

## Dependencies

All scripts require:
- Python 3.8+
- Project dependencies (`requirements.txt`)
- Properly configured `env` file
- Running database (for DB-related scripts)
- Running LLM server (for context-related scripts)

---

## Related Documentation

- [ARCHITECTURE.md](../docs/ARCHITECTURE.md) - System architecture
- [PARAMETERS.md](../docs/PARAMETERS.md) - Configuration options
- [API_SERVER.md](../docs/API_SERVER.md) - API server documentation
- [tests/README.md](../tests/README.md) - Test suite documentation

---

**Last Updated:** November 3, 2025  
**Maintainer:** Cloud-dog / Viewdeck Engineering Limited


