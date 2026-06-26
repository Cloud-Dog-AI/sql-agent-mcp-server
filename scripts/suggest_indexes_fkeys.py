#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
# SQL Agent MCP Server repository
#
"""
Suggest Additional Indexes and Foreign Keys

Analyzes database and suggests:
- Missing indexes on frequently joined columns
- Missing foreign keys based on naming patterns
- Redundant indexes
"""

import sys
import logging
from pathlib import Path
from typing import Dict, List, Any, Tuple
from sqlalchemy import create_engine, inspect, text
from collections import defaultdict

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import get_config

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def analyze_column_names(tables_columns: Dict[str, List[Dict]]) -> List[Dict[str, Any]]:
    """
    Find potential foreign key relationships based on column names
    
    Args:
        tables_columns: Dict mapping table names to list of column dicts
        
    Returns:
        List of suggested foreign key relationships
    """
    suggestions = []
    
    # Common FK patterns
    fk_patterns = ['_id', 'id', 'code', '_code', 'key', '_key']
    
    # Find columns that match FK patterns
    for table_name, columns in tables_columns.items():
        for col in columns:
            col_name = col['name'].lower()
            
            # Check if column name suggests it's a foreign key
            for pattern in fk_patterns:
                if col_name.endswith(pattern):
                    # Try to find referenced table
                    if pattern == '_id':
                        # Remove _id to get potential table name
                        potential_table = col_name[:-3]
                        if potential_table in tables_columns or f"{potential_table}s" in tables_columns:
                            ref_table = potential_table if potential_table in tables_columns else f"{potential_table}s"
                            suggestions.append({
                                'table': table_name,
                                'column': col['name'],
                                'referenced_table': ref_table,
                                'referenced_column': 'id',
                                'confidence': 'high',
                                'reason': f"Column name pattern: {col_name} → {ref_table}.id"
                            })
                    
                    elif col_name == 'iso_code':
                        # Special case: iso_code often references countries
                        if 'countries' in tables_columns and table_name != 'countries':
                            suggestions.append({
                                'table': table_name,
                                'column': col['name'],
                                'referenced_table': 'countries',
                                'referenced_column': 'iso_code',
                                'confidence': 'high',
                                'reason': "ISO code pattern: references countries table"
                            })
    
    return suggestions


def analyze_missing_indexes(inspector, schema, tables: List[str]) -> List[Dict[str, Any]]:
    """
    Suggest indexes for columns that should probably be indexed
    
    Args:
        inspector: SQLAlchemy inspector
        schema: Database schema
        tables: List of table names
        
    Returns:
        List of suggested indexes
    """
    suggestions = []
    
    for table_name in tables:
        try:
            # Get existing indexes
            existing_indexes = inspector.get_indexes(table_name, schema=schema)
            indexed_cols = set()
            for idx in existing_indexes:
                for col in idx.get('column_names', []):
                    indexed_cols.add(col.lower())
            
            # Get foreign keys (should have indexes)
            fks = inspector.get_foreign_keys(table_name, schema=schema)
            for fk in fks:
                for col in fk.get('constrained_columns', []):
                    if col.lower() not in indexed_cols:
                        suggestions.append({
                            'table': table_name,
                            'column': col,
                            'type': 'INDEX',
                            'reason': 'Foreign key column without index',
                            'priority': 'HIGH',
                            'sql': f"CREATE INDEX idx_{table_name}_{col} ON {table_name}({col});"
                        })
            
            # Get all columns
            columns = inspector.get_columns(table_name, schema=schema)
            
            for col in columns:
                col_name = col['name'].lower()
                
                # Skip if already indexed
                if col_name in indexed_cols:
                    continue
                
                # Suggest indexes for common patterns
                if col_name in ['year', 'date', 'created_at', 'updated_at']:
                    suggestions.append({
                        'table': table_name,
                        'column': col['name'],
                        'type': 'INDEX',
                        'reason': f'Common filter/sort column: {col_name}',
                        'priority': 'MEDIUM',
                        'sql': f"CREATE INDEX idx_{table_name}_{col['name']} ON {table_name}({col['name']});"
                    })
                
                elif col_name.endswith('_id') or col_name.endswith('_code'):
                    suggestions.append({
                        'table': table_name,
                        'column': col['name'],
                        'type': 'INDEX',
                        'reason': f'Potential foreign key: {col_name}',
                        'priority': 'MEDIUM',
                        'sql': f"CREATE INDEX idx_{table_name}_{col['name']} ON {table_name}({col['name']});"
                    })
        
        except Exception as e:
            logger.debug(f"Error analyzing {table_name}: {e}")
    
    return suggestions


