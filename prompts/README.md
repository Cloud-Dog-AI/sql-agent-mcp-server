# Prompts Directory

**Purpose:** System prompts that control LLM behavior for SQL generation, query analysis, and answer generation.

This directory contains the carefully engineered prompts that guide the LLM through the multi-phase process of understanding natural language questions, querying database context, generating SQL, and producing human-readable answers.

---

## Prompt Files

### 🎯 `system_prompt.txt`
**Main System Prompt - Direct Query Flow**

**Purpose:** Primary prompt for direct query processing mode  
**Size:** ~9.3 KB  
**Format:** Plain text with dynamic placeholders  
**Flow:** Single-phase (Discovery + SQL Generation + Execution in one step)

**Placeholders:**
- `{sql_dialect}` - Automatically replaced with database type (mysql, postgresql, sqlite3)
- `{top_k}` - Number of top results to return (default: 5)

**Contents:**
```
Role: SQL generation expert
Task: Convert natural language to SQL
Tools: query_database_context, field_details
Database: {sql_dialect}
Output: SQL query and answer; private provider reasoning is never exposed
```

**When Used:**
- `CLOUD_DOG__LLM__QUERY_FLOW_MODE=direct` (default)
- Fast execution (~60-90 seconds)
- Flexible, conversational
- May miss tool calls occasionally

**Configuration:**
```bash
# Use this prompt
export CLOUD_DOG__AGENT__SYSTEM_PROMPT_FILENAME=prompts/system_prompt.txt

# Or provide inline
export CLOUD_DOG__AGENT__SYSTEM_PROMPT="Your prompt here..."
```

---

### 📋 `json_discovery_prompt.txt`
**JSON-Structured Discovery Phase Prompt**

**Purpose:** Phase 1 of 3-phase JSON-structured query flow  
**Size:** ~3.5 KB  
**Format:** Structured JSON response enforcement  
**Flow:** Discovery only (identify relevant tables/columns)

**Response Schema:**
```json
{
  "thinking": "Analysis of the question",
  "tool_calls": [
    {
      "tool": "search_keywords",
      "parameters": {"keywords": ["keyword1", "keyword2"]}
    },
    {
      "tool": "field_details",
      "parameters": {"table": "table_name"}
    }
  ],
  "ready_for_sql": true/false
}
```

**Purpose:**
- Force tool calling (100% reliability)
- Structured output for parsing
- Clear separation of discovery phase

**When Used:**
- `CLOUD_DOG__LLM__QUERY_FLOW_MODE=json-structured`
- Phase 1: Discovery
- High reliability tool calling
- Slower (~120-180 seconds total)

**Configuration:**
```bash
# Use JSON-structured mode
export CLOUD_DOG__LLM__QUERY_FLOW_MODE=json-structured

# Use this prompt (or inline)
export CLOUD_DOG__AGENT__JSON_DISCOVERY_PROMPT_FILENAME=prompts/json_discovery_prompt.txt
```

---

### 🔧 `json_sql_generation_prompt.txt`
**JSON-Structured SQL Generation Phase Prompt**

**Purpose:** Phase 2 of 3-phase JSON-structured query flow  
**Size:** ~2.8 KB  
**Format:** Structured JSON response for SQL  
**Flow:** SQL Generation (with discovered context)

**Response Schema:**
```json
{
  "thinking": "SQL generation reasoning",
  "sql_query": "SELECT ... FROM ... WHERE ...",
  "explanation": "What this query does"
}
```

**Or if cannot answer:**
```json
{
  "thinking": "Why this cannot be answered",
  "cannot_answer": true,
  "reason": "Specific reason"
}
```

**Purpose:**
- Generate SQL with full context
- Structured output for parsing
- Clear error handling

**When Used:**
- `CLOUD_DOG__LLM__QUERY_FLOW_MODE=json-structured`
- Phase 2: SQL Generation (after discovery)
- After tool execution complete

