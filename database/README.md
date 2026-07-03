# Database Directory

**Purpose:** Database-related storage, scripts, and persistent data for the SQL Agent MCP Server.

This directory contains the server's job database, database migration scripts, and SQL utilities for managing database schema and data.

---

## Contents

### 📊 `server.db`
**SQLite Job Database**

Persistent storage for job history, query responses, and server state.

**Schema:**
- `query_responses` table - All job records and results
  - `job_id` - Unique job identifier
  - `question` - Original natural language query
  - `sql_query` - Generated SQL
  - `result` - Query execution results
  - `answer` - LLM-generated answer
  - `thinking` - LLM's reasoning process
  - `status` - Job status (PENDING, PROCESSING, COMPLETED, FAILED)
  - `system_prompt` - System prompt used
  - `system_context` - System context used
  - `combined_prompt` - Full combined prompt
  - `request_source` - Origin (webui, mcp, a2a, api_direct)
  - `request_ip` - Client IP address
  - `request_auth_type` - Authentication method
  - `request_auth_identity` - User identity
  - `created_at`, `updated_at` - Timestamps

**Size:** Grows with usage (typical: 10-100 MB)

**Backup:** Recommended daily backups

**Location:** 
- Development: `./database/server.db`
- Docker: `/app/database/server.db` (mounted volume)

---

### 📁 `scripts/` Subdirectory
**Database Management Scripts**

Specialized scripts for database administration and maintenance.

---

#### `migrate_metadata_table.py`
**Purpose:** Migrate legacy metadata table format to current schema

**Usage:**
```bash
python3 database/scripts/migrate_metadata_table.py
```

**What It Does:**
- Updates metadata table schema
- Migrates old column formats
- Preserves existing data
- Validates migration success

**When to Use:**
- Upgrading from older versions
- After metadata schema changes
- Database structure updates

---

#### `mysql_to_sqlite.py`
**Purpose:** Export MySQL database to SQLite format

**Usage:**
```bash
python3 database/scripts/mysql_to_sqlite.py \
  --source mysql://<user>:<redacted>@host/db \
  --target sqlite3:///path/to/output.db
```

**Features:**
- Schema conversion
- Data migration
- Index preservation
- Progress reporting

**When to Use:**
- Creating test databases
- Local development setup
- Backup to SQLite format

---

#### `mysql_to_postgres.py`
**Purpose:** Migrate MySQL database to PostgreSQL

**Usage:**
```bash
python3 database/scripts/mysql_to_postgres.py \
  --source mysql://<user>:<redacted>@host/db \
  --target postgresql://<user>:<redacted>@host/db
```

**Features:**
- Type conversion (MySQL → PostgreSQL)
- Foreign key migration
- Sequence setup
- Data validation

**When to Use:**
- Platform migration
- PostgreSQL deployment
- Cross-platform testing

---

#### `grant_postgres_permissions.py`
**Purpose:** Set up PostgreSQL user permissions correctly

**Usage:**
```bash
python3 database/scripts/grant_postgres_permissions.py \
  --database dbname \
  --user username
```

**Grants:**
- CONNECT privilege
- SELECT, INSERT, UPDATE, DELETE on tables
- USAGE on sequences
- CREATE on schema (if needed)

**When to Use:**
- Initial PostgreSQL setup
- User permission issues
- After database restore

---

#### `export_mysql_to_sqlite.sh`
**Purpose:** Bash script for MySQL to SQLite export

**Usage:**
```bash
bash database/scripts/export_mysql_to_sqlite.sh \
  host user password database output.db
```

**Features:**
- Shell-based automation
- Parallel table export
- Progress indicators
- Error handling

**When to Use:**
- CI/CD pipelines
- Automated backups
- Batch migrations

---

#### `enhance_sqlite_indexes.sh`
**Purpose:** Add performance indexes to SQLite databases

**Usage:**
```bash
bash database/scripts/enhance_sqlite_indexes.sh database.db
```

**Creates Indexes:**
- Primary keys
- Foreign key columns
- Commonly queried fields
- Composite indexes for joins

**When to Use:**
- After SQLite migration
- Performance optimization
- Before running tests on SQLite

---

