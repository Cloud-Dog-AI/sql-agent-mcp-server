#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
# SQL Agent MCP Server repository
#
"""
MySQL to PostgreSQL Migration Script

Migrates transparentborders2 MySQL database to PostgreSQL
"""

import mysql.connector
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from decimal import Decimal
import sys

# Configuration
MYSQL_CONFIG = {
    'host': 'db1.db.example.com',
    'user': 'transparentborders',
    'password': 'RiverTableOrange',
    'database': 'transparentborders2'
}

POSTGRES_CONFIG = {
    'host': 'db2.db.example.com',
    'user': 'transparentborders',
    'password': 'RiverTableOrange',
    'database': 'postgres'  # Connect to postgres db first to create our db
}

TARGET_DB = 'transparentborders'

def mysql_type_to_postgres(mysql_type: str) -> str:
    """Convert MySQL data type to PostgreSQL type"""
    mysql_type = mysql_type.upper()
    
    if 'TINYINT(1)' in mysql_type:
        return 'BOOLEAN'
    elif any(x in mysql_type for x in ['TINYINT', 'SMALLINT']):
        return 'SMALLINT'
    elif 'MEDIUMINT' in mysql_type or 'INT' in mysql_type:
        return 'INTEGER'
    elif 'BIGINT' in mysql_type:
        return 'BIGINT'
    elif 'DECIMAL' in mysql_type or 'NUMERIC' in mysql_type:
        return 'NUMERIC'
    elif 'FLOAT' in mysql_type:
        return 'REAL'
    elif 'DOUBLE' in mysql_type:
        return 'DOUBLE PRECISION'
    elif 'DATETIME' in mysql_type or 'TIMESTAMP' in mysql_type:
        return 'TIMESTAMP'
    elif 'DATE' in mysql_type:
        return 'DATE'
    elif 'TIME' in mysql_type:
        return 'TIME'
    elif 'CHAR' in mysql_type or 'VARCHAR' in mysql_type:
        return mysql_type.replace('VARCHAR', 'VARCHAR').replace('CHAR', 'CHAR')
    elif 'TEXT' in mysql_type or 'CLOB' in mysql_type:
        return 'TEXT'
    elif 'BLOB' in mysql_type or 'BINARY' in mysql_type:
        return 'BYTEA'
    else:
        return 'TEXT'  # Default

def create_database_if_not_exists(pg_cursor):
    """Create target database if it doesn't exist"""
    pg_cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TARGET_DB,))
    if not pg_cursor.fetchone():
        pg_cursor.execute(f'CREATE DATABASE {TARGET_DB}')
        print(f"✓ Created database: {TARGET_DB}")
    else:
        print(f"✓ Database exists: {TARGET_DB}")