**Configuration:**
```bash
# Use JSON-structured mode
export CLOUD_DOG__LLM__QUERY_FLOW_MODE=json-structured

# Use this prompt (or inline)
export CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT_FILENAME=prompts/json_sql_generation_prompt.txt
```

---

### 🔄 `refinement_prompt.txt`
**Context Refinement Prompt**

**Purpose:** Enhance database context with LLM-generated descriptions  
**Size:** ~1.5 KB  
**Format:** Plain text instruction  
**Flow:** Context generation phase

**Task:**
- Generate table descriptions
- Identify table purpose
- Extract meaningful keywords
- Improve context quality

**When Used:**
- During context generation (`ContextEnhancer`)
- When `CLOUD_DOG__CONTEXT__ENHANCEMENT__ENABLED=true`
- Background process, not during queries

**Input:**
```
Table: users
Columns: id, username, email, created_at
Sample Data: [...]
```

**Output:**
```json
{
  "description": "User account information...",
  "keywords": ["user", "account", "profile"],
  "purpose": "Store registered user data..."
}
```

**Configuration:**
```bash
# Enable context enhancement
export CLOUD_DOG__CONTEXT__ENHANCEMENT__ENABLED=true

# Use this prompt
export CLOUD_DOG__CONTEXT__ENHANCEMENT__REFINEMENT_PROMPT_FILENAME=prompts/refinement_prompt.txt
```

---

## Query Flow Modes

### Direct Mode (Default)
```
User Query
    ↓
[system_prompt.txt]
    ├─ Understand question
    ├─ Call tools (may miss some)
    ├─ Generate SQL
    └─ Return answer
    ↓
Response (~60-90 sec)
```

**Pros:**
- ✅ Fast execution
- ✅ Flexible, conversational
- ✅ Natural language answers

**Cons:**
- ❌ May miss tool calls (~10-20% rate)
- ❌ May guess column names
- ❌ Less deterministic

---

### JSON-Structured Mode (Production)
```
User Query
    ↓
Phase 1: [json_discovery_prompt.txt]
    ├─ Identify tables (forced tool calling)
    ├─ Get schema details
    └─ Return JSON
    ↓
Phase 2: [json_sql_generation_prompt.txt]
    ├─ Generate SQL with context
    └─ Return JSON with SQL
    ↓
Phase 3: Execute & Format
    ├─ Run SQL
    ├─ Format results
    └─ Generate answer
    ↓
Response (~120-180 sec)
```

**Pros:**
- ✅ 100% tool calling reliability
- ✅ Structured, parseable output
- ✅ Better error handling
- ✅ More deterministic

**Cons:**
- ❌ Slower execution
- ❌ More complex
- ❌ Less conversational

---

## Prompt Engineering Best Practices

### What Makes a Good Prompt

1. **Clear Role Definition**
   ```
   You are an expert SQL query generator...
   ```

2. **Explicit Instructions**
   ```
   You MUST use the query_database_context tool...
   ```

3. **Tool Documentation**
   ```
   Available tools:
   - search_keywords: Find tables by keywords
   - field_details: Get exact column names
   ```

4. **Output Format Specification**
   ```
   Return a JSON object with these exact fields:
   {
     "thinking": "...",
     "sql_query": "..."
   }
   ```

5. **Error Handling**
   ```
   If you cannot answer, return:
   {"cannot_answer": true, "reason": "..."}
   ```

6. **Examples**
   ```
   Example 1: "Find top 5 countries by happiness"
   Tool calls: [search_keywords("happiness", "countries")]
   SQL: SELECT country, happiness_score FROM...
   ```

---

## Prompt Validation

### Critical Requirements

✅ **System Prompt Must Have:**
- Role definition
- Tool descriptions
- Output format specification
- SQL dialect placeholder `{sql_dialect}`
- Error handling instructions

✅ **JSON Prompts Must Have:**
- Strict JSON schema definition
- Tool calling enforcement
- Clear phase objectives
- Transition criteria

