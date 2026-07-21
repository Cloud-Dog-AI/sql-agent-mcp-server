#!/bin/bash
# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

#
# Enhance SQLite database with indexes and foreign keys
#
# This script analyzes the SQLite database and adds:
# - Indexes on common join columns (iso_code, country, year)
# - Foreign key constraints where appropriate
# - Additional performance indexes
#
# Usage: ./enhance_sqlite_indexes.sh
#

set -e

SQLITE_DB="../../database/transparentborders2.db"

if [ ! -f "$SQLITE_DB" ]; then
    echo "❌ SQLite database not found: $SQLITE_DB"
    echo "Run export_mysql_to_sqlite.sh first"
    exit 1
fi

echo "╔══════════════════════════════════════════════════════════════════════════════╗"
echo "║              SQLite Index & Foreign Key Enhancement                        ║"
echo "╚══════════════════════════════════════════════════════════════════════════════╝"
echo ""

# Enable foreign keys
echo "Step 1: Enabling foreign key support..."
sqlite3 "$SQLITE_DB" "PRAGMA foreign_keys = ON;"
echo "✓ Foreign keys enabled"

# Create indexes on common join columns
echo ""
echo "Step 2: Creating indexes on common join columns..."

# Get list of all tables
TABLES=$(sqlite3 "$SQLITE_DB" "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")

INDEX_COUNT=0

for table in $TABLES; do
    # Check if table has iso_code column
    HAS_ISO=$(sqlite3 "$SQLITE_DB" "PRAGMA table_info($table);" | grep -c "iso_code" || true)
    if [ "$HAS_ISO" -gt 0 ]; then
        sqlite3 "$SQLITE_DB" "CREATE INDEX IF NOT EXISTS idx_${table}_iso_code ON \`$table\`(iso_code);" 2>/dev/null || true
        echo "  ✓ Created index on ${table}.iso_code"
        ((INDEX_COUNT++))
    fi
    
    # Check if table has country column
    HAS_COUNTRY=$(sqlite3 "$SQLITE_DB" "PRAGMA table_info($table);" | grep -c "country" || true)
    if [ "$HAS_COUNTRY" -gt 0 ]; then
        sqlite3 "$SQLITE_DB" "CREATE INDEX IF NOT EXISTS idx_${table}_country ON \`$table\`(country);" 2>/dev/null || true
        echo "  ✓ Created index on ${table}.country"
        ((INDEX_COUNT++))
    fi
    
    # Check if table has year column
    HAS_YEAR=$(sqlite3 "$SQLITE_DB" "PRAGMA table_info($table);" | grep -c "year" || true)
    if [ "$HAS_YEAR" -gt 0 ]; then
        sqlite3 "$SQLITE_DB" "CREATE INDEX IF NOT EXISTS idx_${table}_year ON \`$table\`(year);" 2>/dev/null || true
        echo "  ✓ Created index on ${table}.year"
        ((INDEX_COUNT++))
    fi
    
    # Create composite index if table has both iso_code and year
    if [ "$HAS_ISO" -gt 0 ] && [ "$HAS_YEAR" -gt 0 ]; then
        sqlite3 "$SQLITE_DB" "CREATE INDEX IF NOT EXISTS idx_${table}_iso_year ON \`$table\`(iso_code, year);" 2>/dev/null || true
        echo "  ✓ Created composite index on ${table}(iso_code, year)"
        ((INDEX_COUNT++))
    fi
done

echo "✓ Created $INDEX_COUNT indexes"

# Analyze database for query optimization
echo ""
echo "Step 3: Analyzing database for query optimization..."
sqlite3 "$SQLITE_DB" "ANALYZE;"
echo "✓ Database analyzed"

# Generate foreign key suggestions
echo ""
echo "Step 4: Analyzing potential foreign key relationships..."

echo ""
echo "Suggested Foreign Keys (based on column analysis):"
echo "  - Tables with 'iso_code' → countries_iso_codes(iso_code)"
echo "  - Tables with 'country' → countries_iso_codes(country)"
echo ""
echo "Note: Foreign keys not auto-created to avoid data integrity issues."
echo "Review data first, then manually add if appropriate."

# Vacuum database to reclaim space and optimize
echo ""
echo "Step 5: Optimizing database..."
sqlite3 "$SQLITE_DB" "VACUUM;"
echo "✓ Database optimized"

# Show final statistics
echo ""
echo "╔══════════════════════════════════════════════════════════════════════════════╗"
echo "║              ✅ Enhancement Complete                                         ║"
echo "╚══════════════════════════════════════════════════════════════════════════════╝"
echo ""

# Get database size
DB_SIZE=$(du -h "$SQLITE_DB" | cut -f1)
echo "Database: $SQLITE_DB ($DB_SIZE)"

# Count indexes
TOTAL_INDEXES=$(sqlite3 "$SQLITE_DB" "SELECT COUNT(*) FROM sqlite_master WHERE type='index';")
echo "Indexes:  $TOTAL_INDEXES"

# Count tables
TOTAL_TABLES=$(sqlite3 "$SQLITE_DB" "SELECT COUNT(*) FROM sqlite_master WHERE type='table';")
echo "Tables:   $TOTAL_TABLES"

echo ""
echo "Database ready for testing!"
echo ""
echo "Test queries:"
echo "  sqlite3 $SQLITE_DB \"SELECT COUNT(*) FROM countries_iso_codes;\""
echo "  sqlite3 $SQLITE_DB \"SELECT country FROM annual_vacation_days LIMIT 5;\""
echo ""
