#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
# SQL Agent MCP Server repository
#
"""
Grant permissions to transparentborders user in PostgreSQL
"""

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
import sys

# Superuser credentials
POSTGRES_CONFIG = {
    'host': 'db2.db.example.com',
    'user': 'postgres',
    'password': 'PadnigUdter8',
    'database': 'postgres'
}

TARGET_DB = 'transparentborders2'

def main():
    print("╔══════════════════════════════════════════════════════════════════════════════╗")
    print("║              Granting PostgreSQL Permissions                                ║")
    print("╚══════════════════════════════════════════════════════════════════════════════╝")
    print("")
    
    try:
        # Connect as postgres superuser
        print("Step 1: Connecting as superuser...")
        conn = psycopg2.connect(**POSTGRES_CONFIG)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        print("✓ Connected")
        
        # Check if database exists, create if not
        print(f"\nStep 2: Checking database '{TARGET_DB}'...")
        cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TARGET_DB,))
        if not cursor.fetchone():
            cursor.execute(f'CREATE DATABASE {TARGET_DB} OWNER transparentborders')
            print(f"✓ Created database: {TARGET_DB}")
        else:
            print(f"✓ Database exists: {TARGET_DB}")
            # Change owner
            cursor.execute(f'ALTER DATABASE {TARGET_DB} OWNER TO transparentborders')
            print("✓ Set owner to transparentborders")
        
        cursor.close()
        conn.close()
        
        # Connect to target database
        print(f"\nStep 3: Connecting to {TARGET_DB}...")
        target_config = POSTGRES_CONFIG.copy()
        target_config['database'] = TARGET_DB
        conn = psycopg2.connect(**target_config)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        print("✓ Connected")
        
        # Grant permissions
        print("\nStep 4: Granting permissions...")
        cursor.execute("GRANT ALL ON SCHEMA public TO transparentborders")
        print("  ✓ GRANT ALL ON SCHEMA public")
        
        cursor.execute("GRANT CREATE ON SCHEMA public TO transparentborders")
        print("  ✓ GRANT CREATE ON SCHEMA public")
        
        cursor.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO transparentborders")
        print("  ✓ ALTER DEFAULT PRIVILEGES")
        
        cursor.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO transparentborders")
        print("  ✓ ALTER DEFAULT PRIVILEGES (sequences)")
        
        # Verify permissions
        print("\nStep 5: Verifying permissions...")
        cursor.execute("""
            SELECT has_schema_privilege('transparentborders', 'public', 'CREATE') as can_create
        """)
        result = cursor.fetchone()
        if result[0]:
            print("✓ transparentborders user can CREATE in public schema")
        else:
            print("❌ Permission grant may have failed")
        
        cursor.close()
        conn.close()
        
        print("\n╔══════════════════════════════════════════════════════════════════════════════╗")
        print("║              ✅ Permissions Granted                                          ║")
        print("╚══════════════════════════════════════════════════════════════════════════════╝")
        print("")
        print("Ready to run migration:")
        print("  python3 mysql_to_postgres.py")
        print("")
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == '__main__':
    sys.exit(main())