---

### Validation Tests

Run prompt validation:
```bash
# Check placeholders substituted
grep "{sql_dialect}" logs/api_server.log

# Verify prompt loaded
grep "Loading system prompt" logs/api_server.log

# Test tool calling
python3 tests/test_queries.py --complexity SIMPLE
```

---

## Customization

### Modifying Prompts

1. **Backup Current Prompt**
   ```bash
   cp prompts/system_prompt.txt prompts/system_prompt.backup-$(date +%Y%m%d).txt
   ```

2. **Edit Prompt**
   ```bash
   nano prompts/system_prompt.txt
   ```

3. **Test Changes**
   ```bash
   # Restart server
   ./server_control.sh restart api
   
   # Run test suite
   python3 tests/test_queries.py
   ```

4. **Monitor Results**
   ```bash
   # Check logs for issues
   tail -f logs/api_server.log
   
   # Review query success rate
   sqlite3 database/server.db "SELECT 
     status, COUNT(*) 
   FROM query_responses 
   WHERE created_at > datetime('now', '-1 hour') 
   GROUP BY status;"
   ```

5. **Rollback if Needed**
   ```bash
   cp prompts/system_prompt.backup-20251103.txt prompts/system_prompt.txt
   ./server_control.sh restart api
   ```

---

### Adding New Prompts

1. Create new file in `prompts/`
2. Add configuration parameter to `defaults.yaml`
3. Update `config_manager.py` to load it
4. Update `sql_agent.py` to use it
5. Add tests for new prompt
6. Document in this README

---

## Performance Tuning

### LLM Parameters Affecting Prompts

```bash
# Determinism (lower = more consistent)
CLOUD_DOG__LLM__TEMPERATURE=0.15

# Token selection (lower = more focused)
CLOUD_DOG__LLM__TOP_P=0.9
CLOUD_DOG__LLM__TOP_K=40

# Repetition control
CLOUD_DOG__LLM__REPEAT_PENALTY=1.1

# Stop sequences
CLOUD_DOG__LLM__STOP='["\n\n\n","```\n\n","<END>"]'
```

---

## Troubleshooting

### LLM Not Following Prompt

**Symptoms:**
- Ignoring tool calls
- Wrong output format
- Guessing instead of using tools

**Solutions:**
```bash
# 1. Check prompt loaded correctly
grep "system_prompt" logs/api_server.log

# 2. Verify placeholders substituted
# Look for {sql_dialect} in logs (should NOT appear)

# 3. Try JSON-structured mode
export CLOUD_DOG__LLM__QUERY_FLOW_MODE=json-structured
./server_control.sh restart api

# 4. Adjust temperature
export CLOUD_DOG__LLM__TEMPERATURE=0.1
./server_control.sh restart api
```

---

### Tool Calls Not Working

**Symptoms:**
- "Table not found" errors
- Guessed column names
- Missing tool execution logs

**Solutions:**
```bash
# Switch to JSON-structured mode (forces tool calls)
export CLOUD_DOG__LLM__QUERY_FLOW_MODE=json-structured

# Enable auto-injection (automatically adds field_details)
export CLOUD_DOG__AGENT__AUTO_INJECT_FIELD_DETAILS=true

# Check logs for tool execution
grep "TOOL CALL" logs/api_server.log
```

---

## Related Documentation

- [../docs/PROMPTS.md](../docs/PROMPTS.md) - Comprehensive prompt engineering guide
- [../docs/PARAMETERS.md](../docs/PARAMETERS.md) - All configuration options
- [../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) - How prompts fit in architecture
- [../docs/REQUIREMENTS.md](../docs/REQUIREMENTS.md) - Prompt requirements and testing

---

**Last Updated:** November 3, 2025  
**Prompt Version:** 1.0RC8  
**Maintainer:** Cloud-dog / Viewdeck Engineering Limited