## Database Configurations

### Supported Databases

| Database | URI Format | Notes |
|----------|-----------|-------|
| **MySQL** | `mysql://<user>:<redacted>@host:3306/db` | Primary production database |
| **PostgreSQL** | `postgresql://<user>:<redacted>@host:5432/db` | Full support, production-ready |
| **SQLite** | `sqlite3:///path/to/db.db` | Development, testing, job storage |

### Environment Variables

```bash
# Primary database (data source)
CLOUD_DOG__DB__URI=mysql://<user>:<redacted>@host:3306/database

# Optional: Separate metadata table
CLOUD_DOG__DB__METADATA_TABLE=mysql://<user>:<redacted>@host:3306/database.metadata

# Server job database (defaults to SQLite)
CLOUD_DOG__DB__SERVER_DB_URI=sqlite3:///app/database/server.db
```

---

## Job Database Management

### Viewing Job History

```bash
# Using SQLite CLI
sqlite3 database/server.db "SELECT job_id, question, status, created_at FROM query_responses ORDER BY created_at DESC LIMIT 10;"

# Using Python
python3 << 'EOF'
import sqlite3
conn = sqlite3.connect('database/server.db')
cursor = conn.execute("SELECT job_id, status, question FROM query_responses ORDER BY created_at DESC LIMIT 5")
for row in cursor:
    print(f"{row[0]}: {row[1]} - {row[2]}")
conn.close()
EOF
```

### Cleaning Old Jobs

```bash
# Delete jobs older than 30 days
sqlite3 database/server.db "DELETE FROM query_responses WHERE created_at < datetime('now', '-30 days');"

# Vacuum to reclaim space
sqlite3 database/server.db "VACUUM;"
```

### Backup Job Database

```bash
# Simple backup
cp database/server.db database/server.db.backup-$(date +%Y%m%d)

# Compressed backup
sqlite3 database/server.db ".backup database/server.db.backup"
gzip database/server.db.backup
```

---

## Database Maintenance

### Regular Tasks

**Daily:**
- Monitor `server.db` size
- Check for failed jobs
- Review error patterns

**Weekly:**
- Backup `server.db`
- Clean old job records (>30 days)
- Run VACUUM if many deletes

**Monthly:**
- Review database performance
- Check index usage
- Update statistics

### Health Checks

```bash
# Check server.db integrity
sqlite3 database/server.db "PRAGMA integrity_check;"

# Check size
du -h database/server.db

# Count records
sqlite3 database/server.db "SELECT COUNT(*) FROM query_responses;"

# Failed jobs count
sqlite3 database/server.db "SELECT COUNT(*) FROM query_responses WHERE status='FAILED';"
```

---

## Troubleshooting

### Database Locked Error

**Issue:** `database is locked`

**Cause:** Multiple processes accessing SQLite simultaneously

**Solution:**
```bash
# Check for locks
fuser database/server.db

# Stop servers
./server_control.sh stop all

# Remove lock files
rm -f database/server.db-shm database/server.db-wal

# Restart
./server_control.sh start all
```

---

### Database Corruption

**Issue:** `database disk image is malformed`

**Solution:**
```bash
# Try to recover
sqlite3 database/server.db ".recover" | sqlite3 database/server_recovered.db

# If successful, replace
mv database/server.db database/server.db.corrupted
mv database/server_recovered.db database/server.db

# If failed, restore from backup
cp database/server.db.backup-YYYYMMDD database/server.db
```

---

### Migration Failures

**Issue:** Migration script fails partway through

**Solution:**
1. Don't panic - source database is unchanged
2. Check error messages
3. Verify target database connectivity
4. Check disk space
5. Try with smaller table subset
6. Contact support if persistent

---

## Related Documentation

- [../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) - Database integration architecture
- [../docs/PARAMETERS.md](../docs/PARAMETERS.md) - Database configuration
- [../scripts/README.md](../scripts/README.md) - Database maintenance scripts
- [../docs/API_SERVER.md](../docs/API_SERVER.md) - Job management API

---

**Last Updated:** November 3, 2025  
**Schema Version:** 1.0RC8  
**Maintainer:** Cloud-dog / Viewdeck Engineering Limited


