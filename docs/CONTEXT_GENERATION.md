# Context Generation Process - SQL Agent MCP Server

**Version:** 1.0RC9  
**Date:** December 20, 2025

---

## Overview

The SQL Agent MCP Server uses an intelligent context generation system that automatically builds comprehensive database understanding through LLM-enhanced analysis and multi-source metadata integration. This document describes the complete context generation process, including schema discovery, LLM-enhanced metadata processing, field analysis, and quality validation.

---

## Table of Contents

1. [Context Generation Architecture](#context-generation-architecture)
2. [Multi-Source Metadata Processing](#multi-source-metadata-processing)
3. [Context Building Process](#context-building-process)
4. [LLM-Enhanced Metadata Integration](#llm-enhanced-metadata-integration)
5. [Field Analysis](#field-analysis)
6. [Auto-Enrichment Loop](#auto-enrichment-loop)
7. [Quality Validation](#quality-validation)
8. [Caching and Persistence](#caching-and-persistence)
9. [Configuration](#configuration)

---

## Context Generation Architecture

### Components

```
┌─────────────────────────────────────────────────────────────┐
│                    ContextBuilder                            │
│  - Schema Discovery                                          │
│  - Multi-Source Metadata Integration                         │
│  - LLM Enhancement Orchestration                            │
│  - Field Analysis Management                                 │
│  - Quality Validation                                        │
│  - Auto-Enrichment Loop                                      │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│          LLM-Enhanced Metadata Processor                    │
│  - Unstructured Text Parsing                                 │
│  - Key Field Mapping Extraction                              │
│  - Business Logic Rule Discovery                            │
│  - Relationship Intelligence                                 │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                  ContextEnhancer                             │
│  - LLM Prompt Construction                                   │
│  - Multi-Source Description Generation                       │
│  - Keywords & Trigger Words Generation                       │
│  - Field Descriptions                                        │
│  - Relationships Discovery                                   │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                      LLM Client                              │
│  - Model: qwen3:14b (configurable)                          │
│  - Base URL: https://llm.example.com                     │
│  - Timeout: 360 seconds (configurable)                      │
└─────────────────────────────────────────────────────────────┘
```

---

## Multi-Source Metadata Processing

### **Section Identifier:** MSMP (Multi-Source Metadata Processing)

### Phase 1: Metadata Source Integration

**Location:** `src/database/context_builder.py` - `_load_metadata_from_sources()` method

#### Primary Sources:
1. **Unstructured Text Files**
   - `private/metadata.md` - Database overview and thematic descriptions
   - LLM response files with rich table descriptions
   - Documentation files with domain-specific information

2. **Structured Database Metadata**
   - `metadata` table with 47 entries containing technical details
   - Field mappings, source information, and business logic rules

3. **LLM-Generated Metadata**
   - Enhanced descriptions from previous LLM processing
   - Relationship mappings and query optimisation hints

#### LLM-Powered Text Processing:
```python
def _process_unstructured_metadata(self, text_sources: List[str]) -> Dict[str, Any]:
    """
    Process unstructured metadata using LLM to extract table-specific information
    """
    prompt = f"""
    Analyze the following metadata sources and extract table-specific information:
    
    TEXT SOURCES:
    {chr(10).join(text_sources)}
    
    Extract for each table:
    - Comprehensive description (≥400 characters)
    - Key field mappings (index fields, semantic relationships)
    - Business logic rules for query optimisation
    - Relationship hints for join operations
    - Domain-specific terminology
    
    Return structured JSON with table names as keys.
    """
    
    llm_response = self.llm_client.generate(prompt)
    return self._parse_llm_metadata_response(llm_response)
```

---

## Context Building Process

### Phase 1: Initial Discovery

**Location:** `src/database/context_builder.py` - `build_context()` method

1. **Schema Discovery**
   - Query database for all tables (respecting `INCLUDE_TABLES` and `EXCLUDE_TABLES`)
   - For each table:
     - Extract column names, types, constraints
     - Identify primary keys, foreign keys
     - Get sample data (first 5-10 rows)

2. **Multi-Source Metadata Integration**
   - Load unstructured metadata from text files
   - Process through LLM for table-specific extraction
   - Load structured metadata from database table
   - Merge all sources through intelligent mapping

3. **Basic Context Creation**
   - Create initial context structure
   - Populate with schema information
   - Add LLM-enhanced metadata from all sources

### Context Structure

The generated context is stored in `cache/context.json` with the following structure:

```json
{
  "database": {
    "description": "Overall database description",
    "keywords": ["keyword1", "keyword2"],
    "themes": ["theme1", "theme2"],
    "use_cases": ["use case 1", "use case 2"]
  },
  "tables": [
    {
      "name": "table_name",
      "description": "Comprehensive table description (≥200 chars for quality)",
      "keywords": ["keyword1", "keyword2", ...],  // ≥20 for quality
      "trigger_words": ["phrase1", "phrase2", ...],  // ≥20 for quality
      "field_descriptions": {
        "column_name": "Field description"
      },
      "field_names_readable": {
        "column_name": "Human Readable Name"
      },
      "field_translations": {
        "column_name": "Plain English description"
      },
      "relationships": ["Relationship description"],
      "sample_data": [...],
      "llm_enhanced": true,
      "analyzed_at": "2025-11-13T10:04:06.636131"
    }
  ],
  "table_count": 3,
  "context_created": "2025-11-13T10:04:06.636131",
  "timestamp": "2025-11-13T10:04:06.636131"
}
```

---

## Context Building Process

### Phase 1: Initial Discovery

**Location:** `src/database/context_builder.py` - `build_context()` method

1. **Schema Discovery**
   - Query database for all tables (respecting `INCLUDE_TABLES` and `EXCLUDE_TABLES`)
   - For each table:
     - Extract column names, types, constraints
     - Identify primary keys, foreign keys
     - Get sample data (first 5-10 rows)

2. **Metadata Integration**
   - Load metadata from `metadata` table (if exists)
   - Match metadata entries to tables by name
   - Extract pre-existing descriptions, keywords, trigger_words

3. **Basic Context Creation**
   - Create initial context structure
   - Populate with schema information
   - Add metadata if available

### Phase 2: LLM Enhancement

**Location:** `src/context/context_enhancer.py` - `enhance_table_context()` method

For each table, the system:

1. **Checks Quality Thresholds**
   - If metadata exists and meets quality bars (desc≥400, keywords≥15, triggers≥15), use metadata
   - Otherwise, proceed with LLM enhancement

2. **Builds Enhancement Prompt**
   - Table name and schema
   - Sample data (first 5 rows)
   - General database description
   - Metadata text (if available)

3. **Calls LLM**
   - Model: `qwen3:14b` (configurable)
   - Temperature: `0.1` (low for consistency)
   - Timeout: `360 seconds` (configurable)
   - Prompt size: ~2000-5000 characters

4. **Parses LLM Response**
   - Extracts JSON response
   - Validates structure
   - Merges with existing metadata (prefer longer descriptions, union keywords/triggers)

### Phase 3: Field Analysis

**Location:** `src/database/context_builder.py` - `_analyze_fields()` method

For each field in each table:

1. **Data Sampling**
   - Get distinct values (LIMIT 10)
   - Calculate statistics (COUNT, MIN, MAX)
   - Identify NULL patterns

2. **LLM Field Analysis**
   - Analyze field name, type, sample values
   - Determine if zero values represent missing data
   - Identify gaps and data quality issues
   - Generate field description

3. **Metadata Extraction**
   - Check metadata table for field-level descriptions
   - Merge with LLM-generated descriptions

### Phase 4: Quality Validation

**Location:** `src/database/context_builder.py` - Auto-enrichment loop

After initial build, the system:

1. **Checks Quality Thresholds**
   - Description: ≥200 characters (quality), ≥50 (minimum)
   - Keywords: ≥20 items (quality), ≥5 (minimum)
   - Trigger words: ≥20 items (quality), ≥5 (minimum)

2. **Auto-Enrichment Loop**
   - Identifies tables below quality thresholds
   - Rebuilds each table (max 2 passes)
   - Stops when all tables meet thresholds or max passes reached

---

## LLM Enhancement

### Enhancement Prompt Structure

The LLM enhancement prompt (`_build_table_enhancement_prompt()`) includes:

```
You are a database documentation expert. Generate comprehensive context for a database table.

GENERAL DATABASE CONTEXT:
{general_description}

TABLE NAME: {table_name}

SCHEMA:
{json_schema}

METADATA:
{metadata_text}

SAMPLE DATA (first {n} rows):
{sample_data}

Generate a JSON response with:
- description: Rich description (~750 chars)
- keywords: 20-30 keywords (single words AND multi-word phrases)
- trigger_words: 20-30 natural language phrases
- field_descriptions: Description for each column
- field_names_readable: Human-readable names
- field_translations: Plain English descriptions
- relationships: How this table relates to others
- additional: Any other relevant context
```

### Keywords Generation Rules

**CRITICAL RULES:**
1. Keywords MUST reflect the table's PRIMARY purpose, not component fields
2. If a column is just a COMPONENT/FACTOR, DO NOT add it as keyword
3. NEVER add keywords that match OTHER table names
4. MUST be UNAMBIGUOUS - if another table covers similar topics, make keywords specific
5. Support multi-word phrases: Users ask "air pollution" not just "air" or "pollution"
6. Include 20-30 keywords minimum, 20-30 trigger_words minimum
7. Include variations: singular/plural, acronyms, common misspellings
8. Based on ACTUAL SAMPLE DATA: Check year ranges, countries, metrics

### Trigger Words Generation

**Purpose:** Natural language phrases users would say when querying this table

**Requirements:**
- Multi-word phrases (NOT single words)
- Natural language patterns (e.g., "how happy are people", "life expectancy")
- Minimum 20 phrases for quality
- Generated via:
  1. LLM enhancement (primary)
  2. Fallback: keyword + description word combinations
  3. Fallback: "find {keyword}" patterns

**Bug Fix (2025-11-13):**
- Previous issue: `_derive_terms()` generated single words, which were filtered out
- Solution: Modified fallback to generate multi-word phrases

---

## Field Analysis

### Field Analysis Process

For each field in each table:

1. **Data Sampling**
   ```sql
   SELECT DISTINCT `column_name` AS v 
   FROM `table_name` 
   WHERE `column_name` IS NOT NULL 
   LIMIT 10
   ```

2. **Statistics Calculation**
   ```sql
   SELECT 
     COUNT(DISTINCT `column_name`) AS cnt,
     MIN(`column_name`) AS min,
     MAX(`column_name`) AS max
   FROM `table_name`
   ```

3. **LLM Analysis**
   - Field name analysis
   - Data type interpretation
   - Sample value analysis
   - Zero/NULL pattern detection
   - Gap identification

4. **Result Storage**
   - `has_gaps`: "none", "zero", "null", or "both"
   - `zero_as_missing`: Boolean
   - Field description

### Field Analysis Configuration

- **Enabled:** `CLOUD_DOG__CONTEXT__FIELD_ANALYSIS__ENABLED` (default: true)
- **Max Records:** `CLOUD_DOG__CONTEXT__FIELD_ANALYSIS__MAX_RECORDS` (default: 1000)
- **Timeout per Field:** `CLOUD_DOG__CONTEXT__FIELD_ANALYSIS__TIMEOUT_PER_FIELD` (default: 60s)
- **Max Fields:** `CLOUD_DOG__CONTEXT__FIELD_ANALYSIS__MAX_FIELDS` (default: 500)

---

## Auto-Enrichment Loop

### Purpose

Ensures all tables meet quality thresholds before completing context build.

### Process

1. **Initial Build**
   - Build context for all tables
   - Check quality thresholds

2. **Identify Candidates**
   - Tables with desc < 200 chars OR keywords < 20 OR triggers < 20

3. **Rebuild Loop**
   - For each candidate table:
     - Rebuild context (full LLM enhancement + field analysis)
     - Check thresholds again
   - Maximum 2 passes

4. **Completion**
   - Stop when all tables meet thresholds OR max passes reached
   - Regenerate `system_context.md`

### Configuration

- **Max Passes:** Hardcoded to 2 (in `build_context()`)
- **Quality Thresholds:**
  - Description: ≥200 characters
  - Keywords: ≥20 items
  - Trigger words: ≥20 items

---

## Quality Validation

### Validation Levels

1. **Minimum Requirements** (must pass for context to be valid):
   - Description: ≥50 characters
   - Keywords: ≥5 items
   - Trigger words: ≥5 items

2. **Quality Thresholds** (auto-enrichment targets):
   - Description: ≥200 characters
   - Keywords: ≥20 items
   - Trigger words: ≥20 items

### Validation Process

**Location:** `src/database/context_builder.py` - `_validate_context()` method

1. **Structure Validation**
   - Check for required fields (database, tables)
   - Verify table structure

2. **Content Validation**
   - Check each table meets minimum requirements
   - Count quality issues (warnings)
   - Count errors (failures)

3. **Reporting**
   - Log validation summary
   - Return status (PASSED/FAILED)
   - Include error/warning counts

---

## Caching and Persistence

### Cache Location

- **Context:** `cache/context.json`
- **System Context:** `cache/system_context.md`

### Cache TTL

- **Default:** 2,592,000 seconds (30 days)
- **Configurable:** `CLOUD_DOG__CONTEXT__TTL`

### Cache Invalidation

Cache is invalidated when:
- TTL expires
- Database schema changes
- Manual rebuild requested
- Context structure is invalid

### Cache Loading

On server startup:
1. Check if cache exists
2. Validate TTL
3. Validate structure
4. Load if valid, rebuild if invalid

---

## Configuration

### Key Parameters

| Parameter | Environment Variable | Default | Description |
|-----------|---------------------|---------|-------------|
| `context.ttl` | `CLOUD_DOG__CONTEXT__TTL` | 2592000 | Cache TTL in seconds |
| `context.enhancement.temperature` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__TEMPERATURE` | 0.1 | LLM temperature |
| `context.enhancement.llm_timeout` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_TIMEOUT` | 360 | LLM timeout in seconds |
| `context.field_analysis.enabled` | `CLOUD_DOG__CONTEXT__FIELD_ANALYSIS__ENABLED` | true | Enable field analysis |
| `db.include_tables` | `CLOUD_DOG__DB__INCLUDE_TABLES` | null | Comma-separated table names |
| `db.exclude_tables` | `CLOUD_DOG__DB__EXCLUDE_TABLES` | null | Comma-separated table names |

### Example Configuration

```bash
# Context TTL (30 days)
export CLOUD_DOG__CONTEXT__TTL=2592000

# LLM Enhancement
export CLOUD_DOG__CONTEXT__ENHANCEMENT__TEMPERATURE=0.1
export CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_TIMEOUT=360

# Field Analysis
export CLOUD_DOG__CONTEXT__FIELD_ANALYSIS__ENABLED=true
export CLOUD_DOG__CONTEXT__FIELD_ANALYSIS__MAX_RECORDS=1000
export CLOUD_DOG__CONTEXT__FIELD_ANALYSIS__TIMEOUT_PER_FIELD=60

# Table Filtering
export CLOUD_DOG__DB__EXCLUDE_TABLES=metadata
export CLOUD_DOG__DB__INCLUDE_TABLES=wb_findex_database,corruption_perceptions_index
```

---

## Logging

### Enhanced Logging (2025-11-13)

All context building operations now include detailed logging:

- **Auto-enrichment rebuild:** Shows current vs target values
- **Rebuilding context:** `[TABLE:name]` prefix and process description
- **LLM calls:** `[TABLE:name]`, prompt size, schema/row counts, prompt preview
- **Cache operations:** DEBUG level with table count
- **Metadata loading:** DEBUG level with `[METADATA]` prefix

### Example Log Entries

```
[TABLE:wb_findex_database] Rebuilding context - starting full rebuild (LLM enhancement + field analysis)
[TABLE:wb_findex_database] Initializing ContextEnhancer for LLM-based table enhancement
[TABLE:wb_findex_database] Calling LLM for table enhancement (schema: 32 columns, sample: 5 rows, prompt: 1234 chars)
[TABLE:wb_findex_database] Calling LLM: model=qwen3:14b, num_ctx=32768, num_predict=16384, prompt_size=1234 chars
```

---

## Troubleshooting

### Common Issues

1. **Context not building**
   - Check LLM connectivity
   - Verify database connection
   - Check logs for errors

2. **Quality thresholds not met**
   - Auto-enrichment loop will attempt to fix
   - Check LLM response quality
   - Verify prompt is being used correctly

3. **Trigger words missing**
   - Check fallback logic is generating multi-word phrases
   - Verify LLM is generating trigger_words in response
   - Check validation is not filtering them out

4. **Cache not loading**
   - Check TTL has not expired
   - Verify cache file structure
   - Check file permissions

---

## Related Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) - System architecture overview
- [PARAMETERS.md](PARAMETERS.md) - Configuration parameters
- [PROMPTS.md](PROMPTS.md) - Prompt documentation
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) - API endpoints

---

**Last Updated:** November 13, 2025

