-- Generic Test Database Schema for LLM Testing Framework
-- Purpose: Dataset-agnostic schema for testing LLM capabilities
-- Tables: entities, metrics, attributes, relationships

-- Entities Table
CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    type TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Metrics Table
CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id INTEGER NOT NULL,
    metric_name TEXT NOT NULL,
    metric_value REAL,
    year INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (entity_id) REFERENCES entities(id)
);

-- Attributes Table
CREATE TABLE IF NOT EXISTS attributes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id INTEGER NOT NULL,
    attribute_name TEXT NOT NULL,
    attribute_value TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (entity_id) REFERENCES entities(id)
);

-- Relationships Table
CREATE TABLE IF NOT EXISTS relationships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id_1 INTEGER NOT NULL,
    entity_id_2 INTEGER NOT NULL,
    relationship_type TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (entity_id_1) REFERENCES entities(id),
    FOREIGN KEY (entity_id_2) REFERENCES entities(id)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_metrics_entity_id ON metrics(entity_id);
CREATE INDEX IF NOT EXISTS idx_metrics_metric_name ON metrics(metric_name);
CREATE INDEX IF NOT EXISTS idx_metrics_year ON metrics(year);
CREATE INDEX IF NOT EXISTS idx_attributes_entity_id ON attributes(entity_id);
CREATE INDEX IF NOT EXISTS idx_attributes_attribute_name ON attributes(attribute_name);
CREATE INDEX IF NOT EXISTS idx_relationships_entity_1 ON relationships(entity_id_1);
CREATE INDEX IF NOT EXISTS idx_relationships_entity_2 ON relationships(entity_id_2);

