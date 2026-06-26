#!/usr/bin/env python3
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

"""
Test Database Setup for LLM Testing Framework
Creates and populates SQLite3 test database with generic schema
"""

import sqlite3
import os
from pathlib import Path
from typing import Optional
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]



class TestDatabase:
    """Manages test database creation and population"""
    
    def __init__(self, db_uri: str):
        """
        Initialize test database
        
        Args:
            db_uri: Database URI (e.g., 'sqlite3://./tests/test_db.sqlite')
        """
        self.db_uri = db_uri
        self.db_path = self._parse_uri(db_uri)
        self.conn: Optional[sqlite3.Connection] = None
    
    def _parse_uri(self, uri: str) -> Path:
        """Parse SQLite3 URI to file path"""
        if uri.startswith('sqlite3://'):
            path_str = uri.replace('sqlite3://', '')
            return Path(path_str)
        elif uri.startswith('sqlite://'):
            path_str = uri.replace('sqlite://', '')
            return Path(path_str)
        else:
            raise ValueError(f"Unsupported database URI format: {uri}")
    
    def connect(self) -> sqlite3.Connection:
        """Connect to test database"""
        if self.conn is None:
            # Ensure directory exists
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(str(self.db_path))
            self.conn.row_factory = sqlite3.Row
        return self.conn
    
    def create_schema(self) -> None:
        """Create database schema from test_schema.sql"""
        schema_file = Path(__file__).parent.parent / 'schema' / 'test_schema.sql'
        
        if not schema_file.exists():
            raise FileNotFoundError(f"Schema file not found: {schema_file}")
        
        conn = self.connect()
        with open(schema_file, 'r') as f:
            schema_sql = f.read()
        
        # Execute schema SQL
        conn.executescript(schema_sql)
        conn.commit()
    
    def load_test_data(self) -> None:
        """Load test data from test_data.sql"""
        data_file = Path(__file__).parent.parent / 'fixtures' / 'test_data.sql'
        
        if not data_file.exists():
            raise FileNotFoundError(f"Test data file not found: {data_file}")
        
        conn = self.connect()
        with open(data_file, 'r') as f:
            data_sql = f.read()
        
        # Execute data SQL
        conn.executescript(data_sql)
        conn.commit()
    
    def clear_data(self) -> None:
        """Clear all data from tables (keeps schema)"""
        conn = self.connect()
        conn.execute("DELETE FROM relationships")
        conn.execute("DELETE FROM attributes")
        conn.execute("DELETE FROM metrics")
        conn.execute("DELETE FROM entities")
        conn.commit()
    
    def drop_database(self) -> None:
        """Drop entire database (delete file)"""
        if self.conn:
            self.conn.close()
            self.conn = None
        
        if self.db_path.exists():
            os.remove(self.db_path)
    
    def initialize(self, clear_existing: bool = False) -> None:
        """
        Initialize test database (create schema and load data)
        
        Args:
            clear_existing: If True, drop and recreate database
        """
        if clear_existing:
            self.drop_database()
        
        # Create schema
        self.create_schema()
        
        # Load test data
        self.load_test_data()
    
    def verify(self) -> dict:
        """
        Verify database integrity
        
        Returns:
            Dictionary with verification results
        """
        conn = self.connect()
        
        results = {
            'entities_count': conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0],
            'metrics_count': conn.execute("SELECT COUNT(*) FROM metrics").fetchone()[0],
            'attributes_count': conn.execute("SELECT COUNT(*) FROM attributes").fetchone()[0],
            'relationships_count': conn.execute("SELECT COUNT(*) FROM relationships").fetchone()[0],
            'schema_valid': True
        }
        
        # Verify schema
        tables = ['entities', 'metrics', 'attributes', 'relationships']
        for table in tables:
            try:
                conn.execute(f"SELECT 1 FROM {table} LIMIT 1")
            except sqlite3.OperationalError:
                results['schema_valid'] = False
                break
        
        return results
    
    def close(self) -> None:
        """Close database connection"""
        if self.conn:
            self.conn.close()
            self.conn = None


if __name__ == '__main__':
    # Test database setup
    db = TestDatabase('sqlite3://./tests/test_db.sqlite')
    db.initialize(clear_existing=True)
    
    # Verify
    results = db.verify()
    print("Database verification:")
    print(f"  Entities: {results['entities_count']}")
    print(f"  Metrics: {results['metrics_count']}")
    print(f"  Attributes: {results['attributes_count']}")
    print(f"  Relationships: {results['relationships_count']}")
    print(f"  Schema valid: {results['schema_valid']}")
    
    db.close()
    print("\n✅ Test database initialized successfully")
