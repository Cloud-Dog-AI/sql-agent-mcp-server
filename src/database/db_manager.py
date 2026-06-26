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

"""Database connection and management

Covers: FR-01 through FR-20 (query execution, schema introspection,
        connection management, result formatting)
Covers: UC-08 through UC-22 (database query and schema use cases)
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from cloud_dog_logging import AppLogger, get_logger
from cloud_dog_db import build_sync_engine
from sqlalchemy import MetaData, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from .cloud_dog_db_compat import settings_from_db_uri


class DatabaseManager:
    """Manages database connections and operations"""
    
    def __init__(self, db_uri: str, logger: Optional[AppLogger] = None):
        """
        Initialize database manager
        
        Args:
            db_uri: Database connection URI
            logger: Logger instance
        """
        self.db_uri = db_uri
        self.logger = logger or get_logger(__name__)
        self.engine: Optional[Engine] = None
        self.metadata: Optional[MetaData] = None
        self.dialect: str = ""
        self._schema_cache: Dict[str, Any] = {}
        self._last_schema_update: Optional[datetime] = None
    
    def connect(self) -> bool:
        """
        Connect to the database
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            self.logger.info("Connecting to database...")
            settings = settings_from_db_uri(self.db_uri)
            self.engine = build_sync_engine(settings)
            
            # Test connection
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            
            self.dialect = self.engine.dialect.name
            self.logger.info(f"Successfully connected to {self.dialect} database")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to connect to database: {e}")
            return False
    
    def validate_connection(self) -> bool:
        """
        Validate database connection
        
        Returns:
            True if connection is valid, False otherwise
        """
        if not self.engine:
            return False
        
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception as e:
            self.logger.error(f"Database connection validation failed: {e}")
            return False
    
    def get_tables(self) -> List[str]:
        """
        Get list of tables in the database
        
        Returns:
            List of table names
        """
        try:
            inspector = inspect(self.engine)
            tables = inspector.get_table_names()
            self.logger.debug(f"Found {len(tables)} tables in database")
            return tables
        except Exception as e:
            self.logger.error(f"Error getting tables: {e}")
            return []
    
    def get_table_schema(self, table_name: str) -> Dict[str, Any]:
        """
        Get schema information for a table
        
        Args:
            table_name: Name of the table
        
        Returns:
            Dictionary with table schema information
        """
        try:
            inspector = inspect(self.engine)
            
            columns = inspector.get_columns(table_name)
            primary_keys = inspector.get_pk_constraint(table_name)
            foreign_keys = inspector.get_foreign_keys(table_name)
            indexes = inspector.get_indexes(table_name)
            
            schema = {
                'table_name': table_name,
                'columns': columns,
                'primary_keys': primary_keys,
                'foreign_keys': foreign_keys,
                'indexes': indexes
            }
            
            return schema
        except Exception as e:
            self.logger.error(f"Error getting schema for table {table_name}: {e}")
            return {}
    
    def get_all_schemas(self) -> Dict[str, Dict[str, Any]]:
        """
        Get schema information for all tables
        
        Returns:
            Dictionary mapping table names to schema information
        """
        schemas = {}
        tables = self.get_tables()
        
        for table in tables:
            schema = self.get_table_schema(table)
            if schema:
                schemas[table] = schema
        
        self._schema_cache = schemas
        self._last_schema_update = datetime.now()
        
        return schemas
    
    def execute_query(self, query: str, params: Optional[Dict] = None) -> List[Dict[str, Any]]:
        """
        Execute a SQL query
        
        Args:
            query: SQL query to execute
            params: Query parameters
        
        Returns:
            List of result rows as dictionaries
        """
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text(query), params or {})
                
                # Fetch results if it's a SELECT query
                if result.returns_rows:
                    rows = result.fetchall()
                    # Convert to list of dictionaries
                    return [dict(row._mapping) for row in rows]
                
                return []
        except SQLAlchemyError as e:
            self.logger.error(f"Error executing query: {e}")
            raise

    def execute_update(self, query: str, params: Optional[Dict] = None) -> int:
        """
        Execute a SQL statement that mutates state (INSERT/UPDATE/DELETE/DDL).

        Args:
            query: SQL statement to execute
            params: Optional parameters

        Returns:
            Number of affected rows if available, otherwise 0
        """
        try:
            if not self.engine:
                raise RuntimeError("Database engine not initialised - call connect() first")
            # Use a transaction for update statements
            with self.engine.begin() as conn:
                result = conn.execute(text(query), params or {})
                try:
                    return int(result.rowcount or 0)
                except Exception:
                    return 0
        except SQLAlchemyError as e:
            self.logger.error(f"Error executing update: {e}")
            raise
    
    def get_sample_data(self, table_name: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get sample data from a table
        
        Args:
            table_name: Name of the table
            limit: Maximum number of rows to fetch
        
        Returns:
            List of sample rows
        """
        try:
            query = f"SELECT * FROM {table_name} LIMIT {limit}"
            return self.execute_query(query)
        except Exception as e:
            self.logger.error(f"Error getting sample data from {table_name}: {e}")
            return []
    
    def get_dialect(self) -> str:
        """Get database dialect"""
        return self.dialect
    
    def get_last_schema_update(self) -> Optional[datetime]:
        """Get timestamp of last schema update"""
        return self._last_schema_update
    
    def close(self):
        """Close database connection"""
        if self.engine:
            self.engine.dispose()
            self.logger.info("Database connection closed")
