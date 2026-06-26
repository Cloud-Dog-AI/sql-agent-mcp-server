# JSON-Enhanced Query Process - SQL Agent MCP Server

**Version:** 1.0RC8  
**Date:** November 13, 2025

---

## Overview

The SQL Agent MCP Server uses a JSON-structured query flow that enforces deterministic tool calling and structured responses. This document describes the complete query process, including discovery, tool execution, SQL generation, and how tools support the LLM in answering questions.

---

## Table of Contents

1. [Query Flow Architecture](#query-flow-architecture)
2. [Phase 1: Discovery](#phase-1-discovery)
3. [Phase 2: Tool Execution](#phase-2-tool-execution)
4. [Phase 3: SQL Generation](#phase-3-sql-generation)
5. [Tools and Their Roles](#tools-and-their-roles)
6. [Prompts Used](#prompts-used)
7. [Error Handling](#error-handling)
8. [Configuration](#configuration)

---

## Query Flow Architecture

### High-Level Flow

```
┌─────────────────────────────────────────────────────────────┐
│                    User Question                            │
│         "Which countries have corruption index above 70?"   │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│              Phase 1: Discovery                             │
│  - Extract concepts from question                           │
│  - Generate tool calls (search_keywords, field_details)      │
│  - Return JSON with tool_calls array                        │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│            Phase 2: Tool Execution                          │
│  - Execute search_keywords("corruption")                    │
│  - Execute search_keywords("countries")                     │
│  - Execute field_details("corruption_perceptions_index")   │
│  - Collect tool results                                     │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│          Phase 3: SQL Generation                            │
│  - LLM receives question + tool results                    │
│  - Generates SQL query                                      │
│  - Returns JSON with sql_query, thinking, explanation      │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│              SQL Execution                                  │
│  - Execute query against database                           │
│  - Return results                                           │
└─────────────────────────────────────────────────────────────┘
```

### Query Flow Modes

The system supports two query flow modes:

1. **Direct Mode** (`direct`)
   - Single-phase (Discovery + SQL Generation in one step)
   - Faster (~60-90 seconds)
   - Less deterministic tool calling

2. **JSON-Structured Mode** (`json-structured`) - **DEFAULT**
   - Three-phase process (Discovery → Tool Execution → SQL Generation)
   - Slower (~120-180 seconds)
   - 100% deterministic tool calling
   - Structured JSON responses

**Configuration:**
```bash
export CLOUD_DOG__LLM__QUERY_FLOW_MODE=json-structured
```

---

## Phase 1: Discovery

### Purpose

Extract concepts from the user question and generate tool calls to discover relevant tables and columns.

### Process

**Location:** `src/agent/sql_agent.py` - `query_json_structured()` method

1. **Prompt Construction**
   - Load `json_discovery_prompt.txt` or use inline prompt
   - Insert user question
   - Include tool descriptions

2. **LLM Call**
   - Model: `qwen3:14b` (configurable)
   - Temperature: `0.1` (low for consistency)
   - Timeout: `360 seconds` (configurable)
   - Request: JSON response with `tool_calls` array

3. **Response Parsing**
   - Extract JSON from LLM response
   - Validate structure
   - Extract `tool_calls` array
   - Extract `concepts` array (for logging)

### Discovery Prompt

**File:** `prompts/json_discovery_prompt.txt` or inline in `defaults.yaml`

**Structure:**
```
Respond with exactly one JSON object following this schema:

SCHEMA:
{
  "decision": "tool_call",
  "concepts": ["word1", "word2"],
  "tool_calls": [
    {"function": "search_keywords", "params": {"search_term": "word1"}},
    {"function": "field_details", "params": {"table": "table_name"}}
  ]
}

TASK:
Extract single-word concepts from the user question.
Create one search_keywords call for each concept.
If question is unclear, use decision="cannot_answer" with empty tool_calls array.

USER QUESTION:
{question}
```

### Example Discovery Response

**Input:** "Which countries have corruption index above 70?"

**Output:**
```json
{
  "decision": "tool_call",
  "concepts": ["corruption", "countries", "index"],
  "tool_calls": [
    {"function": "search_keywords", "params": {"search_term": "corruption"}},
    {"function": "search_keywords", "params": {"search_term": "countries"}},
    {"function": "search_keywords", "params": {"search_term": "index"}}
  ]
}
```

### Tool Calls Generated

The discovery phase typically generates:

1. **search_keywords** calls
   - One per concept extracted from question
   - Used to find relevant tables

2. **field_details** calls (optional)
   - Generated if LLM identifies specific tables
   - Used to get detailed column information

---

## Phase 2: Tool Execution

### Purpose

Execute the tool calls generated in Phase 1 to gather database context.

### Process

**Location:** `src/agent/sql_agent.py` - `query_json_structured()` method

1. **Tool Call Parsing**
   - Extract function name and parameters
   - Validate tool exists
   - Map to tool implementation

2. **Tool Execution**
   - Execute each tool call
   - Collect results
   - Handle errors gracefully

3. **Result Aggregation**
   - Combine all tool results
   - Format for Phase 3 prompt

### Tools Available

#### 1. search_keywords

**Purpose:** Search for tables matching keywords

**Implementation:** `src/tools/structured_context.py` - `search_keywords()` method

**Process:**
1. Load context from `cache/context.json`
2. Search keywords and trigger_words for matches
3. Calculate relevance scores
4. Return top matches with scores

**Parameters:**
- `search_term`: Keyword to search for

**Returns:**
```json
{
  "matches": [
    {
      "table": "corruption_perceptions_index",
      "relevance_score": 25.5,
      "matched_keywords": ["corruption", "index"],
      "matched_trigger_words": ["corruption index"]
    }
  ]
}
```

**How It Supports LLM:**
- Identifies relevant tables based on user question
- Provides relevance scores for ranking
- Shows which keywords/trigger_words matched

#### 2. field_details

**Purpose:** Get detailed information about a table's columns

**Implementation:** `src/tools/structured_context.py` - `field_details()` method

**Process:**
1. Load context from `cache/context.json`
2. Find table in context
3. Extract column information
4. Return field descriptions, types, sample values

**Parameters:**
- `table`: Table name

**Returns:**
```json
{
  "table": "corruption_perceptions_index",
  "columns": [
    {
      "name": "iso_code",
      "type": "VARCHAR(3)",
      "description": "ISO 3166-1 alpha-3 country code",
      "readable_name": "ISO Code"
    },
    {
      "name": "corruption_perception_index",
      "type": "DECIMAL(5,2)",
      "description": "Corruption Perception Index score (0-100)",
      "readable_name": "Corruption Perception Index"
    }
  ]
}
```

**How It Supports LLM:**
- Provides exact column names (prevents hallucination)
- Shows data types (helps with SQL generation)
- Includes descriptions (helps understand data meaning)
- Provides readable names (helps with user-friendly answers)

#### 3. query_database_context (Legacy)

**Purpose:** General database context search (used in direct mode)

**Implementation:** `src/tools/structured_context.py` - `query_database_context()` method

**Returns:** Full context for matching tables

---

## Phase 3: SQL Generation

### Purpose

Generate SQL query using the discovered context from Phase 2.

### Process

**Location:** `src/agent/sql_agent.py` - `query_json_structured()` method

1. **Prompt Construction**
   - Load `json_sql_generation_prompt.txt` or use inline prompt
   - Insert user question
   - Insert tool results from Phase 2
   - Include system context (`system_context.md`)

2. **LLM Call**
   - Model: `qwen3:14b` (configurable)
   - Temperature: `0.1` (low for consistency)
   - Timeout: `360 seconds` (configurable)
   - Request: JSON response with `sql_query`

3. **Response Parsing**
   - Extract JSON from LLM response
   - Validate structure
   - Extract `sql_query`
   - Extract `thinking` and `explanation`

### SQL Generation Prompt

**File:** `prompts/json_sql_generation_prompt.txt` or inline in `defaults.yaml`

**Key Sections:**

1. **Response Schema**
   ```json
   {
     "thinking": "Analysis of the question and available data",
     "sql_query": "SELECT ... FROM ... WHERE ...",
     "explanation": "What this query does",
     "confidence": 0.95
   }
   ```

2. **Critical Rules**
   - Use JOIN for multi-table queries (not multiple statements)
   - Apply temporal filtering (MAX(year) subqueries)
   - Handle zeros/NULLs correctly
   - Use proper SQL syntax for UNION ALL

3. **Tool Results**
   - Tables found via search_keywords
   - Column details from field_details
   - System context for additional information

### Example SQL Generation Response

**Input:**
- Question: "Which countries have corruption index above 70?"
- Tool Results: `corruption_perceptions_index` table found, columns identified

**Output:**
```json
{
  "thinking": "The user wants countries with corruption index above 70. I found the corruption_perceptions_index table with columns iso_code and corruption_perception_index. I need to filter for corruption_perception_index > 70 and return the iso_code.",
  "sql_query": "SELECT iso_code, corruption_perception_index FROM corruption_perceptions_index WHERE corruption_perception_index > 70 ORDER BY corruption_perception_index DESC",
  "explanation": "This query returns all countries with a corruption perception index above 70, ordered by index value descending.",
  "confidence": 0.95
}
```

### Critical SQL Rules

The prompt includes explicit rules for:

1. **Temporal Filtering**
   - Use `WHERE year = (SELECT MAX(year) FROM table)` for latest data
   - Apply to each table in JOIN queries

2. **Zero/NULL Handling**
   - Check field analysis results (`zero_as_missing`, `has_gaps`)
   - Exclude zeros if they represent missing data
   - Use `IS NOT NULL` appropriately

3. **UNION ALL Syntax**
   - Do NOT use WHERE clause after derived table
   - Apply filters directly in each SELECT
   - Use CTEs if filtering subqueries needed

4. **JOIN Syntax**
   - Use JOIN for multi-table queries
   - Do NOT use multiple SELECT statements
   - Specify join conditions explicitly

---

## Tools and Their Roles

### How Tools Support the LLM

#### 1. Prevents Hallucination

**Problem:** LLMs may invent table/column names that don't exist

**Solution:** Tools provide exact table and column names from the database

**Example:**
- Without tools: LLM might generate `SELECT * FROM corruption_data`
- With tools: LLM uses exact name `corruption_perceptions_index`

#### 2. Provides Context

**Problem:** LLMs need to understand what data is available

**Solution:** Tools provide:
- Table descriptions
- Column descriptions
- Sample values
- Data types
- Relationships

**Example:**
- `field_details` tells LLM that `corruption_perception_index` is a DECIMAL(5,2) with range 0-100

#### 3. Enables Discovery

**Problem:** LLMs need to find relevant tables from natural language

**Solution:** `search_keywords` matches user question terms to table keywords/trigger_words

**Example:**
- User asks: "corruption index"
- Tool finds: `corruption_perceptions_index` (matched keyword "corruption", trigger_word "corruption index")

#### 4. Ensures Accuracy

**Problem:** LLMs may use incorrect column names or data types

**Solution:** Tools provide exact column names and types

**Example:**
- Without tools: LLM might use `country` (doesn't exist)
- With tools: LLM uses `iso_code` (exact column name)

---

## Prompts Used

### 1. Discovery Prompt

**File:** `prompts/json_discovery_prompt.txt`

**Purpose:** Extract concepts and generate tool calls

**Key Features:**
- Enforces JSON response format
- Requires tool_calls array
- Includes examples

**Configuration:**
```bash
export CLOUD_DOG__AGENT__JSON_DISCOVERY_PROMPT_FILENAME=prompts/json_discovery_prompt.txt
```

### 2. SQL Generation Prompt

**File:** `prompts/json_sql_generation_prompt.txt`

**Purpose:** Generate SQL from tool results

**Key Features:**
- Enforces JSON response format
- Includes critical SQL rules
- Provides examples
- Handles "cannot_answer" cases

**Configuration:**
```bash
export CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT_FILENAME=prompts/json_sql_generation_prompt.txt
```

### 3. System Prompt (Direct Mode)

**File:** `prompts/system_prompt.txt`

**Purpose:** Core instructions for direct query mode

**Key Features:**
- Single-phase query processing
- Tool descriptions
- SQL generation guidelines

**Configuration:**
```bash
export CLOUD_DOG__AGENT__SYSTEM_PROMPT_FILENAME=prompts/system_prompt.txt
```

---

## Error Handling

### Discovery Phase Errors

1. **Invalid JSON Response**
   - Retry with clearer instructions
   - Fallback to direct mode

2. **No Tool Calls Generated**
   - Check if question is answerable
   - Return "cannot_answer" response

3. **LLM Timeout**
   - Log timeout error
   - Return error to user
   - Increase timeout if needed

### Tool Execution Errors

1. **Tool Not Found**
   - Log error
   - Skip tool call
   - Continue with other tools

2. **Tool Execution Failure**
   - Log error
   - Return empty result
   - Continue with other tools

### SQL Generation Errors

1. **Invalid SQL Syntax**
   - Log SQL and error
   - Return error to user
   - Suggest query refinement

2. **SQL Execution Failure**
   - Log SQL and database error
   - Return error to user
   - Suggest query refinement

3. **No Results**
   - Return empty result set
   - Explain why no results
   - Suggest alternative queries

---

## Configuration

### Key Parameters

| Parameter | Environment Variable | Default | Description |
|-----------|---------------------|---------|-------------|
| `llm.query_flow_mode` | `CLOUD_DOG__LLM__QUERY_FLOW_MODE` | `json-structured` | Query flow mode |
| `llm.query_timeout` | `CLOUD_DOG__LLM__QUERY_TIMEOUT` | 360 | Query timeout in seconds |
| `agent.json_discovery_prompt_filename` | `CLOUD_DOG__AGENT__JSON_DISCOVERY_PROMPT_FILENAME` | null | Discovery prompt file |
| `agent.json_sql_generation_prompt_filename` | `CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT_FILENAME` | null | SQL generation prompt file |

### Example Configuration

```bash
# Query Flow Mode
export CLOUD_DOG__LLM__QUERY_FLOW_MODE=json-structured

# Timeouts
export CLOUD_DOG__LLM__QUERY_TIMEOUT=360

# Prompt Files
export CLOUD_DOG__AGENT__JSON_DISCOVERY_PROMPT_FILENAME=prompts/json_discovery_prompt.txt
export CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT_FILENAME=prompts/json_sql_generation_prompt.txt
```

---

## Debugging

### Logging

Enhanced logging (2025-11-13) provides detailed information:

- **Phase 1 (Discovery):**
  - Timestamp, timeout values
  - Prompt size, tool result sizes
  - LLM call duration
  - Concepts extracted

- **Phase 2 (Tool Execution):**
  - Tool calls executed
  - Results received
  - Errors encountered

- **Phase 3 (SQL Generation):**
  - Timestamp, timeout values
  - Prompt size (includes tool results)
  - LLM call duration
  - SQL generated

### Example Log Entries

```
[2025-11-13 12:00:00] Phase 1 (Discovery): Starting LLM call (timeout=360s)
[2025-11-13 12:00:05] Phase 1 (Discovery): LLM call completed in 5.2s
[2025-11-13 12:00:05] Phase 1 (Discovery): Extracted concepts: ['corruption', 'countries', 'index']
[2025-11-13 12:00:05] Phase 2 (Tool Execution): Executing 3 tool calls
[2025-11-13 12:00:06] Phase 2 (Tool Execution): Tool results received (3 matches)
[2025-11-13 12:00:06] Phase 3 (SQL Generation): Starting LLM call (timeout=360s, prompt_size=5234 chars)
[2025-11-13 12:00:45] Phase 3 (SQL Generation): LLM call completed in 39.1s
[2025-11-13 12:00:45] Phase 3 (SQL Generation): SQL generated: SELECT iso_code, corruption_perception_index FROM ...
```

---

## Related Documentation

- [CONTEXT_GENERATION.md](CONTEXT_GENERATION.md) - Context generation process
- [PROMPTS.md](PROMPTS.md) - Prompt documentation
- [ARCHITECTURE.md](ARCHITECTURE.md) - System architecture
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) - API endpoints

---

**Last Updated:** November 13, 2025

