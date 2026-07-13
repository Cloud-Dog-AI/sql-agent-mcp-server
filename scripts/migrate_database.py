#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
# SQL Agent MCP Server repository
#
"""
Database Migration Script

Migrates entire database from source to target (e.g., MySQL → SQLite3)
Preserves:
- Table structures
- Data
- Indexes (where supported)
- Constraints (where supported)
"""

import sys
import logging
from pathlib import Path
from typing import List, Optional
from sqlalchemy import create_engine, MetaData, Table, inspect, text
from sqlalchemy.schema import CreateTable, CreateIndex
from sqlalchemy.sql import select
import time

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class DatabaseMigrator:
    """Handles database migration between different engines"""
    
    def __init__(self, source_uri: str, target_uri: str):
        """
        Initialize migrator
        
        Args:
            source_uri: Source database URI
            target_uri: Target database URI
        """
        self.source_uri = source_uri
        self.target_uri = target_uri
        self.source_engine = None
        self.target_engine = None
        self.metadata = MetaData()
    
    def connect(self):
        """Establish connections to source and target databases"""
        # Fix MySQL URIs to use pymysql
        if self.source_uri.startswith('mysql://'):
            self.source_uri = self.source_uri.replace('mysql://', 'mysql+pymysql://', 1)
        if self.target_uri.startswith('mysql://'):
            self.target_uri = self.target_uri.replace('mysql://', 'mysql+pymysql://', 1)
        
        logger.info(f"Connecting to source: {self.source_uri.split('@')[-1] if '@' in self.source_uri else self.source_uri}")
        self.source_engine = create_engine(self.source_uri)
        
        logger.info(f"Connecting to target: {self.target_uri.split('@')[-1] if '@' in self.target_uri else self.target_uri}")
        self.target_engine = create_engine(self.target_uri)
        
        # Test connections
        try:
            with self.source_engine.connect() as conn:
                pass
            logger.info("✅ Source connection OK")
        except Exception as e:
            logger.error(f"❌ Source connection failed: {e}")
            raise
        
        try:
            with self.target_engine.connect() as conn:
                pass
            logger.info("✅ Target connection OK")
        except Exception as e:
            logger.error(f"❌ Target connection failed: {e}")
            raise
    
    def get_tables(self, table_filter: Optional[List[str]] = None) -> List[str]:
        """
        Get list of tables to migrate
        
        Args:
            table_filter: Optional list of specific table names to migrate
            
        Returns:
            List of table names
        """
        inspector = inspect(self.source_engine)
        
        # Get schema if MySQL/MariaDB
        schema = None
        if 'mysql' in self.source_uri or 'mariadb' in self.source_uri:
            schema = self.source_uri.split('/')[-1].split('?')[0]
        
        all_tables = inspector.get_table_names(schema=schema)
        
        if table_filter:
            tables = [t for t in all_tables if t in table_filter]
            if len(tables) < len(table_filter):
                missing = set(table_filter) - set(tables)
                logger.warning(f"Tables not found: {missing}")
        else:
            tables = all_tables
        
        return tables
    
    def migrate_table_structure(self, table_name: str) -> Table:
        """
        Migrate table structure from source to target
        
        Args:
            table_name: Name of table to migrate
            
        Returns:
            SQLAlchemy Table object
        """
        # Reflect table from source
        source_table = Table(table_name, self.metadata, autoload_with=self.source_engine)
        
        # Create table in target
        # Note: This automatically handles type conversion between databases
        source_table.create(self.target_engine, checkfirst=True)
        
        logger.info(f"  ✅ Structure migrated ({len(source_table.columns)} columns)")
        
        return source_table
    
    def migrate_table_data(self, table: Table, batch_size: int = 1000):
        """
        Migrate table data in batches
        
        Args:
            table: SQLAlchemy Table object
            batch_size: Number of rows per batch
        """
        table_name = table.name
        
        # Count rows in source
        with self.source_engine.connect() as source_conn:
            count_result = source_conn.execute(select(table))
            rows = count_result.fetchall()
            total_rows = len(rows)
        
        if total_rows == 0:
            logger.info(f"  ℹ️  No data to migrate")
            return
        
        # Migrate in batches
        migrated = 0
        failed = 0
        
        try:
            with self.target_engine.connect() as target_conn:
                batch = []
                
                for row in rows:
                    # Convert row to dict
                    row_dict = dict(row._mapping)
                    batch.append(row_dict)
                    
                    # Insert batch when full
                    if len(batch) >= batch_size:
                        try:
                            target_conn.execute(table.insert(), batch)
                            target_conn.commit()
                            migrated += len(batch)
                            logger.info(f"  ⏳ Progress: {migrated}/{total_rows} rows")
                            batch = []
                        except Exception as e:
                            logger.error(f"  ❌ Batch failed: {e}")
                            failed += len(batch)
                            batch = []
                
                # Insert remaining rows
                if batch:
                    try:
                        target_conn.execute(table.insert(), batch)
                        target_conn.commit()
                        migrated += len(batch)
                    except Exception as e:
                        logger.error(f"  ❌ Final batch failed: {e}")
                        failed += len(batch)
        
        except Exception as e:
            logger.error(f"  ❌ Data migration failed: {e}")
            raise
        
        logger.info(f"  ✅ Data migrated: {migrated} rows (failed: {failed})")
    
    def migrate_indexes(self, table_name: str):
        """
        Migrate indexes (where supported)
        
        Args:
            table_name: Name of table
        """
        # Get indexes from source
        source_inspector = inspect(self.source_engine)
        
        # Get schema for MySQL
        schema = None
        if 'mysql' in self.source_uri or 'mariadb' in self.source_uri:
            schema = self.source_uri.split('/')[-1].split('?')[0]
        
        try:
            indexes = source_inspector.get_indexes(table_name, schema=schema)
            
            if not indexes:
                return
            
            # Check if target supports indexes
            is_sqlite = 'sqlite' in self.target_uri
            
            if is_sqlite:
                # SQLite supports indexes
                with self.target_engine.connect() as conn:
                    for idx in indexes:
                        idx_name = idx['name']
                        columns = ', '.join(idx['column_names'])
                        unique = 'UNIQUE' if idx.get('unique') else ''
                        
                        # Create index
                        sql = f"CREATE {unique} INDEX IF NOT EXISTS {idx_name} ON {table_name} ({columns})"
                        try:
                            conn.execute(text(sql))
                            conn.commit()
                        except Exception as e:
                            logger.debug(f"  Index {idx_name} skipped: {e}")
                
                logger.info(f"  ✅ Indexes migrated: {len(indexes)}")
            else:
                logger.info(f"  ℹ️  Indexes not migrated (target database type)")
        
        except Exception as e:
            logger.debug(f"  Indexes not migrated: {e}")
    
    def migrate(self, tables: Optional[List[str]] = None, batch_size: int = 1000):
        """
        Perform full migration
        
        Args:
            tables: Optional list of specific tables to migrate
            batch_size: Batch size for data migration
        """
        start_time = time.time()
        
        # Get tables to migrate
        table_list = self.get_tables(tables)
        
        logger.info("")
        logger.info(f"Migrating {len(table_list)} table(s)...")
        logger.info("")
        
        success_count = 0
        failed_tables = []
        
        for i, table_name in enumerate(table_list, 1):
            logger.info(f"[{i}/{len(table_list)}] {table_name}")
            
            try:
                # Migrate structure
                table = self.migrate_table_structure(table_name)
                
                # Migrate data
                self.migrate_table_data(table, batch_size)
                
                # Migrate indexes
                self.migrate_indexes(table_name)
                
                success_count += 1
                logger.info("")
            
            except Exception as e:
                logger.error(f"  ❌ Failed: {e}")
                failed_tables.append(table_name)
                logger.info("")
        
        # Summary
        elapsed = time.time() - start_time
        logger.info("="*80)
        logger.info("MIGRATION SUMMARY")
        logger.info("="*80)
        logger.info(f"Total tables: {len(table_list)}")
        logger.info(f"Successful: {success_count}")
        logger.info(f"Failed: {len(failed_tables)}")
        if failed_tables:
            logger.info(f"Failed tables: {', '.join(failed_tables)}")
        logger.info(f"Time: {elapsed:.1f} seconds")
        logger.info("="*80)
    
    def close(self):
        """Close database connections"""
        if self.source_engine:
            self.source_engine.dispose()
        if self.target_engine:
            self.target_engine.dispose()

    def copy_metadata_table(self, metadata_table: str, metadata_target_uri: str, truncate_target: bool = False, batch_size: int = 1000):
        """
        Copy a single metadata table from source to a separate target database.
        - Creates the table if missing in the metadata DB
        - Optionally truncates existing data to avoid duplicates
        - Inserts all rows in batches
        """
        logger.info("")
        logger.info("="*80)
        logger.info(f"COPY METADATA TABLE → {metadata_table}")
        logger.info("="*80)

        # Reflect table from source
        source_table = Table(metadata_table, self.metadata, autoload_with=self.source_engine)

        # Connect to metadata target
        logger.info(f"Connecting to metadata target: {metadata_target_uri.split('@')[-1] if '@' in metadata_target_uri else metadata_target_uri}")
        metadata_engine = create_engine(metadata_target_uri)

        try:
            with metadata_engine.connect() as target_conn:
                # Ensure structure exists
                try:
                    source_table.create(metadata_engine, checkfirst=True)
                except Exception as e:
                    logger.warning(f"  ⚠️  Auto-create failed, applying Postgres-compatible DDL for '{metadata_table}': {e}")
                    # Fallback DDL compatible with Postgres (removes MySQL ON UPDATE clause)
                    ddl = (
                        "CREATE TABLE IF NOT EXISTS metadata (\n"
                        "  id VARCHAR(255) PRIMARY KEY,\n"
                        "  title VARCHAR(255) NOT NULL,\n"
                        "  tablename VARCHAR(255) NOT NULL,\n"
                        "  creator VARCHAR(255) NOT NULL,\n"
                        "  source TEXT NOT NULL,\n"
                        "  description TEXT,\n"
                        "  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,\n"
                        "  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP\n"
                        ")"
                    )
                    try:
                        target_conn.execute(text(ddl))
                        target_conn.commit()
                        logger.info("  ✅ Applied fallback DDL for metadata table")
                    except Exception as ddl_e:
                        logger.error(f"  ❌ Fallback DDL failed: {ddl_e}")
                        raise

                # Optionally truncate to avoid duplicates
                if truncate_target:
                    try:
                        target_conn.execute(text(f'DELETE FROM {metadata_table}'))
                        target_conn.commit()
                        logger.info("  ✅ Truncated target metadata table")
                    except Exception as e:
                        logger.warning(f"  ⚠️  Could not truncate target table: {e}")

                # Read all rows from source
                with self.source_engine.connect() as source_conn:
                    result = source_conn.execute(select(source_table))
                    rows = result.fetchall()

                total_rows = len(rows)
                if total_rows == 0:
                    logger.info("  ℹ️  No metadata rows to copy")
                    return

                # Batch insert
                migrated = 0
                batch = []
                for row in rows:
                    row_dict = dict(row._mapping)
                    batch.append(row_dict)

                    if len(batch) >= batch_size:
                        try:
                            target_conn.execute(source_table.insert(), batch)
                            target_conn.commit()
                            migrated += len(batch)
                            logger.info(f"  ⏳ Progress: {migrated}/{total_rows} rows")
                            batch = []
                        except Exception as e:
                            logger.error(f"  ❌ Batch failed: {e}")
                            batch = []

                if batch:
                    try:
                        target_conn.execute(source_table.insert(), batch)
                        target_conn.commit()
                        migrated += len(batch)
                    except Exception as e:
                        logger.error(f"  ❌ Final batch failed: {e}")

                logger.info(f"  ✅ Copied {migrated} metadata rows")
        finally:
            metadata_engine.dispose()


