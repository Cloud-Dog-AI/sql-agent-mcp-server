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
# Export MySQL transparentborders2 database to SQLite format
#
# Usage: ./export_mysql_to_sqlite.sh
#

set -e

MYSQL_HOST="db1.db.example.com"
MYSQL_USER="transparentborders"
MYSQL_PASS="RiverTableOrange"
MYSQL_DB="transparentborders2"
SQLITE_DB="../../database/transparentborders2.db"
MYSQL_DUMP="../../database/transparentborders2_mysql.sql"

echo "╔══════════════════════════════════════════════════════════════════════════════╗"
echo "║              MySQL → SQLite Export Script                                   ║"
echo "╚══════════════════════════════════════════════════════════════════════════════╝"
echo ""

# Step 1: Dump MySQL database
echo "Step 1: Exporting MySQL database..."
mysqldump -h "$MYSQL_HOST" \
          -u "$MYSQL_USER" \
          -p"$MYSQL_PASS" \
          --compatible=ansi \
          --skip-extended-insert \
          --compact \
          "$MYSQL_DB" > "$MYSQL_DUMP" 2>&1 | grep -v "Warning"

echo "✓ MySQL dump created: $MYSQL_DUMP ($(wc -l < "$MYSQL_DUMP") lines)"

# Step 2: Convert MySQL dump to SQLite format
echo ""
echo "Step 2: Converting MySQL dump to SQLite format..."

# Remove MySQL-specific commands and convert to SQLite
sed -i 's/\\r\\n/\\n/g' "$MYSQL_DUMP"                          # Fix line endings
sed -i '/^\/\*.*\*\/;$/d' "$MYSQL_DUMP"                        # Remove MySQL comments
sed -i 's/ AUTO_INCREMENT=[0-9]*//g' "$MYSQL_DUMP"             # Remove AUTO_INCREMENT values
sed -i 's/ DEFAULT CHARSET=[a-z0-9]*//g' "$MYSQL_DUMP"         # Remove charset
sed -i 's/ COLLATE=[a-z0-9_]*//g' "$MYSQL_DUMP"                # Remove collation
sed -i 's/ ENGINE=[A-Za-z]*//g' "$MYSQL_DUMP"                  # Remove engine
sed -i 's/ AUTO_INCREMENT//g' "$MYSQL_DUMP"                    # Remove AUTO_INCREMENT keyword
sed -i 's/ unsigned//g' "$MYSQL_DUMP"                          # Remove unsigned
sed -i 's/ COMMENT.*,/,/g' "$MYSQL_DUMP"                       # Remove comments
sed -i 's/ CHARACTER SET [a-z0-9]*//g' "$MYSQL_DUMP"           # Remove character set
sed -i "s/\\\\'/''/g" "$MYSQL_DUMP"                            # Fix escaped quotes
sed -i 's/` /` /g' "$MYSQL_DUMP"                               # Normalize spaces
sed -i 's/int([0-9]*)/INTEGER/g' "$MYSQL_DUMP"                 # Convert int types
sed -i 's/tinyint([0-9]*)/INTEGER/g' "$MYSQL_DUMP"             # Convert tinyint
sed -i 's/smallint([0-9]*)/INTEGER/g' "$MYSQL_DUMP"            # Convert smallint
sed -i 's/mediumint([0-9]*)/INTEGER/g' "$MYSQL_DUMP"           # Convert mediumint
sed -i 's/bigint([0-9]*)/INTEGER/g' "$MYSQL_DUMP"              # Convert bigint
sed -i 's/double/REAL/g' "$MYSQL_DUMP"                         # Convert double
sed -i 's/float/REAL/g' "$MYSQL_DUMP"                          # Convert float
sed -i 's/datetime/TEXT/g' "$MYSQL_DUMP"                       # Convert datetime
sed -i 's/timestamp/TEXT/g' "$MYSQL_DUMP"                      # Convert timestamp
sed -i 's/ LOCK TABLES.*;//g' "$MYSQL_DUMP"                    # Remove LOCK TABLES
sed -i 's/ UNLOCK TABLES;//g' "$MYSQL_DUMP"                    # Remove UNLOCK TABLES
sed -i 's/^SET /-- SET /g' "$MYSQL_DUMP"                       # Comment out SET commands
sed -i 's/` //g' "$MYSQL_DUMP"                                 # Remove backticks

echo "✓ Converted to SQLite-compatible SQL"

# Step 3: Create SQLite database
echo ""
echo "Step 3: Creating SQLite database..."

# Remove old database if exists
rm -f "$SQLITE_DB"

# Import into SQLite
sqlite3 "$SQLITE_DB" < "$MYSQL_DUMP" 2>&1

echo "✓ SQLite database created: $SQLITE_DB"

# Step 4: Verify import
echo ""
echo "Step 4: Verifying import..."
TABLE_COUNT=$(sqlite3 "$SQLITE_DB" "SELECT COUNT(*) FROM sqlite_master WHERE type='table';")
echo "✓ Tables imported: $TABLE_COUNT"

# List tables with row counts
echo ""
echo "Tables and row counts:"
sqlite3 "$SQLITE_DB" "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;" | while read table; do
    count=$(sqlite3 "$SQLITE_DB" "SELECT COUNT(*) FROM \`$table\`;")
    printf "  %-40s %10s rows\n" "$table" "$count"
done

echo ""
echo "╔══════════════════════════════════════════════════════════════════════════════╗"
echo "║              ✅ Export Complete                                              ║"
echo "╚══════════════════════════════════════════════════════════════════════════════╝"
echo ""
echo "MySQL dump: $MYSQL_DUMP"
echo "SQLite DB:  $SQLITE_DB"
echo ""
echo "Next steps:"
echo "  1. Run: ./enhance_sqlite_indexes.sh"
echo "  2. Test with: sqlite3 $SQLITE_DB"
echo ""