def apply_suggestions(engine, suggestions: List[Dict], dry_run: bool = True):
    """
    Apply suggested indexes and foreign keys
    
    Args:
        engine: SQLAlchemy engine
        suggestions: List of suggestions
        dry_run: If True, only print SQL without executing
    """
    if not suggestions:
        logger.info("No suggestions to apply")
        return
    
    logger.info("")
    logger.info("="*80)
    if dry_run:
        logger.info("SQL STATEMENTS (DRY RUN - not executed):")
    else:
        logger.info("APPLYING SUGGESTIONS:")
    logger.info("="*80)
    
    executed = 0
    failed = 0
    
    for i, suggestion in enumerate(suggestions, 1):
        sql = suggestion.get('sql', '')
        if not sql:
            continue
        
        logger.info(f"\n{i}. {suggestion.get('reason', 'N/A')}")
        logger.info(f"   {sql}")
        
        if not dry_run:
            try:
                with engine.connect() as conn:
                    conn.execute(text(sql))
                    conn.commit()
                logger.info("   ✅ Applied")
                executed += 1
            except Exception as e:
                logger.error(f"   ❌ Failed: {e}")
                failed += 1
    
    logger.info("")
    logger.info("="*80)
    if dry_run:
        logger.info(f"Total suggestions: {len([s for s in suggestions if s.get('sql')])}")
        logger.info("Run with --apply to execute these changes")
    else:
        logger.info(f"Applied: {executed}, Failed: {failed}")
    logger.info("="*80)


def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Suggest database indexes and foreign keys')
    parser.add_argument('--apply', action='store_true', help='Apply suggestions (default: dry run)')
    parser.add_argument('--indexes-only', action='store_true', help='Only suggest indexes')
    parser.add_argument('--fkeys-only', action='store_true', help='Only suggest foreign keys')
    args = parser.parse_args()
    
    logger.info("="*80)
    logger.info("DATABASE INDEX AND FOREIGN KEY SUGGESTIONS")
    logger.info("="*80)
    logger.info("")
    
    # Load config
    config = get_config()
    db_uri = config.get('db.uri')
    
    if not db_uri:
        logger.error("No database URI configured")
        return 1
    
    logger.info(f"Analyzing: {db_uri.split('@')[-1] if '@' in db_uri else db_uri}")
    
    try:
        # Fix MySQL URI to use pymysql
        if db_uri.startswith('mysql://'):
            db_uri = db_uri.replace('mysql://', 'mysql+pymysql://', 1)
        
        # Create engine
        engine = create_engine(db_uri)
        inspector = inspect(engine)
        
        # Get schema
        schema = None
        if 'mysql' in db_uri or 'mariadb' in db_uri:
            schema = db_uri.split('/')[-1].split('?')[0]
        
        # Get tables
        tables = inspector.get_table_names(schema=schema)
        logger.info(f"Found {len(tables)} tables")
        logger.info("")
        
        # Collect all columns
        tables_columns = {}
        for table in tables:
            cols = inspector.get_columns(table, schema=schema)
            tables_columns[table] = cols
        
        all_suggestions = []
        
        # Analyze missing indexes
        if not args.fkeys_only:
            logger.info("Analyzing for missing indexes...")
            index_suggestions = analyze_missing_indexes(inspector, schema, tables)
            all_suggestions.extend(index_suggestions)
            logger.info(f"Found {len(index_suggestions)} index suggestions")
        
        # Analyze potential foreign keys
        if not args.indexes_only:
            logger.info("Analyzing for potential foreign keys...")
            fk_suggestions = analyze_column_names(tables_columns)
            
            # Convert FK suggestions to SQL
            for suggestion in fk_suggestions:
                fk_name = f"fk_{suggestion['table']}_{suggestion['column']}"
                sql = (
                    f"ALTER TABLE {suggestion['table']} "
                    f"ADD CONSTRAINT {fk_name} "
                    f"FOREIGN KEY ({suggestion['column']}) "
                    f"REFERENCES {suggestion['referenced_table']}({suggestion['referenced_column']});"
                )
                suggestion['sql'] = sql
                suggestion['type'] = 'FOREIGN_KEY'
                suggestion['priority'] = 'MEDIUM'
            
            all_suggestions.extend(fk_suggestions)
            logger.info(f"Found {len(fk_suggestions)} foreign key suggestions")
        
        # Sort by priority
        priority_order = {'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}
        all_suggestions.sort(key=lambda x: priority_order.get(x.get('priority', 'LOW'), 2))
        
        # Apply or display
        apply_suggestions(engine, all_suggestions, dry_run=not args.apply)
        
        return 0
    
    except Exception as e:
        logger.error(f"Error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1


if __name__ == '__main__':
    sys.exit(main())

