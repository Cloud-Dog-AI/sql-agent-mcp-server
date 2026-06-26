#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
# SQL Agent MCP Server repository
#
"""
Rebuild context without restarting the server.
This will detect stale tables (with old analyzed_at) and rebuild only those.
"""

import sys
import os
import logging
from pathlib import Path

# Add src to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / "src"))

from database.db_manager import DatabaseManager
from database.context_builder import ContextBuilder
from config.config_manager import ConfigManager

def main():
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger("context_rebuild")
    
    logger.info("="*60)
    logger.info("Context Rebuild Tool")
    logger.info("="*60)
    
    # Load config
    logger.info("Loading configuration...")
    config = ConfigManager()
    
    # Get database connection details
    db_uri = config.get('db.uri')
    if not db_uri:
        logger.error("Database URI not configured")
        return 1
    
    logger.info(f"Database: {db_uri.split('@')[1] if '@' in db_uri else 'configured'}")
    
    # Initialize database manager
    logger.info("Connecting to database...")
    db_manager = DatabaseManager(db_uri=db_uri, logger=logger)
    
    # Get context builder config
    cache_folder = config.get('context.cache_folder', 'cache')
    context_ttl = config.get('context.ttl', 3600)
    metadata_table = config.get('db.metadata_table')
    
    logger.info(f"Cache folder: {cache_folder}")
    logger.info(f"Context TTL: {context_ttl}s")
    logger.info(f"Metadata table: {metadata_table or 'None'}")
    
    # Initialize context builder
    logger.info("Initializing context builder...")
    context_builder = ContextBuilder(
        db_manager=db_manager,
        cache_folder=cache_folder,
        context_ttl=context_ttl,
        metadata_table=metadata_table,
        field_analysis_enabled=True,  # Enable LLM field analysis for recovery
        skip_field_analysis=False,
        logger=logger
    )
    
    # Build context (will rebuild stale tables only)
    logger.info("\n" + "="*60)
    logger.info("Starting context build (stale tables only)...")
    logger.info("="*60 + "\n")
    
    try:
        context = context_builder.build_context(force_rebuild=False)
        
        logger.info("\n" + "="*60)
        logger.info("Context build completed successfully!")
        logger.info("="*60)
        logger.info(f"Total tables: {context.get('table_count', 0)}")
        
        # Check temporal join requirements
        if 'database' in context and 'temporal_join_requirements' in context['database']:
            temporal_reqs = context['database']['temporal_join_requirements']
            logger.info(f"Tables with temporal join requirements: {len(temporal_reqs)}")
            for table_name, req in list(temporal_reqs.items())[:5]:  # Show first 5
                logger.info(f"  - {table_name}: {req.get('temporal_keys', [])}")
        
        return 0
        
    except Exception as e:
        logger.error(f"Context build failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1

if __name__ == "__main__":
    sys.exit(main())