def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Migrate database')
    parser.add_argument('--source', required=True, help='Source database URI')
    parser.add_argument('--target', required=True, help='Target database URI')
    parser.add_argument('--tables', nargs='+', help='Specific tables to migrate (default: all)')
    parser.add_argument('--batch-size', type=int, default=1000, help='Batch size for data migration')
    parser.add_argument('--metadata-table', default='metadata', help='Metadata table name (default: metadata)')
    parser.add_argument('--metadata-target-uri', help='Separate metadata target database URI (optional)')
    parser.add_argument('--metadata-only', action='store_true', help='Only copy the metadata table to metadata-target-uri')
    parser.add_argument('--truncate-target', action='store_true', help='Truncate target tables before inserting')
    args = parser.parse_args()
    
    logger.info("="*80)
    logger.info("DATABASE MIGRATION")
    logger.info("="*80)
    logger.info("")
    
    migrator = None
    
    try:
        # Create migrator
        migrator = DatabaseMigrator(args.source, args.target)
        
        # Connect
        migrator.connect()

        # Metadata-only mode
        if args.metadata_only:
            if not args.metadata_target_uri:
                raise ValueError("--metadata-only requires --metadata-target-uri")
            migrator.copy_metadata_table(
                metadata_table=args.metadata_table,
                metadata_target_uri=args.metadata_target_uri,
                truncate_target=args.truncate_target,
                batch_size=args.batch_size,
            )
        else:
            # Full migration to main target
            migrator.migrate(args.tables, args.batch_size)
            # Optional: also copy metadata to separate DB
            if args.metadata_target_uri:
                migrator.copy_metadata_table(
                    metadata_table=args.metadata_table,
                    metadata_target_uri=args.metadata_target_uri,
                    truncate_target=args.truncate_target,
                    batch_size=args.batch_size,
                )
        
        logger.info("")
        logger.info("✅ Migration complete!")
        
        return 0
    
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1
    
    finally:
        if migrator:
            migrator.close()


if __name__ == '__main__':
    from sqlalchemy import text
    sys.exit(main())

