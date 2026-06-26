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
Enhanced Test Database Builder for Schema Complexity Scaling
Creates SQLite3 test databases with progressively larger schemas
"""

import sqlite3
import os
from pathlib import Path
from typing import Optional, List, Dict, Any
import random
import string


class EnhancedTestDatabase:
    """Manages enhanced test database creation with scalable schemas"""
    
    def __init__(self, db_uri: str):
        """
        Initialize enhanced test database
        
        Args:
            db_uri: Database URI (e.g., 'sqlite3://./tests/test_db_enhanced.sqlite')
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
    
    def create_scaled_schema(self, num_tables: int) -> None:
        """
        Create database schema with specified number of tables
        
        Args:
            num_tables: Number of tables to create (8, 12, 15, 24, 48, 64, 72, 96)
        """
        # Close existing connection if any
        if self.conn:
            try:
                self.conn.close()
            except:
                pass
            self.conn = None
        
        # Remove existing database file if it exists to ensure clean start
        if self.db_path.exists():
            try:
                os.remove(self.db_path)
            except Exception:
                # If file is locked, try to close connections first
                pass
        
        # Create fresh connection
        conn = self.connect()
        
        # Clear existing schema (skip system tables)
        conn.execute("PRAGMA foreign_keys = OFF")
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
        for table in tables:
            try:
                conn.execute(f"DROP TABLE IF EXISTS {table[0]}")
            except sqlite3.OperationalError as e:
                # Skip tables that can't be dropped (like sqlite_sequence)
                if 'may not be dropped' not in str(e):
                    raise
        conn.commit()
        conn.execute("PRAGMA foreign_keys = ON")
        
        # Create base tables (entities, metrics, attributes, relationships)
        # Check if base tables already exist before creating
        existing_tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()]
        base_table_names = ['entities', 'metrics', 'attributes', 'relationships']
        
        if not any(t in existing_tables for t in base_table_names):
            self._create_base_tables(conn)
        
        # Create additional tables based on num_tables
        if num_tables > 4:
            self._create_additional_tables(conn, num_tables - 4)
        
        # Create relationships between tables
        self._create_relationships(conn, num_tables)
        
        # Populate with test data
        self._populate_test_data(conn, num_tables)
        
        conn.commit()
    
    def _create_base_tables(self, conn: sqlite3.Connection) -> None:
        """Create base 4 tables (entities, metrics, attributes, relationships)"""
        # Entities table
        conn.execute("""
            CREATE TABLE entities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                type TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Metrics table
        conn.execute("""
            CREATE TABLE metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_id INTEGER NOT NULL,
                metric_name TEXT NOT NULL,
                metric_value REAL,
                recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (entity_id) REFERENCES entities(id)
            )
        """)
        
        # Attributes table
        conn.execute("""
            CREATE TABLE attributes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_id INTEGER NOT NULL,
                attribute_name TEXT NOT NULL,
                attribute_value TEXT,
                FOREIGN KEY (entity_id) REFERENCES entities(id)
            )
        """)
        
        # Relationships table
        conn.execute("""
            CREATE TABLE relationships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity1_id INTEGER NOT NULL,
                entity2_id INTEGER NOT NULL,
                relationship_type TEXT,
                FOREIGN KEY (entity1_id) REFERENCES entities(id),
                FOREIGN KEY (entity2_id) REFERENCES entities(id)
            )
        """)
    
    def _create_additional_tables(self, conn: sqlite3.Connection, num_additional: int) -> None:
        """Create additional tables beyond base 4"""
        # Base tables that already exist: entities, metrics, attributes, relationships
        # Don't include 'metrics' in additional tables
        table_categories = [
            'countries', 'regions', 'indicators', 'scores', 'ratings',
            'indices', 'measures', 'factors', 'dimensions',
            'data', 'records', 'entries', 'items', 'objects',
            'metrics_data', 'statistics', 'analytics', 'reports', 'summaries'
        ]
        
        # Get existing table names to avoid duplicates
        existing_tables = {row[0].lower() for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()}
        
        for i in range(num_additional):
            category = table_categories[i % len(table_categories)]
            table_name = f"{category}_{i // len(table_categories) + 1}" if i >= len(table_categories) else category
            
            # Skip if table already exists
            if table_name.lower() in existing_tables:
                # Try with a suffix
                suffix = 2
                while f"{table_name}_{suffix}".lower() in existing_tables:
                    suffix += 1
                table_name = f"{table_name}_{suffix}"
            
            existing_tables.add(table_name.lower())
            
            # Create table with varied schema
            columns = self._generate_table_columns(i)
            column_defs = ', '.join([f"{col} {typ}" for col, typ in columns.items()])
            
            # Quote table name to handle reserved keywords
            conn.execute(f"""
                CREATE TABLE "{table_name}" (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    {column_defs},
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
    
    def _generate_table_columns(self, table_index: int) -> Dict[str, str]:
        """Generate column definitions for a table"""
        base_columns = {
            'name': 'TEXT NOT NULL',
            'code': 'TEXT',
            'value': 'REAL',
            'score': 'REAL',
            'rank': 'INTEGER',
            'year': 'INTEGER',
            'country_id': 'INTEGER',
            'region_id': 'INTEGER',
            'category': 'TEXT',
            'status': 'TEXT',
            'description': 'TEXT'
        }
        
        # Select 4-8 columns per table
        num_cols = random.randint(4, 8)
        selected_cols = random.sample(list(base_columns.items()), min(num_cols, len(base_columns)))
        return dict(selected_cols)
    
    def _create_relationships(self, conn: sqlite3.Connection, num_tables: int) -> None:
        """Create foreign key relationships between tables"""
        # Get all table names
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
        table_names = [t[0] for t in tables]
        
        # Create some relationships (not all tables need relationships)
        for i, table in enumerate(table_names[4:], 4):  # Skip base 4 tables
            if i < len(table_names):
                # Some tables reference entities
                if random.random() > 0.5:
                    try:
                        conn.execute(f"""
                            ALTER TABLE {table} ADD COLUMN entity_id INTEGER
                        """)
                        conn.execute(f"""
                            CREATE INDEX idx_{table}_entity_id ON {table}(entity_id)
                        """)
                    except sqlite3.OperationalError:
                        pass  # Column might already exist
    
    def _populate_test_data(self, conn: sqlite3.Connection, num_tables: int) -> None:
        """Populate tables with test data"""
        # Populate entities
        for i in range(10):
            conn.execute("""
                INSERT INTO entities (name, type) VALUES (?, ?)
            """, (f"Entity{i+1}", f"Type{(i % 3) + 1}"))
        
        # Populate metrics
        for i in range(40):
            conn.execute("""
                INSERT INTO metrics (entity_id, metric_name, metric_value)
                VALUES (?, ?, ?)
            """, ((i % 10) + 1, f"metric{(i % 5) + 1}", random.uniform(0, 100)))
        
        # Populate attributes
        for i in range(20):
            conn.execute("""
                INSERT INTO attributes (entity_id, attribute_name, attribute_value)
                VALUES (?, ?, ?)
            """, ((i % 10) + 1, f"attr{(i % 4) + 1}", f"value{i+1}"))
        
        # Populate relationships
        for i in range(11):
            conn.execute("""
                INSERT INTO relationships (entity1_id, entity2_id, relationship_type)
                VALUES (?, ?, ?)
            """, ((i % 10) + 1, ((i + 1) % 10) + 1, f"rel{(i % 3) + 1}"))
        
        # Populate additional tables
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
        for table in tables[4:]:  # Skip base 4 tables
            table_name = table[0]
            # Insert 5-15 rows per table
            num_rows = random.randint(5, 15)
            columns = [col[1] for col in conn.execute(f"PRAGMA table_info({table_name})").fetchall() if col[1] != 'id' and col[1] != 'created_at']
            
            for row in range(num_rows):
                values = []
                placeholders = []
                for col in columns:
                    if 'id' in col.lower():
                        values.append(random.randint(1, 10))
                    elif 'name' in col.lower() or 'code' in col.lower():
                        values.append(f"{table_name}_{row+1}")
                    elif 'value' in col.lower() or 'score' in col.lower():
                        values.append(random.uniform(0, 100))
                    elif 'rank' in col.lower():
                        values.append(random.randint(1, 100))
                    elif 'year' in col.lower():
                        values.append(random.randint(2020, 2024))
                    elif 'category' in col.lower() or 'status' in col.lower() or 'type' in col.lower():
                        values.append(random.choice(['A', 'B', 'C', 'Active', 'Inactive']))
                    else:
                        values.append(f"value_{row+1}")
                    placeholders.append('?')
                
                if columns:
                    conn.execute(f"""
                        INSERT INTO "{table_name}" ({', '.join(columns)})
                        VALUES ({', '.join(placeholders)})
                    """, values)
    
    def get_table_count(self) -> int:
        """Get number of tables in database"""
        conn = self.connect()
        result = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchone()
        return result[0] if result else 0
    
    def verify(self) -> Dict[str, Any]:
        """
        Verify database integrity
        
        Returns:
            Dictionary with verification results
        """
        conn = self.connect()
        
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
        table_names = [t[0] for t in tables]
        
        results = {
            'table_count': len(table_names),
            'tables': table_names,
            'schema_valid': True,
            'table_row_counts': {}
        }
        
        # Verify each table
        for table in table_names:
            try:
                count = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                results['table_row_counts'][table] = count
            except sqlite3.OperationalError as e:
                results['schema_valid'] = False
                results['error'] = str(e)
                break
        
        return results
    
    def drop_database(self) -> None:
        """Drop entire database (delete file)"""
        if self.conn:
            self.conn.close()
            self.conn = None
        
        if self.db_path.exists():
            os.remove(self.db_path)
    
    def close(self) -> None:
        """Close database connection"""
        if self.conn:
            self.conn.close()
            self.conn = None


if __name__ == '__main__':
    # Test database creation
    for num_tables in [8, 12, 15]:
        db = EnhancedTestDatabase(f'sqlite3://./tests/test_db_{num_tables}.sqlite')
        db.create_scaled_schema(num_tables)
        
        # Verify
        results = db.verify()
        print(f"\n{num_tables} tables database:")
        print(f"  Tables: {results['table_count']}")
        print(f"  Schema valid: {results['schema_valid']}")
        print(f"  Sample tables: {results['tables'][:5]}")
        
        db.close()