def main():
    print("╔══════════════════════════════════════════════════════════════════════════════╗")
    print("║              MySQL → PostgreSQL Migration                                   ║")
    print("╚══════════════════════════════════════════════════════════════════════════════╝")
    print("")
    
    try:
        # Connect to MySQL
        print("Step 1: Connecting to MySQL...")
        mysql_conn = mysql.connector.connect(**MYSQL_CONFIG)
        mysql_cursor = mysql_conn.cursor()
        print("✓ Connected to MySQL")
        
        # Connect to PostgreSQL (postgres database)
        print("\nStep 2: Connecting to PostgreSQL...")
        pg_conn = psycopg2.connect(**POSTGRES_CONFIG)
        pg_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        pg_cursor = pg_conn.cursor()
        print("✓ Connected to PostgreSQL")
        
        # Create target database
        print("\nStep 3: Creating target database...")
        create_database_if_not_exists(pg_cursor)
        
        # Close connection to postgres db
        pg_cursor.close()
        pg_conn.close()
        
        # Reconnect to target database
        print("\nStep 4: Connecting to target database...")
        target_config = POSTGRES_CONFIG.copy()
        target_config['database'] = TARGET_DB
        pg_conn = psycopg2.connect(**target_config)
        pg_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        pg_cursor = pg_conn.cursor()
        print(f"✓ Connected to {TARGET_DB}")
        
        # Get list of tables
        print("\nStep 5: Getting table list...")
        mysql_cursor.execute("SHOW TABLES")
        tables = [table[0] for table in mysql_cursor.fetchall() if table[0] != 'countries']
        print(f"✓ Found {len(tables)} tables to migrate")
        
        # Migrate each table
        print("\nStep 6: Migrating tables...")
        total_rows = 0
        
        for table in tables:
            print(f"\n  Table: {table}")
            
            try:
                # Get MySQL table structure
                mysql_cursor.execute(f"DESCRIBE `{table}`")
                columns = mysql_cursor.fetchall()
                
                # Build PostgreSQL CREATE TABLE statement
                col_defs = []
                col_names = []
                primary_key = None
                
                for col in columns:
                    col_name = col[0]
                    col_names.append(col_name)
                    mysql_type = col[1]
                    pg_type = mysql_type_to_postgres(mysql_type)
                    nullable = "" if col[2] == 'YES' else " NOT NULL"
                    
                    if col[3] == 'PRI':
                        primary_key = col_name
                    
                    col_def = f'"{col_name}" {pg_type}{nullable}'
                    col_defs.append(col_def)
                
                # Add primary key constraint
                if primary_key:
                    col_defs.append(f'PRIMARY KEY ("{primary_key}")')
                
                create_sql = f'CREATE TABLE IF NOT EXISTS "{table}" (\n  ' + ',\n  '.join(col_defs) + '\n)'
                
                # Drop table if exists (for clean migration)
                pg_cursor.execute(f'DROP TABLE IF EXISTS "{table}" CASCADE')
                pg_cursor.execute(create_sql)
                print(f"    ✓ Created table")
                
                # Get data from MySQL
                mysql_cursor.execute(f"SELECT * FROM `{table}`")
                rows = mysql_cursor.fetchall()
                
                if rows:
                    # Convert data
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
                    
                    # Insert data in batches
                    placeholders = ','.join(['%s' for _ in col_names])
                    col_list = ','.join([f'"{c}"' for c in col_names])
                    insert_sql = f'INSERT INTO "{table}" ({col_list}) VALUES ({placeholders})'
                    
                    batch_size = 1000
                    for i in range(0, len(converted_rows), batch_size):
                        batch = converted_rows[i:i+batch_size]
                        pg_cursor.executemany(insert_sql, batch)
                    
                    print(f"    ✓ Migrated {len(converted_rows)} rows")
                    total_rows += len(converted_rows)
                    
                    # Create indexes on common columns
                    for idx_col in ['iso_code', 'country', 'year']:
                        if idx_col in col_names:
                            idx_name = f"idx_{table}_{idx_col}"
                            try:
                                pg_cursor.execute(f'CREATE INDEX IF NOT EXISTS "{idx_name}" ON "{table}"("{idx_col}")')
                                print(f"    ✓ Created index on {idx_col}")
                            except:
                                pass
                else:
                    print(f"    ⚠ No data")
                
            except Exception as e:
                print(f"    ❌ Error: {e}")
                continue
        
        # Close connections
        mysql_cursor.close()
        mysql_conn.close()
        pg_cursor.close()
        pg_conn.close()
        
        print("\n╔══════════════════════════════════════════════════════════════════════════════╗")
        print("║              ✅ Migration Complete                                           ║")
        print("╚══════════════════════════════════════════════════════════════════════════════╝")
        print(f"\nDatabase: {TARGET_DB}@db2.db.example.com")
        print(f"Tables:   {len(tables)}")
        print(f"Rows:     {total_rows:,}")
        print("\nTest connection:")
        print(f"  psql -h db2.db.example.com -U transparentborders -d {TARGET_DB}")
        print("")
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == '__main__':
    sys.exit(main())

