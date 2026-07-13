#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
# SQL Agent MCP Server repository
#
"""
Extract Indexes and Foreign Keys from Database

Utility script to extract index and foreign key information from database
and update context.json with this information.
"""

import sys
import logging
from pathlib import Path
from typing import Dict, List, Any
from sqlalchemy import create_engine, inspect, MetaData, Table
from sqlalchemy.engine import Engine

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import get_config
from src.context import ContextManager

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_table_indexes(inspector, table_name: str, schema: str = None) -> List[Dict[str, Any]]:
    """
    Extract all indexes for a table
    
    Args:
        inspector: SQLAlchemy inspector
        table_name: Name of the table
        schema: Database schema/database name
        
    Returns:
        List of index dictionaries
    """
    try:
        indexes = inspector.get_indexes(table_name, schema=schema)
        result = []
        
        for idx in indexes:
            result.append({
                'name': idx.get('name'),
                'columns': idx.get('column_names', []),
                'unique': idx.get('unique', False),
                'type': 'BTREE'  # Default, MySQL specific info not always available
            })
        
        # Also get primary key as an index
        pk = inspector.get_pk_constraint(table_name, schema=schema)
        if pk and pk.get('constrained_columns'):
            # Check if PK is already in indexes
            pk_cols = set(pk['constrained_columns'])
            pk_exists = any(
                set(idx['columns']) == pk_cols and idx['unique']
                for idx in result
            )
            
            if not pk_exists:
                result.append({
                    'name': 'PRIMARY',
                    'columns': list(pk['constrained_columns']),
                    'unique': True,
                    'type': 'BTREE'
                })
        
        logger.info(f"  Found {len(result)} index(es) for {table_name}")
        return result
    
    except Exception as e:
        logger.error(f"  Error getting indexes for {table_name}: {e}")
        return []


def get_table_foreign_keys(inspector, table_name: str, schema: str = None) -> List[Dict[str, Any]]:
    """
    Extract all foreign keys for a table
    
    Args:
        inspector: SQLAlchemy inspector
        table_name: Name of the table
        schema: Database schema/database name
        
    Returns:
        List of foreign key dictionaries
    """
    try:
        foreign_keys = inspector.get_foreign_keys(table_name, schema=schema)
        result = []
        
        for fk in foreign_keys:
            result.append({
                'name': fk.get('name'),
                'columns': fk.get('constrained_columns', []),
                'referenced_table': fk.get('referred_table'),
                'referenced_columns': fk.get('referred_columns', []),
                'on_delete': fk.get('options', {}).get('ondelete', 'NO ACTION'),
                'on_update': fk.get('options', {}).get('onupdate', 'NO ACTION')
            })
        
        logger.info(f"  Found {len(result)} foreign key(s) for {table_name}")
        return result
    
    except Exception as e:
        logger.error(f"  Error getting foreign keys for {table_name}: {e}")
        return []


def extract_and_update_context(db_uri: str, context_file: str = './cache/context.json'):
    """
    Extract indexes and foreign keys from database and update context
    
    Args:
        db_uri: Database connection URI
        context_file: Path to context.json file
    """
    logger.info(f"Connecting to database: {db_uri.split('@')[-1] if '@' in db_uri else db_uri}")
    
    try:
        # Fix MySQL URI to use pymysql
        if db_uri.startswith('mysql://'):
            db_uri = db_uri.replace('mysql://', 'mysql+pymysql://', 1)
            logger.debug(f"Updated URI to use pymysql driver")
        
        # Create engine and inspector
        engine = create_engine(db_uri)
        inspector = inspect(engine)
        
        # Extract database name from URI for MySQL
        schema = None
        if 'mysql' in db_uri or 'mariadb' in db_uri:
            # Extract database name from URI
            if '/' in db_uri:
                schema = db_uri.split('/')[-1].split('?')[0]
        
        # Load context
        config = get_config()
        context_manager = ContextManager(config, logger)
        context_manager.load_context()
        
        if not context_manager.context_data or not context_manager.context_data.get('tables'):
            logger.error("No context loaded. Run context generation first.")
            return False
        
        logger.info(f"Loaded context with {len(context_manager.context_data['tables'])} tables")
        logger.info(f"Database schema: {schema or 'default'}")
        logger.info("")
        
        # Get list of tables
        tables = [t['name'] for t in context_manager.context_data['tables']]
        
        # Extract indexes and foreign keys for each table
        updated_count = 0
        for table_name in tables:
            logger.info(f"Processing: {table_name}")
            
            # Get indexes
            indexes = get_table_indexes(inspector, table_name, schema)
            
            # Get foreign keys
            foreign_keys = get_table_foreign_keys(inspector, table_name, schema)
            
            # Find table in context and update
            for table in context_manager.context_data['tables']:
                if table['name'] == table_name:
                    if indexes:
                        table['indexes'] = indexes
                    if foreign_keys:
                        table['foreign_keys'] = foreign_keys
                    updated_count += 1
                    break
            
            logger.info("")
        
        # Save updated context
        if updated_count > 0:
            logger.info(f"Updated {updated_count} tables with index/FK information")
            logger.info(f"Saving to: {context_file}")
            context_manager.save_context(context_manager.context_data)
            logger.info("✅ Context updated successfully!")
            return True
        else:
            logger.warning("No tables were updated")
            return False
    
    except Exception as e:
        logger.error(f"Error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return False


def main():
    """Main entry point"""
    logger.info("="*80)
    logger.info("INDEX AND FOREIGN KEY EXTRACTION")
    logger.info("="*80)
    logger.info("")
    
    # Load config
    config = get_config()
    db_uri = config.get('db.uri')
    
    if not db_uri:
        logger.error("No database URI configured. Set CLOUD_DOG__DB__URI in env file.")
        return 1
    
    # Extract and update
    success = extract_and_update_context(db_uri)
    
    if success:
        logger.info("")
        logger.info("="*80)
        logger.info("NEXT STEPS:")
        logger.info("="*80)
        logger.info("1. Review updated context.json")
        logger.info("2. Restart API server to load new context")
        logger.info("3. Test queries with improved schema understanding")
        logger.info("="*80)
        return 0
    else:
        return 1


if __name__ == '__main__':
    sys.exit(main())

