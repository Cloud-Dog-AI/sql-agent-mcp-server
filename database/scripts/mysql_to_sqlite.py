#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
# SQL Agent MCP Server repository
#
"""
MySQL to SQLite Migration Script

Migrates transparentborders2 MySQL database to SQLite
"""

import sqlite3
import mysql.connector
from typing import List, Dict, Any
import sys

# Configuration
MYSQL_CONFIG = {
    'host': 'db1.db.example.com',
    'user': 'transparentborders',
    'password': 'RiverTableOrange',
    'database': 'transparentborders2'
}

SQLITE_DB = '../transparentborders2.db'

def mysql_type_to_sqlite(mysql_type: str) -> str:
    """Convert MySQL data type to SQLite type"""
    mysql_type = mysql_type.upper()
    
    if any(x in mysql_type for x in ['INT', 'SERIAL']):
        return 'INTEGER'
    elif any(x in mysql_type for x in ['CHAR', 'TEXT', 'CLOB']):
        return 'TEXT'
    elif any(x in mysql_type for x in ['REAL', 'DOUBLE', 'FLOAT']):
        return 'REAL'
    elif any(x in mysql_type for x in ['BLOB', 'BINARY']):
        return 'BLOB'
    else:
        return 'TEXT'  # Default

def create_table_from_mysql_schema(cursor_mysql, cursor_sqlite, table_name: str):
    """Create SQLite table from MySQL schema"""
    # Get MySQL table structure
    cursor_mysql.execute(f"SHOW CREATE TABLE `{table_name}`")
    create_sql = cursor_mysql.fetchone()[1]
    
    # Get column info
    cursor_mysql.execute(f"DESCRIBE `{table_name}`")
    columns = cursor_mysql.fetchall()
    
    # Build SQLite CREATE TABLE statement
    col_defs = []
    for col in columns:
        col_name = col[0]
        col_type = mysql_type_to_sqlite(col[1])
        nullable = "" if col[2] == 'YES' else " NOT NULL"
        default = f" DEFAULT {col[4]}" if col[4] and col[4] != 'NULL' else ""
        extra = " PRIMARY KEY AUTOINCREMENT" if col[5] == 'auto_increment' else ""
        
        col_def = f"`{col_name}` {col_type}{nullable}{default}{extra}"
        col_defs.append(col_def)
    
    create_stmt = f"CREATE TABLE IF NOT EXISTS `{table_name}` (\n  " + ",\n  ".join(col_defs) + "\n)"
    
    print(f"  Creating table: {table_name}")
    cursor_sqlite.execute(f"DROP TABLE IF EXISTS `{table_name}`")
    cursor_sqlite.execute(create_stmt)

def copy_table_data(cursor_mysql, cursor_sqlite, table_name: str):
    """Copy data from MySQL to SQLite"""
    # Get all rows
    cursor_mysql.execute(f"SELECT * FROM `{table_name}`")
    rows = cursor_mysql.fetchall()
    
    if not rows:
        print(f"    No data in {table_name}")
        return 0
    
    # Get column names
    columns = [desc[0] for desc in cursor_mysql.description]
    placeholders = ','.join(['?' for _ in columns])
    col_names = ','.join([f'`{c}`' for c in columns])
    
    insert_stmt = f"INSERT INTO `{table_name}` ({col_names}) VALUES ({placeholders})"
    
    # Convert rows to handle Decimal and other types
    from decimal import Decimal
    converted_rows = []
    for row in rows:
        converted_row = []
        for val in row:
            if isinstance(val, Decimal):
                converted_row.append(float(val))
            elif val is None:
                converted_row.append(None)
            else:
                converted_row.append(val)
        converted_rows.append(tuple(converted_row))
    
    # Insert in batches
    batch_size = 1000
    total = len(converted_rows)
    for i in range(0, total, batch_size):
        batch = converted_rows[i:i+batch_size]
        cursor_sqlite.executemany(insert_stmt, batch)
    
    print(f"    Copied {total} rows")
    return total

def create_indexes(cursor_sqlite, table_name: str, columns: List[str]):
    """Create indexes on common join columns"""
    common_cols = ['iso_code', 'country', 'year']
    
    for col in common_cols:
        if col in columns:
            idx_name = f"idx_{table_name}_{col}"
            cursor_sqlite.execute(f"CREATE INDEX IF NOT EXISTS `{idx_name}` ON `{table_name}`(`{col}`)")
            print(f"    Created index on {table_name}.{col}")

def main():
    print("╔══════════════════════════════════════════════════════════════════════════════╗")
    print("║              MySQL → SQLite Migration                                       ║")
    print("╚══════════════════════════════════════════════════════════════════════════════╝")
    print("")
    
    try:
        # Connect to MySQL
        print("Step 1: Connecting to MySQL...")
        mysql_conn = mysql.connector.connect(**MYSQL_CONFIG)
        mysql_cursor = mysql_conn.cursor()
        print("✓ Connected to MySQL")
        
        # Connect to SQLite
        print("\nStep 2: Creating SQLite database...")
        sqlite_conn = sqlite3.connect(SQLITE_DB)
        sqlite_cursor = sqlite_conn.cursor()
        print(f"✓ SQLite database: {SQLITE_DB}")
        
        # Get list of tables
        print("\nStep 3: Getting table list...")
        mysql_cursor.execute("SHOW TABLES")
        tables = [table[0] for table in mysql_cursor.fetchall()]
        print(f"✓ Found {len(tables)} tables")
        
        # Migrate each table
        print("\nStep 4: Migrating tables...")
        total_rows = 0
        for table in tables:
            print(f"\n  Table: {table}")
            
            # Create table
            create_table_from_mysql_schema(mysql_cursor, sqlite_cursor, table)
            
            # Copy data
            rows_copied = copy_table_data(mysql_cursor, sqlite_cursor, table)
            total_rows += rows_copied
            
            # Create indexes
            mysql_cursor.execute(f"DESCRIBE `{table}`")
            columns = [col[0] for col in mysql_cursor.fetchall()]
            create_indexes(sqlite_cursor, table, columns)
            
            sqlite_conn.commit()
        
        # Optimize database
        print("\nStep 5: Optimizing database...")
        sqlite_cursor.execute("ANALYZE")
        sqlite_cursor.execute("VACUUM")
        sqlite_conn.commit()
        print("✓ Database optimized")
        
        # Close connections
        mysql_cursor.close()
        mysql_conn.close()
        sqlite_cursor.close()
        sqlite_conn.close()
        
        print("\n╔══════════════════════════════════════════════════════════════════════════════╗")
        print("║              ✅ Migration Complete                                           ║")
        print("╚══════════════════════════════════════════════════════════════════════════════╝")
        print(f"\nDatabase: {SQLITE_DB}")
        print(f"Tables:   {len(tables)}")
        print(f"Rows:     {total_rows:,}")
        print("\nTest query:")
        print(f"  sqlite3 {SQLITE_DB} \"SELECT COUNT(*) FROM countries_iso_codes;\"")
        print("")
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == '__main__':
    sys.exit(main())

