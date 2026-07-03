---
template-id: T-PRM
template-version: 1.0
applies-to: docs/PROMPTS.md
registry: service
required: conditional
when-applicable: "LLM-using service"
template-last-updated: 2026-06-12
template-owner: public-standards

project: sql-agent-mcp-server
doc-last-updated: 2026-06-18
doc-git-commit: a57be375b100c71f052244ff6dabb2cd7c6eef9f
doc-git-branch: main
doc-source-shas: []
doc-age-policy: 90d
doc-conformance-stamp: 2026-06-18T00:00:00Z
---

# System Prompts - SQL Agent MCP Server

**Documentation Version:** 1.0  
**Date:** November 3, 2025  
**Applies To:** SQL Agent MCP Server v1.0RC8

---

## Table of Contents

1. [Overview](#overview)
2. [All Prompts Used](#all-prompts-used)
3. [Prompt Files](#prompt-files)
4. [Prompt Requirements](#prompt-requirements)
5. [Current Prompts Status](#current-prompts-status)
6. [Best Practices](#best-practices)
7. [Configuration](#configuration)
8. [Validation & Testing](#validation--testing)
9. [Version Control](#version-control)
10. [Troubleshooting](#troubleshooting)

---

## Overview

This document describes the structure, quality requirements, and best practices for system prompts used by the SQL Agent MCP Server. The server uses specialized prompts to guide LLMs in generating accurate SQL queries based on natural language input.

### Purpose of Prompts

The SQL Agent uses prompts to:
- **Guide LLM behaviour** - Instruct the LLM on how to interpret questions and generate SQL
- **Enforce tool calling** - Ensure the LLM uses database context tools before generating queries
- **Prevent hallucination** - Stop the LLM from inventing table/column names
- **Structure output** - Guide the LLM to return properly formatted responses
- **Handle edge cases** - Define behaviour for ambiguous or unanswerable questions

### Prompt Strategy

The system uses **multiple prompts** for different phases of query processing:

1. **System Prompt** - Core instructions for SQL generation (all modes)
2. **Discovery Prompt** - Extract concepts and generate tool calls (JSON-structured mode)
3. **SQL Generation Prompt** - Generate SQL from tool results (JSON-structured mode)
4. **Refinement Prompt** - Enhance database context for system_context.md (startup)

---

## All Prompts Used

The SQL Agent MCP Server uses **four main prompts** across different phases of operation:

### 1. System Prompt (`system_prompt.txt`)
**Purpose:** Core instructions for direct query mode  
**Used In:** Direct query flow (`CLOUD_DOG__LLM__QUERY_FLOW_MODE=direct`)  
**When:** Single-phase query processing (Discovery + SQL Generation in one step)  
**Size:** ~9.3 KB  
**Key Features:**
- Tool descriptions (search_keywords, field_details, query_database_context)
- SQL generation guidelines
- Error handling instructions
- Answer formatting rules

**Configuration:**
```bash
export CLOUD_DOG__AGENT__SYSTEM_PROMPT_FILENAME=prompts/system_prompt.txt
```

### 2. JSON Discovery Prompt (`json_discovery_prompt.txt`)
**Purpose:** Phase 1 of JSON-structured query flow - extract concepts and generate tool calls  
**Used In:** JSON-structured query flow (`CLOUD_DOG__LLM__QUERY_FLOW_MODE=json-structured`)  
**When:** Discovery phase (before tool execution)  
**Size:** ~3.5 KB  
**Key Features:**
- Enforces JSON response format
- Requires tool_calls array
- Extracts concepts from user question
- Includes examples

**Response Schema:**
```json
{
  "decision": "tool_call",
  "concepts": ["word1", "word2"],
  "tool_calls": [
    {"function": "search_keywords", "params": {"search_term": "word1"}}
  ]
}
```

**Configuration:**
```bash
export CLOUD_DOG__AGENT__JSON_DISCOVERY_PROMPT_FILENAME=prompts/json_discovery_prompt.txt
```

### 3. JSON SQL Generation Prompt (`json_sql_generation_prompt.txt`)
**Purpose:** Phase 3 of JSON-structured query flow - generate SQL from tool results  
**Used In:** JSON-structured query flow (after tool execution)  
**When:** SQL generation phase (after discovery and tool execution)  
**Size:** ~2.8 KB  
**Key Features:**
- Enforces JSON response format
- Includes critical SQL rules (JOIN, temporal filtering, zero/NULL handling, UNION ALL)
- Provides examples (single-table and multi-table queries)
- Handles "cannot_answer" cases

**Response Schema:**
```json
{
  "thinking": "Analysis of the question and available data",
  "sql_query": "SELECT ... FROM ... WHERE ...",
  "explanation": "What this query does",
  "confidence": 0.95
}
```

**Critical Rules:**
- Use JOIN for multi-table queries (not multiple statements)
- Apply temporal filtering (MAX(year) subqueries)
- Handle zeros/NULLs correctly
- Use proper SQL syntax for UNION ALL

**Configuration:**
```bash
export CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT_FILENAME=prompts/json_sql_generation_prompt.txt
```

### 4. Refinement Prompt (`refinement_prompt.txt`)
**Purpose:** Enhance database context for `system_context.md` generation  
**Used In:** Context building (server startup)  
**When:** Generating concise system context from full context.json  
**Size:** ~1.5 KB  
**Key Features:**
- Instructs LLM to create concise summary
- Maintains key information
- Optimizes for token usage

**Configuration:**
```bash
export CLOUD_DOG__CONTEXT__ENHANCEMENT__REFINEMENT_PROMPT_FILENAME=prompts/refinement_prompt.txt
```

### 5. Table Enhancement Prompt (Inline)
**Purpose:** Generate enhanced context for individual tables  
**Used In:** Context building (LLM enhancement phase)  
**When:** Building context for each table during startup  
**Location:** `src/context/context_enhancer.py` - `_build_table_enhancement_prompt()`  
**Key Features:**
- Table name and schema
- Sample data
- Metadata text
- Keywords and trigger_words generation rules

**Response Schema:**
```json
{
  "description": "Rich description (~750 chars)",
  "keywords": ["keyword1", "keyword2", ...],
  "trigger_words": ["phrase1", "phrase2", ...],
  "field_descriptions": {...},
  "field_names_readable": {...},
  "field_translations": {...},
  "relationships": [...]
}
```

### Prompt Usage Flow

```
┌─────────────────────────────────────────────────────────────┐
│                    Server Startup                             │
│  └─> Refinement Prompt (system_context.md)                  │
│  └─> Table Enhancement Prompt (per table)                   │
└─────────────────────────────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                    Query Processing                          │
│                                                              │
│  Direct Mode:                                               │
│  └─> System Prompt (single phase)                           │
│                                                              │
│  JSON-Structured Mode:                                      │
│  └─> JSON Discovery Prompt (Phase 1)                       │
│  └─> [Tool Execution]                                       │
│  └─> JSON SQL Generation Prompt (Phase 3)                  │
└─────────────────────────────────────────────────────────────┘
```

---

## Prompt Files

The system uses four prompt files, located in the `prompts/` directory:

### 1. `system_prompt.txt`

**Purpose:** Primary instructions for the LLM when generating SQL queries.

**Used In:** All query flow modes (direct, json-structured)

**Key Sections:**
- Role and objective statement
- Mandatory tool calling requirements
- Step-by-step workflow (discovery → retrieval → SQL generation)
- Response formats (success, failure, cannot answer)
- Non-negotiable rules (no DML, must verify names, limit results)
- Failure modes and consequences

**Configuration:**
```yaml
# defaults.yaml
agent:
  # Inline text (default)
  system_prompt: |
    You are a SQL expert for this database...
  
  # OR load from file (takes priority)
  # system_prompt_filename: "prompts/system_prompt.txt"
```

**Environment Override:**
```bash
# Use custom prompt file
export CLOUD_DOG__AGENT__SYSTEM_PROMPT_FILENAME="prompts/my_custom_prompt.txt"
```

**Dynamic Substitution:**

The system prompt supports placeholders that are substituted at runtime:
- `{sql_dialect}` → Actual database dialect (MYSQL, POSTGRESQL, SQLITE)
- `{top_k}` → Default result limit (default: 10)

**Example:**
```
Generate {sql_dialect}-compatible SQL queries.
Use LIMIT {top_k} unless the user specifies otherwise.
```

Becomes:
```
Generate MYSQL-compatible SQL queries.
Use LIMIT 10 unless the user specifies otherwise.
```

---

### 2. `json_discovery_prompt.txt`

**Purpose:** Phase 1 of JSON-structured query flow - extract concepts and generate tool calls.

**Used In:** JSON-structured mode only (`llm.query_flow_mode = "json-structured"`)

**Key Sections:**
- JSON schema definition for discovery phase
- Instructions to extract single-word concepts
- Format for `search_keywords` tool calls
- Example input/output pairs

**When Used:**
- User submits a natural language question
- System sends this prompt with the question embedded
- LLM responds with JSON containing concepts and tool calls
- System executes the tool calls automatically

**Configuration:**
```yaml
# defaults.yaml
agent:
  json_discovery_prompt: |
    Respond with exactly one JSON object following this schema:
    ...
  
  # OR load from file
  # json_discovery_prompt_filename: "prompts/json_discovery_prompt.txt"
```

---

### 3. `json_sql_generation_prompt.txt`

**Purpose:** Phase 3 of JSON-structured query flow - generate SQL using tool results.

**Used In:** JSON-structured mode only

**Key Sections:**
- JSON schema for SQL generation phase
- Instructions to use ONLY verified table/column names from tools
- Critical rules (use JOIN for multi-table, no multiple statements)
- Thinking structure (tables found, columns verified, analysis)
- Example outputs for single-table and multi-table queries

**When Used:**
- After discovery phase tool calls are executed
- System sends this prompt with tool results embedded
- LLM responds with JSON containing SQL and reasoning
- System extracts and executes the SQL

**Configuration:**
```yaml
# defaults.yaml
agent:
  json_sql_generation_prompt: |
    Respond with exactly one JSON object following this schema:
    ...
  
  # OR load from file
  # json_sql_generation_prompt_filename: "prompts/json_sql_generation_prompt.txt"
```

---

### 4. `refinement_prompt.txt`

**Purpose:** Guide LLM in enhancing database context for system_context.md.

**Used In:** Context enhancement process (server startup)

**Key Sections:**
- Instructions to improve table/field descriptions
- Guidance on keyword generation
- Format requirements for enhanced context
- Domain knowledge application guidelines

**When Used:**
- During server startup when building `system_context.md`
- LLM reads raw schema and generates human-friendly descriptions
- Output is saved to `cache/system_context.md`
- Used by the LLM during query processing

**Configuration:**
```yaml
# defaults.yaml
context:
  enhancement:
    enabled: true  # Set to false to skip enhancement
    refinement_prompt: |
      Enhance this database schema description...
    
    # OR load from file
    # refinement_prompt_filename: "prompts/refinement_prompt.txt"
```

---

## Prompt Requirements

A high-quality system prompt MUST meet these requirements to be effective:

### Core Requirements

#### REQ-1: Clear Objective Statement ✅
**Status:** PASS (current prompt)

First sentence must clearly state the LLM's role and primary task.

**Good Example:**
```
You are a SQL expert for this database. Generate executable MariaDB SQL queries.
```

**Bad Example:**
```
Help users with database questions and maybe write some SQL if needed.
```

---

#### REQ-2: Mandatory Actions Clearly Marked ✅
**Status:** PASS (current prompt)

Actions the LLM MUST perform must be visually distinct and unambiguous.

**Markers:**
- 🚨⚠️ Emoji warnings for critical requirements
- **UPPERCASE** for absolute requirements
- "MUST", "REQUIRED", "MANDATORY" keywords
- Visual separators (===, ---)

**Good Example:**
```
🚨🚨🚨 ABSOLUTE MANDATORY RULE 🚨🚨🚨
YOU MUST call query_database_context() BEFORE generating ANY SQL!
```

**Bad Example:**
```
It's a good idea to call query_database_context() when you're not sure about table names.
```

---

#### REQ-3: Negative Examples (Anti-Patterns) ✅
**Status:** PASS (current prompt)

Must include examples of what NOT to do, not just what TO do.

**Format:**
```
✅ RIGHT: [correct behaviour]
❌ WRONG: [incorrect behaviour] → [consequence]
```

**Good Example:**
```
✅ RIGHT: Call search_keywords("corruption") → Find table → Call field_details → Generate SQL
❌ WRONG: Assume table name → Generate SQL → FAILS with "Unknown table"
```

---

#### REQ-4: Step-by-Step Workflow ✅
**Status:** PASS (current prompt)

Complex tasks must be broken into numbered, sequential steps.

**Format:**
```
STEP 1: [First action]
STEP 2: [Second action]
STEP 3: [Third action]
```

**Current Prompt Workflow:**
```
### Step 1 — Discover Tables
For each concept, call: query_database_context(query_type="search_keywords", ...)

### Step 2 — Retrieve Verified Columns
For every table, call: query_database_context(query_type="field_details", ...)

### Step 3 — Verify and Generate SQL
Check you have exact column names, then generate SQL.
```

---

#### REQ-5: Concrete Examples with Real Data ⚠️
**Status:** PARTIAL (could be improved)

Examples should use real table/column names from the actual database, not generic placeholders.

**Current State:**
- Uses real table: `corruption_perceptions_index`
- Still uses some generic examples

**Improvement Needed:**
```
Example 1: User asks "Show countries with high happiness and low corruption"
  → Call search_keywords("happiness") → Found: gallup_world_happiness_index
  → Call search_keywords("corruption") → Found: corruption_perceptions_index
  → Call field_details for BOTH tables
  → Write JOIN query: SELECT g.country, g.happiness_score, c.corruption_perception_index 
                       FROM gallup_world_happiness_index g 
                       JOIN corruption_perceptions_index c ON g.country = c.country
```

---

#### REQ-6: Failure Consequences Explicit ✅
**Status:** PASS (current prompt)

Must clearly state what happens when rules are violated.

**Format:**
```
IF [violation] THEN [consequence]
```

**Current Prompt Examples:**
```
❌ If you invent table names → Query fails with "table not found"
❌ If you invent column names → Query fails with "unknown column"
❌ If you generate SELECT * → Data may be incomplete or wrong
```

---

#### REQ-7: Context Awareness (Database State) ⚠️
**Status:** PARTIAL (mentions dialect, lacks table count)

Prompt should reference the specific database being queried:
- Database dialect (MySQL/PostgreSQL/SQLite)
- Number of tables
- Key data domains
- Special constraints

**Current State:**
```
You are querying a {sql_dialect} database.
```

**Should Be:**
```
You are querying a {sql_dialect} database with 14 tables containing global country-level data.
The database includes corruption indices, happiness scores, health metrics, and governance indicators.
```

---

#### REQ-8: Tool Specifications ⚠️
**Status:** PARTIAL (describes use, lacks formal signature)

Available tools must be clearly documented with parameters, types, and examples.

**Current State:** Informal description

**Should Include:**
```
query_database_context(query_type, table_name, search_term)

Parameters:
  query_type (STRING, REQUIRED):
    Values: "search_keywords" | "field_details" | "relationships"
  
  table_name (STRING, OPTIONAL):
    Required for: field_details
    Example: "corruption_perceptions_index"
  
  search_term (STRING, OPTIONAL):
    Required for: search_keywords
    Example: "corruption" (single word)

Returns: STRING (context information as text)
```

---

#### REQ-9: Error Recovery Guidance ✅
**Status:** PASS (current prompt)

Must explain how to recover from common errors.

**Current Prompt:**
```
If you see an error about unknown table/column:
1. Re-read the context provided
2. Call field_details again to verify exact names
3. Regenerate SQL with correct names
```

---

#### REQ-10: Length and Complexity Balance ⚠️
**Status:** REVIEW NEEDED

**Target:** 2000-4000 tokens (~8000-16000 characters)

**Current:** ~4724 characters (~1181 tokens)

**Assessment:** Could be expanded with more examples and detail, but current length is acceptable.

---

### Summary: Requirements Compliance

| Requirement | Status | Priority |
|-------------|--------|----------|
| REQ-1: Clear Objective | ✅ PASS | CRITICAL |
| REQ-2: Mandatory Markers | ✅ PASS | CRITICAL |
| REQ-3: Negative Examples | ✅ PASS | HIGH |
| REQ-4: Step-by-Step | ✅ PASS | HIGH |
| REQ-5: Concrete Examples | ⚠️ PARTIAL | MEDIUM |
| REQ-6: Failure Consequences | ✅ PASS | HIGH |
| REQ-7: Context Awareness | ⚠️ PARTIAL | MEDIUM |
| REQ-8: Tool Specifications | ⚠️ PARTIAL | CRITICAL |
| REQ-9: Error Recovery | ✅ PASS | MEDIUM |
| REQ-10: Length Balance | ⚠️ REVIEW | MEDIUM |

**Score:** 12/17 requirements fully met (71%)

---

## Current Prompts Status

### System Prompt (v2.0 - Simplified)

**File:** `prompts/system_prompt.txt`

**Length:** 130 lines, ~4724 characters (~1181 tokens)

**Structure:**
1. Role/objective
2. The Golden Rule (always use tools)
3. Step-by-step workflow
4. Non-negotiable rules
5. Response formats (success/failure/cannot answer)
6. Failure modes

**Strengths:**
- ✅ Clear 3-step workflow
- ✅ Strong emphasis on mandatory tool use
- ✅ Explicit failure examples
- ✅ Concise and directive language
- ✅ Response format templates

**Known Issues:**

1. **❌ CRITICAL: Missing Placeholder Substitution**
   - Prompt uses `{sql_dialect}` and `{top_k}` placeholders
   - System must replace these at runtime (currently implemented)
   - Without substitution, LLM sees literal `{sql_dialect}` text

2. **⚠️ Tool Call Format May Confuse Some LLMs**
   - Prompt shows function-call format: `query_database_context(query_type="...")`
   - System supports multiple formats via tool adapters
   - May need format-agnostic description or adapter-specific examples

3. **⚠️ Response Format Directive Conflicts with Parser**
   - Prompt says: "Return only the SQL (no prose, no JSON)"
   - SQL extraction expects code blocks: ` ```sql ... ``` ` or `SQL_QUERY:` label
   - LLM following prompt literally may cause parsing failures

4. **📋 Missing Auto-Injection Documentation**
   - System auto-injects `field_details` results after `search_keywords`
   - Prompt doesn't mention this behaviour
   - Should note: "System may auto-inject field_details if you skip this step"

5. **📋 No Thinking Structure Guidance**
   - Old prompt had explicit thinking sections
   - New prompt is concise but doesn't guide LLM to show reasoning
   - Makes debugging harder, reduces Web UI transparency

**Recommendation:** Implement targeted improvements (not complete rewrite). Address the 5 issues above.

---

### JSON Discovery Prompt (v1.0)

**File:** Inline in `defaults.yaml` (can be moved to `prompts/json_discovery_prompt.txt`)

**Purpose:** Phase 1 of JSON-structured flow - extract concepts and generate tool calls

**Structure:**
- JSON schema definition
- Task description
- Example input/output
- Instruction to respond with JSON only

**Status:** ✅ Working well, no critical issues

**Notes:**
- Schema enforces deterministic tool calling
- Simple format reduces LLM creativity (good for reliability)
- Examples use real concepts ("corruption", "countries")

---

### JSON SQL Generation Prompt (v1.0)

**File:** Inline in `defaults.yaml` (can be moved to `prompts/json_sql_generation_prompt.txt`)

**Purpose:** Phase 3 - generate SQL from tool results

**Structure:**
- JSON schema for SQL output
- Critical rules (use JOIN, no multiple statements)
- Thinking structure (tables found, columns verified, analysis)
- Examples (single-table and multi-table queries)

**Status:** ✅ Working well, excellent design

**Strengths:**
- ✅ Explicitly shows JOIN example (prevents multi-statement errors)
- ✅ Requires thinking/analysis in JSON response
- ✅ Clear confidence field
- ✅ Handles "cannot_answer" gracefully

---

### Refinement Prompt (v1.0)

**File:** `prompts/refinement_prompt.txt`

**Purpose:** Enhance database context for `system_context.md`

**Status:** ✅ Working, generates quality descriptions

**Notes:**
- Used only during context building (server startup)
- Instructs LLM to improve table/field descriptions
- Output is cached and reused

---

## Best Practices

### 1. Prompt Structure

**DO:**
- ✅ Front-load critical requirements (first 20% of prompt)
- ✅ Use hierarchical organization (sections, sub-sections)
- ✅ Include visual emphasis (emojis, CAPS, separators)
- ✅ Provide step-by-step workflows for complex tasks
- ✅ Balance positive and negative examples (3 of each minimum)

**DON'T:**
- ❌ Bury important rules deep in the prompt
- ❌ Use vague language ("should", "try to", "it's good to")
- ❌ Provide only positive examples (LLMs learn from contrasts)
- ❌ Make the prompt too long (> 20K characters) or too short (< 4K)
- ❌ Use generic examples (use real table/column names)

---

### 2. Language and Tone

**DO:**
- ✅ Use imperative mood ("You MUST", not "You should")
- ✅ State consequences explicitly ("If X, then Y will fail")
- ✅ Be specific and directive
- ✅ Use consistent terminology throughout

**DON'T:**
- ❌ Use passive voice ("It is recommended that..." → "You MUST...")
- ❌ Be ambiguous ("usually", "often", "sometimes")
- ❌ Assume the LLM knows domain-specific context

---

### 3. Examples

**DO:**
- ✅ Use real table and column names from your database
- ✅ Show complete workflows (concept → tool call → result → SQL)
- ✅ Include both success and failure cases
- ✅ Demonstrate edge cases (multi-table JOIN, missing data)

**DON'T:**
- ❌ Use generic placeholders ("table_name", "column_a", "field_x")
- ❌ Show only the happy path
- ❌ Omit tool call steps

---

### 4. Dynamic Content

**Use Placeholders:**
- `{sql_dialect}` - Database dialect (MYSQL, POSTGRESQL, SQLITE)
- `{top_k}` - Default result limit
- Custom placeholders as needed

**Substitution Logic:**
```python
# In start_api_server.py
sql_dialect = db_manager.get_dialect()
top_k = config.get('agent.top_k', 10)

system_prompt = config.get('agent.system_prompt', '...')
system_prompt = system_prompt.replace('{sql_dialect}', sql_dialect.upper())
system_prompt = system_prompt.replace('{top_k}', str(top_k))
```

---

### 5. Testing and Validation

**Before deploying a new/modified prompt:**

1. **Automated Validation:**
   ```bash
   pytest tests/validate_prompt_substitution.py -v
   ```
   - Verifies placeholders are replaced
   - Checks for structure requirements
   - Validates length and formatting

2. **Manual Testing:**
   - Run Test 1-5 from `tests/NEW_TEST_SUITE_1_5.md`
   - Verify tool calling behaviour
   - Check SQL extraction success
   - Confirm "cannot answer" detection
   - Review thinking/reasoning quality

3. **A/B Testing (Production):**
   - Deploy to subset of requests
   - Compare metrics (success rate, retry rate, tool calling rate)
   - Gather user feedback
   - Gradual rollout if successful

---

## Configuration

### Setting Prompts via Environment Variables

You can override any prompt file or inline text via environment variables:

```bash
# System prompt
export CLOUD_DOG__AGENT__SYSTEM_PROMPT_FILENAME="prompts/custom_prompt.txt"

# Discovery prompt (JSON-structured mode)
export CLOUD_DOG__AGENT__JSON_DISCOVERY_PROMPT_FILENAME="prompts/custom_discovery.txt"

# SQL generation prompt (JSON-structured mode)
export CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT_FILENAME="prompts/custom_sql_gen.txt"

# Refinement prompt (context enhancement)
export CLOUD_DOG__CONTEXT__ENHANCEMENT__REFINEMENT_PROMPT_FILENAME="prompts/custom_refinement.txt"
```

### Priority Order

For each prompt, the system checks in this order:

1. **`_filename` setting** (if specified) → Load from file
2. **Inline text setting** → Use text from `defaults.yaml`
3. **Fallback** → Use built-in default

**Example:**
```yaml
# defaults.yaml
agent:
  system_prompt: |
    [Inline prompt text]
  
  # If this is set, it takes priority over inline text
  # system_prompt_filename: "prompts/system_prompt.txt"
```

---

## Validation & Testing

### Automated Tests

**File:** `tests/validate_prompt_substitution.py`

**Purpose:** Verify prompt placeholders are correctly substituted at runtime

**Tests:**
- ✅ Placeholder `{sql_dialect}` is replaced with actual dialect
- ✅ Placeholder `{top_k}` is replaced with actual number
- ✅ No unreplaced placeholders remain in final prompt
- ✅ Prompt length is within acceptable range

**Run:**
```bash
cd .
pytest tests/validate_prompt_substitution.py -v
```

---

### Manual Test Suite

**File:** `tests/NEW_TEST_SUITE_1_5.md`

**Tests:**
1. **Test 1:** Simple single-table query (happiness index)
2. **Test 2:** Multi-table JOIN query (corruption + happiness)
3. **Test 3:** Negative test - query for non-existent data
4. **Test 4:** Edge case - filtering by year and threshold
5. **Test 5:** Complex aggregation with grouping

**Expected Behaviors:**
- ✅ LLM calls tools (`search_keywords`, `field_details`)
- ✅ SQL is generated with correct table/column names
- ✅ Thinking process is captured and displayed
- ✅ "Cannot answer" is used appropriately for Test 3

---

### Monitoring Metrics

Track these metrics to assess prompt effectiveness:

| Metric | Target | Description |
|--------|--------|-------------|
| **Tool Calling Rate** | >80% | % of queries that call context tools |
| **First-Attempt SQL Success** | >60% | % of queries that succeed without retry |
| **Retry Rate** | <10% | % of queries requiring retry due to invented names |
| **Correct Refusals** | >90% | % of "cannot answer" responses that are appropriate |
| **Average Thinking Length** | 200-500 chars | Indicates reasoning transparency |

**Query Metrics:**
```sql
SELECT 
    DATE(created_at) as date,
    COUNT(*) as total_queries,
    SUM(CASE WHEN thinking LIKE '%CONTEXT_QUERY%' THEN 1 ELSE 0 END) as tool_calls,
    SUM(CASE WHEN status = 'completed' AND sql_query != '' THEN 1 ELSE 0 END) as sql_success,
    AVG(LENGTH(thinking)) as avg_thinking_length
FROM jobs
WHERE created_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)
GROUP BY DATE(created_at);
```

---

## Version Control

### Prompt Versioning

**Format:** `prompts/system_prompt_vX.Y.txt`

**Semantic Versioning:**
- **Major (X):** Fundamental changes (rewrite, new structure)
- **Minor (Y):** New sections, significant additions
- **Patch (Z):** Small fixes, typo corrections

**Example:**
- `system_prompt_v1.0.txt` - Initial production prompt
- `system_prompt_v1.1.txt` - Added automated field_details guidance
- `system_prompt_v2.0.txt` - Complete rewrite with simplified structure

**Current:**
- `system_prompt.txt` - v2.0 (simplified, 130 lines)
- `system_prompt_v1.txt` - v1.0 (backup, 143 lines, original)

---

### Change Log

**Format:** Keep a CHANGELOG section in this document

**Example:**
```markdown
## Prompt Changelog

### v2.0 (2025-11-01)
- Complete rewrite with simplified structure
- Reduced from 143 to 130 lines
- Added {sql_dialect} and {top_k} placeholders
- Removed format-specific tool call examples

### v1.1 (2025-10-28)
- Added auto-injection awareness note
- Enhanced error recovery guidance
- Added real table name examples

### v1.0 (2025-10-20)
- Initial production prompt
- 143 lines, comprehensive tool calling instructions
```

---

## Troubleshooting

### Issue: LLM Not Calling Tools

**Symptoms:**
- LLM generates SQL without calling `search_keywords` or `field_details`
- SQL contains invented table/column names
- High retry rate

**Possible Causes:**
1. Prompt emphasis not strong enough
2. LLM ignoring mandatory language
3. Tool adapter format mismatch
4. JSON-structured mode not enabled

**Solutions:**
1. Strengthen prompt language:
   ```
   🚨🚨🚨 CRITICAL: You MUST call tools BEFORE generating SQL! 🚨🚨🚨
   ```
2. Enable JSON-structured mode (enforces tool calling):
   ```yaml
   llm:
     query_flow_mode: "json-structured"
   ```
3. Check tool adapter configuration matches LLM capabilities

---

### Issue: SQL Extraction Failures

**Symptoms:**
- Job status: "FAILED"
- Error: "No SQL query extracted"
- LLM response doesn't contain parseable SQL

**Possible Causes:**
1. Response format directive conflicts with parser
2. LLM using unexpected format
3. SQL extraction regex missing pattern

**Solutions:**
1. Update prompt to match parser expectations:
   ```
   Return SQL in a code block:
   ```sql
   SELECT ... FROM ... WHERE ... LIMIT 10;
   ```
   ```
2. Check LLM response format in logs
3. Add new regex pattern to `_extract_sql_query()` in `sql_agent.py`

---

### Issue: Placeholder Not Substituted

**Symptoms:**
- LLM output mentions literal `{sql_dialect}` or `{top_k}`
- SQL syntax errors due to wrong dialect
- LIMIT clause uses `{top_k}` instead of number

**Possible Causes:**
1. Substitution logic not implemented
2. Wrong variable name in code
3. Placeholder typo in prompt

**Solutions:**
1. Verify substitution in `start_api_server.py`:
   ```python
   system_prompt = system_prompt.replace('{sql_dialect}', sql_dialect.upper())
   system_prompt = system_prompt.replace('{top_k}', str(top_k))
   ```
2. Run validation test:
   ```bash
   pytest tests/validate_prompt_substitution.py -v
   ```

---

### Issue: "Cannot Answer" Too Frequent

**Symptoms:**
- LLM says "cannot answer" for valid questions
- Tool calls return results, but LLM refuses to generate SQL
- Low success rate

**Possible Causes:**
1. Overly cautious prompt language
2. LLM misinterpreting "cannot answer" guidance
3. Tool results not clear enough

**Solutions:**
1. Refine "cannot answer" section to be more specific:
   ```
   Say "I cannot answer" ONLY if:
   - search_keywords returns NO tables
   - Required data is definitively missing
   
   DO NOT say "cannot answer" if:
   - Tables are found but columns are unclear (call field_details)
   - Year is missing (use most recent year)
   - Column names are slightly different (use closest match)
   ```

---

### Issue: Thinking/Reasoning Not Captured

**Symptoms:**
- `thinking` field in job response is empty or minimal
- Web UI doesn't show LLM reasoning
- Debugging is difficult

**Possible Causes:**
1. Prompt doesn't encourage reasoning transparency
2. LLM generating SQL without explanation
3. Thinking extraction logic broken

**Solutions:**
1. Add thinking structure guidance to prompt:
   ```
   Structure your response:
   
   THINKING:
   1. Concepts identified: [list]
   2. Tables found: [list]
   3. Columns verified: [list]
   4. SQL plan: [description]
   
   SQL_QUERY:
   [your SQL here]
   ```
2. Check `sql_agent.py` captures `ai_response_with_context`

---

## Related Documentation

- [PARAMETERS.md](./PARAMETERS.md) - All configuration options including prompt settings
- [REQUIREMENTS.md](./REQUIREMENTS.md) - Full system requirements and specifications
- [API_SERVER.md](./API_SERVER.md) - API server architecture and implementation
- [ARCHITECTURE.md](./ARCHITECTURE.md) - Overall system architecture and design

---

## Support

For prompt-related issues or questions:
- **Repository:** https://github.com/Cloud-Dog-AI/sql-agent-mcp-server
- **Documentation:** `./docs/`
- **Tests:** `tests/NEW_TEST_SUITE_1_5.md`, `tests/validate_prompt_substitution.py`

---

**Document Version:** 1.0  
**Last Updated:** November 3, 2025  
**Author:** Cloud-dog / Cloud-Dog Engineering

