#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
# SQL Agent MCP Server repository
#
"""
Manually migrate the metadata table to SQLite

The metadata table has complex schema that caused issues in automated migration.
This script handles it specifically.
"""

import sqlite3
import mysql.connector
from decimal import Decimal

# Configuration
MYSQL_CONFIG = {
    'host': 'db1.db.example.com',
    'user': 'transparentborders',
    'password': 'RiverTableOrange',
    'database': 'transparentborders2'
}

SQLITE_DB = '../transparentborders2.db'

def main():
    print("╔══════════════════════════════════════════════════════════════════════════════╗")
    print("║              Metadata Table Migration                                       ║")
    print("╚══════════════════════════════════════════════════════════════════════════════╝")
    print("")
    
    try:
        # Connect to MySQL
        print("Connecting to MySQL...")
        mysql_conn = mysql.connector.connect(**MYSQL_CONFIG)
        mysql_cursor = mysql_conn.cursor()
        
        # Connect to SQLite
        print("Connecting to SQLite...")
        sqlite_conn = sqlite3.connect(SQLITE_DB)
        sqlite_cursor = sqlite_conn.cursor()
        
        # Get MySQL table structure
        print("\nGetting metadata table structure...")
        mysql_cursor.execute("DESCRIBE metadata")
        columns = mysql_cursor.fetchall()
        
        print("Columns found:")
        for col in columns:
            print(f"  - {col[0]}: {col[1]}")
        
        # Create SQLite table with simplified schema
        print("\nCreating SQLite table...")
        sqlite_cursor.execute("DROP TABLE IF EXISTS metadata")
        
        # Build CREATE TABLE based on actual columns
        col_defs = []
        col_names = []
        for col in columns:
            col_name = col[0]
            col_names.append(col_name)
            mysql_type = col[1].upper()
            
            # Convert type
            if any(x in mysql_type for x in ['INT', 'SERIAL']):
                sqlite_type = 'INTEGER'
            elif any(x in mysql_type for x in ['CHAR', 'TEXT', 'CLOB', 'VARCHAR']):
                sqlite_type = 'TEXT'
            elif any(x in mysql_type for x in ['REAL', 'DOUBLE', 'FLOAT', 'DECIMAL']):
                sqlite_type = 'REAL'
            else:
                sqlite_type = 'TEXT'
            
            nullable = "" if col[2] == 'YES' else " NOT NULL"
            
            # Primary key handling
            if col[3] == 'PRI':
                col_def = f"`{col_name}` {sqlite_type} PRIMARY KEY{nullable}"
            else:
                col_def = f"`{col_name}` {sqlite_type}{nullable}"
            
            col_defs.append(col_def)
        
        create_sql = "CREATE TABLE metadata (\n  " + ",\n  ".join(col_defs) + "\n)"
        print(f"\nCREATE TABLE SQL:\n{create_sql}\n")
        sqlite_cursor.execute(create_sql)
        print("✓ Table created")
        
        # Get data from MySQL
        print("\nFetching data from MySQL...")
        mysql_cursor.execute("SELECT * FROM metadata")
        rows = mysql_cursor.fetchall()
        print(f"✓ Found {len(rows)} rows")
        
        if rows:
            # Convert data
            print("Converting data types...")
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
            
            # Insert data
            print("Inserting data into SQLite...")
            placeholders = ','.join(['?' for _ in col_names])
            col_list = ','.join([f'`{c}`' for c in col_names])
            insert_sql = f"INSERT INTO metadata ({col_list}) VALUES ({placeholders})"
            
            sqlite_cursor.executemany(insert_sql, converted_rows)
            sqlite_conn.commit()
            print(f"✓ Inserted {len(converted_rows)} rows")
            
            # Verify
            sqlite_cursor.execute("SELECT COUNT(*) FROM metadata")
            count = sqlite_cursor.fetchone()[0]
            print(f"✓ Verified: {count} rows in SQLite")
        
        # Close connections
        mysql_cursor.close()
        mysql_conn.close()
        sqlite_cursor.close()
        sqlite_conn.close()
        
        print("\n╔══════════════════════════════════════════════════════════════════════════════╗")
        print("║              ✅ Metadata Table Migration Complete                            ║")
        print("╚══════════════════════════════════════════════════════════════════════════════╝")
        print("")
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == '__main__':
    import sys
    sys.exit(main())

