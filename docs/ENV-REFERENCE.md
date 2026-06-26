---
template-id: T-ENV
template-version: 1.0
applies-to: docs/ENV-REFERENCE.md
registry: service
required: must-have
when-applicable: ""
template-last-updated: 2026-06-12
template-owner: platform-standards

project: sql-agent-mcp-server
doc-last-updated: 2026-06-18
doc-git-commit: a57be375b100c71f052244ff6dabb2cd7c6eef9f
doc-git-branch: main
doc-source-shas: []
doc-age-policy: 90d
doc-conformance-stamp: 2026-06-18T00:00:00Z
---

# Environment Reference

This reference is generated from `defaults.yaml` and the standard Cloud-Dog environment override pattern.

## `a2a_server`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__A2A_SERVER__ENABLED` | `true` | Optional | `true` | Toggle for a2a server. |
| `CLOUD_DOG__A2A_SERVER__PORT` | `8082` | Optional | `8082` | Port for a2a server connections. |
| `CLOUD_DOG__A2A_SERVER__HOST` | `0.0.0.0` | Optional | `0.0.0.0` | Host binding or upstream host for a2a server. |
| `CLOUD_DOG__A2A_SERVER__TLS` | `false` | Optional | `false` | Configuration value for a2a server tls. |
| `CLOUD_DOG__A2A_SERVER__REQUIRE_CLIENT_API_KEY` | `true` | Deployment dependent | `your-api-key` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__A2A_SERVER__CLIENT_API_KEY_HEADER` | `<secret>` | Deployment dependent | `your-api-key` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__A2A_SERVER__PROXY_VERIFY_TLS` | `true` | Optional | `true` | Configuration value for a2a server proxy verify tls. |
| `CLOUD_DOG__A2A_SERVER__HEALTHCHECK_TIMEOUT_SECONDS` | `5` | Optional | `5` | Timeout or duration control for a2a server healthcheck timeout. |
| `CLOUD_DOG__A2A_SERVER__API_BASE_URL` | `http://localhost:8083` | Deployment dependent | `http://localhost:8083` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__A2A_SERVER__REQUEST_TIMEOUT` | `480` | Optional | `480` | Timeout or duration control for a2a server request. |
| `CLOUD_DOG__A2A_SERVER__MAX_RETRIES` | `3` | Optional | `3` | Configuration value for a2a server max retries. |
| `CLOUD_DOG__A2A_SERVER__POLL_INTERVAL_SECONDS` | `1.0` | Optional | `1.0` | Timeout or duration control for a2a server poll interval. |
| `CLOUD_DOG__A2A_SERVER__MAX_STARTUP_RETRIES` | `3` | Optional | `3` | Configuration value for a2a server max startup retries. |
| `CLOUD_DOG__A2A_SERVER__CONFIG_EVENT_FILE` | `./logs/a2a-config-events.jsonl` | Optional | `./logs/a2a-config-events.jsonl` | Configuration value for a2a server config event file. |

## `agent`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__AGENT__TOP_K` | `10` | Optional | `10` | Configuration value for agent top k. |
| `CLOUD_DOG__AGENT__MISSPELLING_CORRECTION_TIMEOUT` | `120` | Optional | `120` | Timeout or duration control for agent misspelling correction. |
| `CLOUD_DOG__AGENT__MISSPELLING_CORRECTION_TEMPERATURE` | `0.1` | Optional | `0.1` | Configuration value for agent misspelling correction temperature. |
| `CLOUD_DOG__AGENT__MISSPELLING_CORRECTION_NUM_PREDICT` | `512` | Optional | `512` | Configuration value for agent misspelling correction num predict. |
| `CLOUD_DOG__AGENT__MISSPELLING_CORRECTION_NUM_CTX` | `2048` | Optional | `2048` | Configuration value for agent misspelling correction num ctx. |
| `CLOUD_DOG__AGENT__SQL_NORMALIZATION_ENABLED` | `true` | Optional | `true` | Toggle for agent sql normalization. |
| `CLOUD_DOG__AGENT__CONTEXT_QUERY_TOOL_ENABLED` | `true` | Optional | `true` | Toggle for agent context query tool. |
| `CLOUD_DOG__AGENT__USE_REFLECTION` | `true` | Optional | `true` | Configuration value for agent use reflection. |
| `CLOUD_DOG__AGENT__DATABASE_CONTEXT_ANNOUNCEMENT` | `
============================================================...` | Optional | `
============================================================...` | Configuration value for agent database context announcement. |
| `CLOUD_DOG__AGENT__SYSTEM_PROMPT` | `You are a SQL expert for this database. Generate executable S...` | Optional | `You are a SQL expert for this database. Generate executable S...` | Configuration value for agent system prompt. |
| `CLOUD_DOG__AGENT__SYSTEM_PROMPT_FILENAME` | `prompts/system_prompt.txt` | Optional | `prompts/system_prompt.txt` | Configuration value for agent system prompt filename. |
| `CLOUD_DOG__AGENT__JSON_DISCOVERY_PROMPT` | `Respond with exactly one JSON object following this schema:

...` | Optional | `Respond with exactly one JSON object following this schema:

...` | Configuration value for agent json discovery prompt. |
| `CLOUD_DOG__AGENT__JSON_DISCOVERY_PROMPT_FILENAME` | `prompts/json_discovery_prompt.txt` | Optional | `prompts/json_discovery_prompt.txt` | Configuration value for agent json discovery prompt filename. |
| `CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT` | `Respond with exactly one JSON object following this schema:

...` | Optional | `Respond with exactly one JSON object following this schema:

...` | Configuration value for agent json sql generation prompt. |
| `CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT_FILENAME` | `prompts/json_sql_generation_prompt.txt` | Optional | `prompts/json_sql_generation_prompt.txt` | Configuration value for agent json sql generation prompt filename. |
| `CLOUD_DOG__AGENT__JSON_SQL_GENERATION_CONTRACT_RETRIES` | `1` | Optional | `1` | Configuration value for agent json sql generation contract retries. |
| `CLOUD_DOG__AGENT__JSON_SQL_GENERATION_CONTRACT_RETRY_TEMPERATURE` | `0.0` | Optional | `0.0` | Configuration value for agent json sql generation contract retry temperature. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_DISCOVERY_PROMPT_FILENAME` | `prompts/model_overrides/qwen3_5_9b/json_discovery_prompt.txt` | Optional | `prompts/model_overrides/qwen3_5_9b/json_discovery_prompt.txt` | Configuration value for agent model overrides qwen3 5 9b json discovery prompt filename. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_THINK` | `false` | Optional | `false` | Configuration value for agent model overrides qwen3 5 9b json think. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_SQL_GENERATION_PROMPT_FILENAME` | `prompts/model_overrides/qwen3_5_9b/json_sql_generation_prompt...` | Optional | `prompts/model_overrides/qwen3_5_9b/json_sql_generation_prompt...` | Configuration value for agent model overrides qwen3 5 9b json sql generation prompt filename. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_DISCOVERY_TIMEOUT` | `480` | Optional | `480` | Timeout or duration control for agent model overrides qwen3 5 9b json discovery. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_SQL_GENERATION_TIMEOUT` | `480` | Optional | `480` | Timeout or duration control for agent model overrides qwen3 5 9b json sql generation. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_DISCOVERY_NUM_PREDICT` | `1024` | Optional | `1024` | Configuration value for agent model overrides qwen3 5 9b json discovery num predict. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_SQL_GENERATION_NUM_PREDICT` | `3072` | Optional | `3072` | Configuration value for agent model overrides qwen3 5 9b json sql generation num predict. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_STRUCTURED_TOP_K_TABLES` | `4` | Optional | `4` | Configuration value for agent model overrides qwen3 5 9b json structured top k tables. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_STRUCTURED_FIELD_LIMIT` | `16` | Optional | `16` | Configuration value for agent model overrides qwen3 5 9b json structured field limit. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_AUTO_FIELD_DETAILS_LIMIT` | `4` | Optional | `4` | Configuration value for agent model overrides qwen3 5 9b json auto field details limit. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_SQL_GENERATION_MAX_TOOL_RESULTS_CHARS` | `18000` | Optional | `18000` | Configuration value for agent model overrides qwen3 5 9b json sql generation max tool results chars. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__SKIP_MISSPELLING_CORRECTION` | `true` | Optional | `true` | Configuration value for agent model overrides qwen3 5 9b skip misspelling correction. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_THINK` | `false` | Optional | `false` | Configuration value for agent model overrides qwen3 14b json think. |
| `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__MISSPELLING_CORRECTION_TIMEOUT` | `300` | Optional | `300` | Timeout or duration control for agent model overrides qwen3 14b misspelling correction. |

## `api_server`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__API_SERVER__ENABLED` | `true` | Optional | `true` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__API_SERVER__HOST` | `0.0.0.0` | Optional | `0.0.0.0` | Host binding or upstream host for api server. |
| `CLOUD_DOG__API_SERVER__PORT` | `8083` | Optional | `8083` | Port for api server connections. |
| `CLOUD_DOG__API_SERVER__TLS` | `false` | Optional | `false` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__API_SERVER__API_KEY` | `<secret>` | Deployment dependent | `your-api-key` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__API_SERVER__CORS_ORIGINS` | `[]` | Optional | `<set as needed>` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__API_SERVER__REQUEST_TIMEOUT` | `300` | Optional | `300` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__API_SERVER__MAX_REQUEST_SIZE` | `10485760` | Optional | `10485760` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__API_SERVER__MAX_STARTUP_RETRIES` | `3` | Optional | `3` | Credential or authentication setting for the related subsystem. |

## `app`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__APP__ID` | `1` | Optional | `1` | Configuration value for app id. |
| `CLOUD_DOG__APP__SERVER_ID` | `${HOSTNAME:sql-agent-local}` | Optional | `${HOSTNAME:sql-agent-local}` | Configuration value for app server id. |
| `CLOUD_DOG__APP__VERSION` | `1.0.0` | Optional | `1.0.0` | Configuration value for app version. |
| `CLOUD_DOG__APP__TITLE` | `SQL Agent MCP Server` | Optional | `SQL Agent MCP Server` | Configuration value for app title. |
| `CLOUD_DOG__APP__DESCRIPTION` | `Natural Language SQL Agent with MCP, A2A, REST and Web interf...` | Optional | `Natural Language SQL Agent with MCP, A2A, REST and Web interf...` | Configuration value for app description. |
| `CLOUD_DOG__APP__SERVER_NAME` | `localhost` | Optional | `localhost` | Configuration value for app server name. |
| `CLOUD_DOG__APP__CERTIFICATE` | `certificates/cert.pem` | Optional | `certificates/cert.pem` | Configuration value for app certificate. |
| `CLOUD_DOG__APP__KEY` | `certificates/key.pem` | Optional | `your-api-key` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__APP__CERTIFICATE_CHAIN` | `certificates/certificate_chain.pem` | Optional | `certificates/certificate_chain.pem` | Configuration value for app certificate chain. |
| `CLOUD_DOG__APP__CACHEFOLDER` | `./cache` | Optional | `./cache` | Configuration value for app cachefolder. |

## `cache`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__CACHE__ENABLED` | `true` | Optional | `true` | Toggle for cache. |
| `CLOUD_DOG__CACHE__BACKEND` | `memory` | Optional | `memory` | Configuration value for cache backend. |
| `CLOUD_DOG__CACHE__TTL_SECONDS` | `3600` | Optional | `3600` | Timeout or duration control for cache ttl. |
| `CLOUD_DOG__CACHE__MAX_ENTRIES` | `1000` | Optional | `1000` | Configuration value for cache max entries. |

## `context`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__CONTEXT__ENABLED` | `true` | Optional | `true` | Toggle for context. |
| `CLOUD_DOG__CONTEXT__FILE` | `./cache/context.json` | Optional | `./data/service.dat` | Configuration value for context file. |
| `CLOUD_DOG__CONTEXT__CACHE_FILE` | `./cache/context.json` | Optional | `./cache/context.json` | Configuration value for context cache file. |
| `CLOUD_DOG__CONTEXT__AUTO_REFRESH` | `true` | Optional | `true` | Configuration value for context auto refresh. |
| `CLOUD_DOG__CONTEXT__BACKUP_DIR` | `./cache/` | Optional | `./cache/` | Configuration value for context backup dir. |
| `CLOUD_DOG__CONTEXT__BACKUP_RETENTION_DAYS` | `200` | Optional | `200` | Configuration value for context backup retention days. |
| `CLOUD_DOG__CONTEXT__BACKUP_KEEP_MINIMUM` | `5` | Optional | `5` | Configuration value for context backup keep minimum. |
| `CLOUD_DOG__CONTEXT__STATE_FILE` | `./cache/context_state.json` | Optional | `./cache/context_state.json` | Configuration value for context state file. |
| `CLOUD_DOG__CONTEXT__BUILD_LOCK_MAX_AGE_SECONDS` | `7200` | Optional | `7200` | Timeout or duration control for context build lock max age. |
| `CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED` | `true` | Optional | `true` | Toggle for context startup validation rebuild. |
| `CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__MAX_TABLES` | `10` | Optional | `10` | Configuration value for context startup validation rebuild max tables. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__SAMPLE_ROWS` | `10` | Optional | `10` | Configuration value for context enhancement sample rows. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__TARGET_SIZE_TOKENS` | `16000` | Deployment dependent | `your-secret-value` | Configuration value for context enhancement target size tokens. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__TEMPERATURE` | `0.1` | Optional | `0.1` | Configuration value for context enhancement temperature. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__NUM_CTX` | `32768` | Optional | `32768` | Configuration value for context enhancement num ctx. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__NUM_PREDICT` | `2048` | Optional | `2048` | Configuration value for context enhancement num predict. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__RETRY_MAX_NUM_PREDICT` | `4096` | Optional | `4096` | Configuration value for context enhancement retry max num predict. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__PARALLEL_TABLES` | `3` | Optional | `3` | Configuration value for context enhancement parallel tables. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_TIMEOUT` | `240` | Optional | `240` | Timeout or duration control for context enhancement llm. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__FORCE_JSON_OUTPUT` | `true` | Optional | `true` | Configuration value for context enhancement force json output. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__FORCE_THINK_FALSE` | `true` | Optional | `true` | Configuration value for context enhancement force think false. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_JSON_FORMAT` | `json` | Optional | `json` | Configuration value for context enhancement llm json format. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__METADATA_DESCRIPTION_MAX_CHARS` | `1200` | Optional | `1200` | Configuration value for context enhancement metadata description max chars. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GENERAL_DESCRIPTION_MAX_CHARS` | `4000` | Optional | `4000` | Configuration value for context enhancement general description max chars. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__METADATA_TEXT_MAX_CHARS` | `4000` | Optional | `4000` | Configuration value for context enhancement metadata text max chars. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_MIN_DESCRIPTION_CHARS` | `400` | Optional | `400` | Configuration value for context enhancement llm min description chars. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_MIN_KEYWORDS_COUNT` | `15` | Optional | `15` | Configuration value for context enhancement llm min keywords count. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_UPGRADE_TABLE_REGEX` | `.*` | Optional | `.*` | Configuration value for context enhancement llm upgrade table regex. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_TARGET_DESCRIPTION_CHARS` | `750` | Optional | `750` | Configuration value for context enhancement llm target description chars. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__FIELD_METADATA_TOPUP_MAX_ATTEMPTS` | `3` | Optional | `3` | Configuration value for context enhancement field metadata topup max attempts. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__FAIL_ON_QUALITY_MINIMUMS` | `false` | Optional | `false` | Configuration value for context enhancement fail on quality minimums. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__COUNTRY_NAME` | `country` | Optional | `country` | Configuration value for context enhancement column alias fixes country name. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__COUNTRYNAME` | `country` | Optional | `country` | Configuration value for context enhancement column alias fixes CountryName. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__COUNTRYNAME` | `country` | Optional | `country` | Configuration value for context enhancement column alias fixes countryname. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__PM25_CONCENTRATION` | `air_pollution` | Optional | `air_pollution` | Configuration value for context enhancement column alias fixes pm25 concentration. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__PM2_5_CONCENTRATION` | `air_pollution` | Optional | `air_pollution` | Configuration value for context enhancement column alias fixes pm2 5 concentration. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__ISO_ALPHA3` | `iso_code` | Optional | `iso_code` | Configuration value for context enhancement column alias fixes iso alpha3. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__REGION` | `country` | Optional | `country` | Configuration value for context enhancement column alias fixes region. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__ENABLED` | `true` | Optional | `true` | Toggle for context enhancement gap filling. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__LLM_ONLY` | `true` | Optional | `true` | Configuration value for context enhancement gap filling llm only. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__MIN_KEYWORDS` | `5` | Optional | `5` | Configuration value for context enhancement gap filling min keywords. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__MIN_TRIGGER_WORDS` | `5` | Optional | `5` | Configuration value for context enhancement gap filling min trigger words. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__TIMEOUT` | `240` | Optional | `240` | Timeout or duration control for context enhancement gap filling. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__NUM_PREDICT` | `2048` | Optional | `2048` | Configuration value for context enhancement gap filling num predict. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__RETRY_COUNT` | `3` | Optional | `3` | Configuration value for context enhancement gap filling retry count. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__RETRY_DELAY` | `2` | Optional | `2` | Configuration value for context enhancement gap filling retry delay. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__MAX_FORBIDDEN_LIST_SIZE` | `50` | Optional | `50` | Configuration value for context enhancement gap filling max forbidden list size. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__TARGET_KEYWORDS` | `10` | Optional | `10` | Configuration value for context enhancement gap filling target keywords. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__TARGET_TRIGGER_WORDS` | `10` | Optional | `10` | Configuration value for context enhancement gap filling target trigger words. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__MAX_ITERATIONS` | `5` | Optional | `5` | Configuration value for context enhancement gap filling max iterations. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__DESCRIPTION_MAX_LENGTH` | `800` | Optional | `800` | Configuration value for context enhancement gap filling description max length. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__FORBIDDEN_KEYWORDS_DISPLAY_LIMIT` | `40` | Optional | `40` | Configuration value for context enhancement gap filling forbidden keywords display limit. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__FORBIDDEN_TRIGGER_WORDS_DISPLAY_LIMIT` | `40` | Optional | `40` | Configuration value for context enhancement gap filling forbidden trigger words display limit. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__CURRENT_KEYWORDS_DISPLAY_LIMIT` | `15` | Optional | `15` | Configuration value for context enhancement gap filling current keywords display limit. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__CURRENT_TRIGGER_WORDS_DISPLAY_LIMIT` | `15` | Optional | `15` | Configuration value for context enhancement gap filling current trigger words display limit. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__INCLUDE_EXAMPLES` | `true` | Optional | `true` | Configuration value for context enhancement gap filling include examples. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__PROMPT_TEMPLATE` | `You are generating comprehensive search keywords and trigger ...` | Optional | `You are generating comprehensive search keywords and trigger ...` | Configuration value for context enhancement gap filling prompt template. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__EXAMPLE_KEYWORDS` | `EXAMPLES OF GOOD KEYWORD VARIATIONS:
- If table is about "con...` | Optional | `EXAMPLES OF GOOD KEYWORD VARIATIONS:
- If table is about "con...` | Configuration value for context enhancement gap filling example keywords. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__EXAMPLE_TRIGGER_WORDS` | `EXAMPLES OF GOOD TRIGGER_WORD VARIATIONS:
- "what percentage ...` | Optional | `EXAMPLES OF GOOD TRIGGER_WORD VARIATIONS:
- "what percentage ...` | Configuration value for context enhancement gap filling example trigger words. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__USE_SEMANTIC_SCORING` | `true` | Optional | `true` | Configuration value for context enhancement ambiguity resolution use semantic scoring. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__USE_LLM_TIE_BREAKER` | `false` | Optional | `false` | Configuration value for context enhancement ambiguity resolution use llm tie breaker. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__LLM_TIE_BREAKER_THRESHOLD` | `5` | Optional | `5` | Configuration value for context enhancement ambiguity resolution llm tie breaker threshold. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SEMANTIC_SIMILARITY_WEIGHT` | `0.3` | Optional | `0.3` | Configuration value for context enhancement ambiguity resolution semantic similarity weight. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__NAME_TOKEN_OVERLAP` | `10` | Deployment dependent | `your-secret-value` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__TITLE_MATCH` | `15` | Optional | `15` | Configuration value for context enhancement ambiguity resolution scoring weights title match. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__DESCRIPTION_MATCH` | `10` | Optional | `10` | Configuration value for context enhancement ambiguity resolution scoring weights description match. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__DESCRIPTION_PROXIMITY` | `5` | Optional | `5` | Configuration value for context enhancement ambiguity resolution scoring weights description proximity. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__KEYWORDS_MATCH` | `5` | Optional | `5` | Configuration value for context enhancement ambiguity resolution scoring weights keywords match. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__COLUMN_MATCH` | `3` | Optional | `3` | Configuration value for context enhancement ambiguity resolution scoring weights column match. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__SOURCE_MATCH` | `2` | Optional | `2` | Configuration value for context enhancement ambiguity resolution scoring weights source match. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__EXACT_KEYWORD` | `5` | Optional | `5` | Configuration value for context enhancement ambiguity resolution scoring weights exact keyword. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__TRIGGER_WORD_PART` | `2` | Optional | `2` | Configuration value for context enhancement ambiguity resolution scoring weights trigger word part. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__TRIGGER_WORD_WORD` | `1` | Optional | `1` | Configuration value for context enhancement ambiguity resolution scoring weights trigger word word. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__DESCRIPTION_LENGTH_BONUS` | `5` | Optional | `5` | Configuration value for context enhancement ambiguity resolution scoring weights description length bonus. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__TABLE_NAME_LENGTH_BONUS` | `3` | Optional | `3` | Configuration value for context enhancement ambiguity resolution scoring weights table name length bonus. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__LLM_TIE_BREAKER_PROMPT` | `Given the keyword/trigger_word: "{keyword}"
And these table d...` | Optional | `Given the keyword/trigger_word: "{keyword}"
And these table d...` | Configuration value for context enhancement ambiguity resolution llm tie breaker prompt. |
| `CLOUD_DOG__CONTEXT__ENHANCEMENT__REFINEMENT_PROMPT` | `You are a database documentation expert. Create a comprehensi...` | Optional | `You are a database documentation expert. Create a comprehensi...` | Configuration value for context enhancement refinement prompt. |
| `CLOUD_DOG__CONTEXT__SKIP_ON_STARTUP` | `false` | Optional | `false` | Configuration value for context skip on startup. |
| `CLOUD_DOG__CONTEXT__FORCE_REGENERATE` | `false` | Optional | `false` | Configuration value for context force regenerate. |

## `context_query_tool`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__CONTEXT_QUERY_TOOL__ENABLED` | `true` | Optional | `true` | Toggle for context query tool. |
| `CLOUD_DOG__CONTEXT_QUERY_TOOL__CONTEXT_FILE` | `./cache/context.json` | Optional | `./cache/context.json` | Configuration value for context query tool context file. |
| `CLOUD_DOG__CONTEXT_QUERY_TOOL__INCLUDE_IN_SYSTEM_PROMPT` | `true` | Optional | `true` | Configuration value for context query tool include in system prompt. |
| `CLOUD_DOG__CONTEXT_QUERY_TOOL__MAX_SEARCH_RESULTS` | `10` | Optional | `10` | Configuration value for context query tool max search results. |

## `db`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__DB__URI` | `${vault.dev.databases.sqlagent_mysql.uri || ''}` | Deployment dependent | `https://service.example.com` | Endpoint or connection URL for db. |
| `CLOUD_DOG__DB__SERVER_DB_URI` | `-` | Deployment dependent | `<set as needed>` | Endpoint or connection URL for db server db. |
| `CLOUD_DOG__DB__SERVER_DB` | `./database/server.db` | Optional | `./database/server.db` | Configuration value for db server db. |
| `CLOUD_DOG__DB__PURGE_MAX_AGE` | `30d` | Optional | `30d` | Configuration value for db purge max age. |
| `CLOUD_DOG__DB__PURGE_MAX_RECORDS` | `10000` | Optional | `10000` | Configuration value for db purge max records. |
| `CLOUD_DOG__DB__METADATA_TABLE` | `-` | Optional | `<set as needed>` | Configuration value for db metadata table. |
| `CLOUD_DOG__DB__METADATA_TEXT` | `-` | Optional | `<set as needed>` | Configuration value for db metadata text. |
| `CLOUD_DOG__DB__METADATA_URI` | `./private/metadata.md` | Deployment dependent | `./private/metadata.md` | Endpoint or connection URL for db metadata. |
| `CLOUD_DOG__DB__METADATA_MAX_CHARS` | `200000` | Optional | `200000` | Configuration value for db metadata max chars. |
| `CLOUD_DOG__DB__INCLUDE_TABLES` | `-` | Optional | `<set as needed>` | Configuration value for db include tables. |
| `CLOUD_DOG__DB__EXCLUDE_TABLES` | `metadata` | Optional | `metadata` | Configuration value for db exclude tables. |
| `CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT` | `0` | Optional | `0` | Configuration value for db include tables limit. |
| `CLOUD_DOG__DB__CONTEXT_TTL` | `2592000` | Optional | `2592000` | Configuration value for db context ttl. |
| `CLOUD_DOG__DB__CONTEXT_MAX_RECORDS` | `10` | Optional | `10` | Configuration value for db context max records. |
| `CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED` | `true` | Optional | `true` | Toggle for db field analysis. |
| `CLOUD_DOG__DB__FIELD_ANALYSIS_MAX_RECORDS` | `1000` | Optional | `1000` | Configuration value for db field analysis max records. |
| `CLOUD_DOG__DB__FIELD_ANALYSIS_MAX_VARCHAR_LENGTH` | `256` | Optional | `256` | Configuration value for db field analysis max varchar length. |
| `CLOUD_DOG__DB__FIELD_ANALYSIS_TIMEOUT_PER_FIELD` | `120` | Optional | `120` | Configuration value for db field analysis timeout per field. |
| `CLOUD_DOG__DB__FIELD_ANALYSIS_MAX_FIELDS` | `500` | Optional | `500` | Configuration value for db field analysis max fields. |
| `CLOUD_DOG__DB__MAX_DISTINCT_SCAN_ROWS` | `100000` | Optional | `100000` | Configuration value for db max distinct scan rows. |
| `CLOUD_DOG__DB__ANALYSIS_QUERY_TIMEOUT_SECONDS` | `10` | Optional | `10` | Timeout or duration control for db analysis query timeout. |

## `languages`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__LANGUAGES__DEFAULT` | `en` | Optional | `en` | Configuration value for languages default. |
| `CLOUD_DOG__LANGUAGES__PREBUILD` | `[]` | Optional | `<set as needed>` | Configuration value for languages prebuild. |
| `CLOUD_DOG__LANGUAGES__SUPPORTED` | `[]` | Optional | `<set as needed>` | Configuration value for languages supported. |
| `CLOUD_DOG__LANGUAGES__ENFORCE_BUILT` | `false` | Optional | `false` | Configuration value for languages enforce built. |
| `CLOUD_DOG__LANGUAGES__MIN_KEYWORDS` | `5` | Optional | `5` | Configuration value for languages min keywords. |
| `CLOUD_DOG__LANGUAGES__MIN_TRIGGER_WORDS` | `5` | Optional | `5` | Configuration value for languages min trigger words. |
| `CLOUD_DOG__LANGUAGES__PREBUILD_NUM_PREDICT` | `768` | Optional | `768` | Configuration value for languages prebuild num predict. |
| `CLOUD_DOG__LANGUAGES__PREBUILD_SOURCE_DESCRIPTION_MAX_CHARS` | `800` | Optional | `800` | Configuration value for languages prebuild source description max chars. |
| `CLOUD_DOG__LANGUAGES__PREBUILD_OUTPUT_DESCRIPTION_MAX_CHARS` | `600` | Optional | `600` | Configuration value for languages prebuild output description max chars. |
| `CLOUD_DOG__LANGUAGES__PREBUILD_FORCE_THINK_FALSE` | `true` | Optional | `true` | Configuration value for languages prebuild force think false. |
| `CLOUD_DOG__LANGUAGES__PREBUILD_SOURCE_FALLBACK_ENABLED` | `false` | Optional | `false` | Toggle for languages prebuild source fallback. |
| `CLOUD_DOG__LANGUAGES__PREBUILD_SOURCE_FALLBACK_ONLY` | `false` | Optional | `false` | Configuration value for languages prebuild source fallback only. |

## `learning`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__LEARNING__ENABLED` | `false` | Optional | `false` | Toggle for learning. |
| `CLOUD_DOG__LEARNING__CACHE_DIR` | `./cache` | Optional | `./cache` | Configuration value for learning cache dir. |
| `CLOUD_DOG__LEARNING__MAX_SIZE_MB` | `5.0` | Optional | `5.0` | Configuration value for learning max size mb. |
| `CLOUD_DOG__LEARNING__MAX_CONTEXT_CHARS` | `500` | Optional | `500` | Configuration value for learning max context chars. |
| `CLOUD_DOG__LEARNING__MAX_EXAMPLES` | `2` | Optional | `2` | Configuration value for learning max examples. |

## `llm`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__LLM__PROVIDER` | `${vault.dev.models.ollama_qwen3_14b_llm2.provider || 'ollama'}` | Optional | `${vault.dev.models.ollama_qwen3_14b_llm2.provider || 'ollama'}` | Configuration value for llm provider. |
| `CLOUD_DOG__LLM__BASE_URL` | `${vault.dev.models.ollama_qwen3_14b_llm2.base_url || 'http://...` | Deployment dependent | `${vault.dev.models.ollama_qwen3_14b_llm2.base_url || 'http://...` | Endpoint or connection URL for llm base. |
| `CLOUD_DOG__LLM__MODEL` | `${vault.dev.models.ollama_qwen3_14b_llm2.model || ''}` | Optional | `${vault.dev.models.ollama_qwen3_14b_llm2.model || ''}` | Configuration value for llm model. |
| `CLOUD_DOG__LLM__TEMPERATURE` | `0.2` | Optional | `0.2` | Configuration value for llm temperature. |
| `CLOUD_DOG__LLM__TOP_P` | `0.9` | Optional | `0.9` | Configuration value for llm top p. |
| `CLOUD_DOG__LLM__TOP_K` | `40` | Optional | `40` | Configuration value for llm top k. |
| `CLOUD_DOG__LLM__REPEAT_PENALTY` | `1.1` | Optional | `1.1` | Configuration value for llm repeat penalty. |
| `CLOUD_DOG__LLM__MIROSTAT` | `0` | Optional | `0` | Configuration value for llm mirostat. |
| `CLOUD_DOG__LLM__MIROSTAT_TAU` | `5.0` | Optional | `5.0` | Configuration value for llm mirostat tau. |
| `CLOUD_DOG__LLM__MIROSTAT_ETA` | `0.1` | Optional | `0.1` | Configuration value for llm mirostat eta. |
| `CLOUD_DOG__LLM__SEED` | `-` | Optional | `<set as needed>` | Configuration value for llm seed. |
| `CLOUD_DOG__LLM__MAX_TOKENS` | `32768` | Deployment dependent | `your-secret-value` | Configuration value for llm max tokens. |
| `CLOUD_DOG__LLM__NUM_PREDICT` | `32768` | Optional | `32768` | Configuration value for llm num predict. |
| `CLOUD_DOG__LLM__NUM_CTX` | `32768` | Optional | `32768` | Configuration value for llm num ctx. |
| `CLOUD_DOG__LLM__CONTEXT_WINDOW` | `32768` | Optional | `32768` | Configuration value for llm context window. |
| `CLOUD_DOG__LLM__STOP` | `[]` | Optional | `<set as needed>` | Configuration value for llm stop. |
| `CLOUD_DOG__LLM__FORMAT` | `-` | Optional | `<set as needed>` | Configuration value for llm format. |
| `CLOUD_DOG__LLM__THINK` | `-` | Optional | `<set as needed>` | Configuration value for llm think. |
| `CLOUD_DOG__LLM__QUERY_FLOW_MODE` | `direct` | Optional | `direct` | Configuration value for llm query flow mode. |
| `CLOUD_DOG__LLM__RETRY_COUNT` | `3` | Optional | `3` | Configuration value for llm retry count. |
| `CLOUD_DOG__LLM__RETRY_DELAY` | `2` | Optional | `2` | Configuration value for llm retry delay. |
| `CLOUD_DOG__LLM__TIMEOUT` | `240` | Optional | `240` | Timeout or duration control for llm. |
| `CLOUD_DOG__LLM__FREQUENCY_PENALTY` | `0` | Optional | `0` | Configuration value for llm frequency penalty. |
| `CLOUD_DOG__LLM__PRESENCE_PENALTY` | `0` | Optional | `0` | Configuration value for llm presence penalty. |
| `CLOUD_DOG__LLM__STREAM` | `false` | Optional | `false` | Configuration value for llm stream. |
| `CLOUD_DOG__LLM__N` | `1` | Optional | `1` | Configuration value for llm n. |
| `CLOUD_DOG__LLM__KEY` | `${vault.dev.models.ollama_qwen3_14b_llm2.api_key || ''}` | Optional | `your-api-key` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__LLM__AUTO_PULL` | `false` | Optional | `false` | Configuration value for llm auto pull. |
| `CLOUD_DOG__LLM__IGNORE_TLS` | `false` | Optional | `false` | Configuration value for llm ignore tls. |
| `CLOUD_DOG__LLM__STARTUP_TIMEOUT` | `120` | Optional | `120` | Timeout or duration control for llm startup. |
| `CLOUD_DOG__LLM__QUERY_TIMEOUT` | `480` | Optional | `480` | Timeout or duration control for llm query. |
| `CLOUD_DOG__LLM__TOOL_CALLING_FORMAT` | `auto` | Optional | `auto` | Configuration value for llm tool calling format. |

## `log`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__LOG__LEVEL` | `INFO` | Optional | `INFO` | Configuration value for log level. |
| `CLOUD_DOG__LOG__CONSOLE` | `true` | Optional | `true` | Configuration value for log console. |
| `CLOUD_DOG__LOG__INSTANCE_ID` | `${HOSTNAME:sql-agent-local}` | Optional | `${HOSTNAME:sql-agent-local}` | Configuration value for log instance id. |
| `CLOUD_DOG__LOG__SERVICE_INSTANCE` | `${HOSTNAME:sql-agent-local}` | Optional | `${HOSTNAME:sql-agent-local}` | Configuration value for log service instance. |
| `CLOUD_DOG__LOG__ENVIRONMENT` | `${CLOUD_DOG_ENVIRONMENT:dev}` | Optional | `${CLOUD_DOG_ENVIRONMENT:dev}` | Configuration value for log environment. |
| `CLOUD_DOG__LOG__FORMAT` | `standard` | Optional | `standard` | Configuration value for log format. |
| `CLOUD_DOG__LOG__DUMP_CONFIG` | `false` | Optional | `false` | Configuration value for log dump config. |
| `CLOUD_DOG__LOG__API_SERVER_LOG` | `./logs/api_server.log` | Optional | `./logs/api_server.log` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__LOG__WEB_SERVER_LOG` | `./logs/web_server.log` | Optional | `./logs/web_server.log` | Configuration value for log web server log. |
| `CLOUD_DOG__LOG__MCP_SERVER_LOG` | `./logs/mcp_server.log` | Optional | `./logs/mcp_server.log` | Configuration value for log mcp server log. |
| `CLOUD_DOG__LOG__A2A_SERVER_LOG` | `./logs/a2a_server.log` | Optional | `./logs/a2a_server.log` | Configuration value for log a2a server log. |
| `CLOUD_DOG__LOG__AUDIT_ENABLED` | `true` | Optional | `true` | Toggle for log audit. |
| `CLOUD_DOG__LOG__AUDIT_LOG_FILE` | `./logs/audit.log.jsonl` | Optional | `./logs/audit.log.jsonl` | Configuration value for log audit log file. |
| `CLOUD_DOG__LOG__ENABLE_ACCESS_LOG` | `false` | Optional | `false` | Configuration value for log enable access log. |
| `CLOUD_DOG__LOG__MAX_BYTES` | `10485760` | Optional | `10485760` | Configuration value for log max bytes. |
| `CLOUD_DOG__LOG__BACKUP_COUNT` | `10` | Optional | `10` | Configuration value for log backup count. |
| `CLOUD_DOG__LOG__COMPRESS` | `true` | Optional | `true` | Configuration value for log compress. |
| `CLOUD_DOG__LOG__ROTATION_TYPE` | `size` | Optional | `size` | Configuration value for log rotation type. |
| `CLOUD_DOG__LOG__RETENTION_DAYS` | `30` | Optional | `30` | Configuration value for log retention days. |
| `CLOUD_DOG__LOG__RETENTION__HOT_DAYS` | `14` | Optional | `14` | Configuration value for log retention hot days. |
| `CLOUD_DOG__LOG__RETENTION__COLD_DAYS` | `60` | Optional | `60` | Configuration value for log retention cold days. |
| `CLOUD_DOG__LOG__RETENTION__ARCHIVE_FORMAT` | `gz` | Optional | `gz` | Configuration value for log retention archive format. |
| `CLOUD_DOG__LOG__INTEGRITY__ENABLED` | `true` | Optional | `true` | Toggle for log integrity. |
| `CLOUD_DOG__LOG__INTEGRITY__INTERVAL_SECONDS` | `300` | Optional | `300` | Timeout or duration control for log integrity interval. |
| `CLOUD_DOG__LOG__INTEGRITY__LOG_FILE` | `./logs/audit-integrity.log` | Optional | `./logs/audit-integrity.log` | Configuration value for log integrity log file. |
| `CLOUD_DOG__LOG__INTEGRITY__HASH_ALGORITHM` | `sha256` | Optional | `sha256` | Configuration value for log integrity hash algorithm. |
| `CLOUD_DOG__LOG__ROTATION__MODE` | `size` | Optional | `size` | Configuration value for log rotation mode. |
| `CLOUD_DOG__LOG__ROTATION__MAX_BYTES` | `10485760` | Optional | `10485760` | Configuration value for log rotation max bytes. |
| `CLOUD_DOG__LOG__ROTATION__BACKUP_COUNT` | `10` | Optional | `10` | Configuration value for log rotation backup count. |
| `CLOUD_DOG__LOG__ROTATION__WHEN` | `midnight` | Optional | `midnight` | Configuration value for log rotation when. |
| `CLOUD_DOG__LOG__ROTATION__INTERVAL` | `1` | Optional | `1` | Configuration value for log rotation interval. |
| `CLOUD_DOG__LOG__ROTATION__COMPRESS` | `true` | Optional | `true` | Configuration value for log rotation compress. |

## `mcp_server`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__MCP_SERVER__ENABLED` | `true` | Optional | `true` | Toggle for mcp server. |
| `CLOUD_DOG__MCP_SERVER__TRANSPORT` | `legacy_sse` | Optional | `legacy_sse` | Configuration value for mcp server transport. |
| `CLOUD_DOG__MCP_SERVER__PORT` | `8081` | Optional | `8081` | Port for mcp server connections. |
| `CLOUD_DOG__MCP_SERVER__HOST` | `0.0.0.0` | Optional | `0.0.0.0` | Host binding or upstream host for mcp server. |
| `CLOUD_DOG__MCP_SERVER__TLS` | `false` | Optional | `false` | Configuration value for mcp server tls. |
| `CLOUD_DOG__MCP_SERVER__REQUIRE_CLIENT_API_KEY` | `true` | Deployment dependent | `your-api-key` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__MCP_SERVER__CLIENT_API_KEY_HEADER` | `<secret>` | Deployment dependent | `your-api-key` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__MCP_SERVER__PROXY_VERIFY_TLS` | `true` | Optional | `true` | Configuration value for mcp server proxy verify tls. |
| `CLOUD_DOG__MCP_SERVER__HEALTHCHECK_TIMEOUT_SECONDS` | `5` | Optional | `5` | Timeout or duration control for mcp server healthcheck timeout. |
| `CLOUD_DOG__MCP_SERVER__POLL_INTERVAL_SECONDS` | `2` | Optional | `2` | Timeout or duration control for mcp server poll interval. |
| `CLOUD_DOG__MCP_SERVER__MAX_STARTUP_RETRIES` | `3` | Optional | `3` | Configuration value for mcp server max startup retries. |
| `CLOUD_DOG__MCP_SERVER__NAME` | `sql-agent-mcp` | Optional | `sql-agent-mcp` | Configuration value for mcp server name. |
| `CLOUD_DOG__MCP_SERVER__VERSION` | `1.0.0` | Optional | `1.0.0` | Configuration value for mcp server version. |
| `CLOUD_DOG__MCP_SERVER__API_BASE_URL` | `http://localhost:8083` | Deployment dependent | `http://localhost:8083` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__MCP_SERVER__API_KEY` | `<secret>` | Deployment dependent | `your-api-key` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__MCP_SERVER__REQUEST_TIMEOUT` | `480` | Optional | `480` | Timeout or duration control for mcp server request. |
| `CLOUD_DOG__MCP_SERVER__MAX_CONCURRENT_REQUESTS` | `5` | Optional | `5` | Configuration value for mcp server max concurrent requests. |
| `CLOUD_DOG__MCP_SERVER__MAX_RETRIES` | `3` | Optional | `3` | Configuration value for mcp server max retries. |

## `query`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__QUERY__LOG_RESPONSE` | `true` | Optional | `true` | Configuration value for query log response. |
| `CLOUD_DOG__QUERY__RESPONSE_LOG_MAX_CHARS` | `1000` | Optional | `1000` | Configuration value for query response log max chars. |
| `CLOUD_DOG__QUERY__SAVE_RESPONSES` | `true` | Optional | `true` | Configuration value for query save responses. |
| `CLOUD_DOG__QUERY__RESPONSES_FOLDER` | `./query_responses` | Optional | `./query_responses` | Configuration value for query responses folder. |
| `CLOUD_DOG__QUERY__PROGRESS_LOG_INTERVAL` | `10` | Optional | `10` | Configuration value for query progress log interval. |
| `CLOUD_DOG__QUERY__MAX_CONCURRENT` | `3` | Optional | `3` | Configuration value for query max concurrent. |
| `CLOUD_DOG__QUERY__AUTO_RETRY_ON_ERROR` | `true` | Optional | `true` | Configuration value for query auto retry on error. |
| `CLOUD_DOG__QUERY__AUTO_RETRY_MAX_ATTEMPTS` | `3` | Optional | `3` | Configuration value for query auto retry max attempts. |

## `search`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__SEARCH__LANGUAGE` | `en` | Optional | `en` | Configuration value for search language. |
| `CLOUD_DOG__SEARCH__STEMMING_ENABLED` | `true` | Optional | `true` | Toggle for search stemming. |
| `CLOUD_DOG__SEARCH__LLM_FALLBACK_ENABLED` | `true` | Optional | `true` | Toggle for search llm fallback. |
| `CLOUD_DOG__SEARCH__LLM_FALLBACK_THRESHOLD` | `10.0` | Optional | `10.0` | Configuration value for search llm fallback threshold. |
| `CLOUD_DOG__SEARCH__CACHE_LLM_RESULTS` | `true` | Optional | `true` | Configuration value for search cache llm results. |

## `test`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__TEST__TIMEOUT` | `480` | Optional | `480` | Timeout or duration control for test. |
| `CLOUD_DOG__TEST__LOG_LINES` | `100` | Optional | `100` | Configuration value for test log lines. |
| `CLOUD_DOG__TEST__PERFORMANCE__OPERATION_TIMEOUT_SECONDS` | `20` | Optional | `20` | Timeout or duration control for test performance operation timeout. |
| `CLOUD_DOG__TEST__PERFORMANCE__MAX_AVG_LATENCY_SECONDS` | `3` | Optional | `3` | Timeout or duration control for test performance max avg latency. |
| `CLOUD_DOG__TEST__PERFORMANCE__MAX_P95_LATENCY_SECONDS` | `8` | Optional | `8` | Timeout or duration control for test performance max p95 latency. |
| `CLOUD_DOG__TEST__LOAD__CONCURRENCY` | `3` | Optional | `3` | Configuration value for test load concurrency. |
| `CLOUD_DOG__TEST__LOAD__ITERATIONS` | `10` | Optional | `10` | Configuration value for test load iterations. |
| `CLOUD_DOG__TEST__SOAK__SECONDS` | `30` | Optional | `30` | Timeout or duration control for test soak. |
| `CLOUD_DOG__TEST__SOAK__INTERVAL_SECONDS` | `5` | Optional | `5` | Timeout or duration control for test soak interval. |
| `CLOUD_DOG__TEST__MCP__SSE_FIRST_EVENT_TIMEOUT_SECONDS` | `5` | Optional | `5` | Timeout or duration control for test mcp sse first event timeout. |
| `CLOUD_DOG__TEST__MCP__CHURN_CONNECTIONS` | `10` | Optional | `10` | Configuration value for test mcp churn connections. |
| `CLOUD_DOG__TEST__MCP__LONG_QUERY_QUESTION` | `Compare two countries on one public metric using the latest a...` | Optional | `Compare two countries on one public metric using the latest a...` | Configuration value for test mcp long query question. |
| `CLOUD_DOG__TEST__A2A__CHURN_CONNECTIONS` | `10` | Optional | `10` | Configuration value for test a2a churn connections. |
| `CLOUD_DOG__TEST__LLM__SMOKE__RUN_IN_UT` | `false` | Optional | `false` | Configuration value for test llm smoke run in ut. |
| `CLOUD_DOG__TEST__LLM__SMOKE__QUESTIONS` | `["Return exactly 5 rows with a text label and one numeric score in the latest available year.", "Show 5 rows with a text...` | Optional | `<set as needed>` | Configuration value for test llm smoke questions. |
| `CLOUD_DOG__TEST__LLM__SMOKE__MIN_THINKING_LENGTH` | `120` | Optional | `120` | Configuration value for test llm smoke min thinking length. |
| `CLOUD_DOG__TEST__LLM__SMOKE__MIN_ANSWER_LENGTH` | `120` | Optional | `120` | Configuration value for test llm smoke min answer length. |
| `CLOUD_DOG__TEST__LLM__SMOKE__MIN_ROWS` | `1` | Optional | `1` | Configuration value for test llm smoke min rows. |
| `CLOUD_DOG__TEST__LLM__SMOKE__REQUIRE_SQL` | `true` | Optional | `true` | Configuration value for test llm smoke require sql. |
| `CLOUD_DOG__TEST__LLM__SMOKE__REQUIRE_TOOL_EVIDENCE` | `true` | Optional | `true` | Configuration value for test llm smoke require tool evidence. |
| `CLOUD_DOG__TEST__LLM__SMOKE__TOOL_EVIDENCE_PHRASES` | `["PHASE 2 - TOOL EXECUTION", "structured_context_search"]` | Optional | `<set as needed>` | Configuration value for test llm smoke tool evidence phrases. |
| `CLOUD_DOG__TEST__LLM__SMOKE__PROMPT_TERM_MIN_LENGTH` | `14` | Optional | `14` | Configuration value for test llm smoke prompt term min length. |
| `CLOUD_DOG__TEST__LLM__SMOKE__REQUEST_TIMEOUT` | `60` | Optional | `60` | Timeout or duration control for test llm smoke request. |
| `CLOUD_DOG__TEST__LLM__SMOKE__JOB_TIMEOUT` | `600` | Optional | `600` | Timeout or duration control for test llm smoke job. |
| `CLOUD_DOG__TEST__LLM__SMOKE__POLL_INTERVAL` | `2` | Optional | `2` | Configuration value for test llm smoke poll interval. |
| `CLOUD_DOG__TEST__LLM__SMOKE__CONTEXT_TIMEOUT` | `60` | Optional | `60` | Timeout or duration control for test llm smoke context. |
| `CLOUD_DOG__TEST__LLM__SMOKE__READY_TIMEOUT` | `300` | Optional | `300` | Timeout or duration control for test llm smoke ready. |
| `CLOUD_DOG__TEST__LLM__SMOKE__READY_POLL_INTERVAL` | `2` | Optional | `2` | Configuration value for test llm smoke ready poll interval. |
| `CLOUD_DOG__TEST__LLM__SMOKE__READY_REQUEST_TIMEOUT` | `10` | Optional | `10` | Timeout or duration control for test llm smoke ready request. |
| `CLOUD_DOG__TEST__LLM__SMOKE__EXPECTED_TABLE_COUNTS` | `["10", "48"]` | Optional | `<set as needed>` | Configuration value for test llm smoke expected table counts. |
| `CLOUD_DOG__TEST__LLM__SMOKE__QUERY_ATTEMPTS` | `1` | Optional | `1` | Configuration value for test llm smoke query attempts. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__QUESTIONS` | `["Which 5 countries have the highest corruption perception scores in the latest available year?", "Which 5 countries hav...` | Optional | `<set as needed>` | Configuration value for test llm equivalence questions. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__REQUEST_TIMEOUT` | `60` | Optional | `60` | Timeout or duration control for test llm equivalence request. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__POLL_INTERVAL` | `2` | Optional | `2` | Configuration value for test llm equivalence poll interval. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__RESULT_TIMEOUT` | `120` | Optional | `120` | Timeout or duration control for test llm equivalence result. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__CONTEXT_TIMEOUT` | `60` | Optional | `60` | Timeout or duration control for test llm equivalence context. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__PROMPT_TERM_MIN_LENGTH` | `14` | Optional | `14` | Configuration value for test llm equivalence prompt term min length. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__SERVER_CONTROL_CONFLICT_MARKERS` | `["Use 'force-stop api'", "address already in use", "port 8040 occupied", "port 8040", "occupied by PID"]` | Optional | `<set as needed>` | Configuration value for test llm equivalence server control conflict markers. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__NUMERIC_PRECISION` | `6` | Optional | `6` | Configuration value for test llm equivalence numeric precision. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__ROW_VALUE_MODE` | `label_numeric` | Optional | `label_numeric` | Configuration value for test llm equivalence row value mode. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__MAX_VALUES` | `2` | Optional | `2` | Configuration value for test llm equivalence max values. |
| `CLOUD_DOG__TEST__LLM__EQUIVALENCE__QUERY_ATTEMPTS` | `1` | Optional | `1` | Configuration value for test llm equivalence query attempts. |
| `CLOUD_DOG__TEST__QUALITY__EXPECTED_TABLE_COUNT` | `48` | Optional | `48` | Configuration value for test quality expected table count. |
| `CLOUD_DOG__TEST__QUALITY__MIN_DISTINCT_2` | `0.55` | Optional | `0.55` | Configuration value for test quality min distinct 2. |
| `CLOUD_DOG__TEST__QUALITY__MIN_DISTINCT_3` | `0.85` | Optional | `0.85` | Configuration value for test quality min distinct 3. |
| `CLOUD_DOG__TEST__QUALITY__MIN_DISTINCT_4` | `0.95` | Optional | `0.95` | Configuration value for test quality min distinct 4. |
| `CLOUD_DOG__TEST__QUALITY__MIN_DESCRIPTION_CHARS` | `400` | Optional | `400` | Configuration value for test quality min description chars. |
| `CLOUD_DOG__TEST__QUALITY__MIN_KEYWORDS_COUNT` | `5` | Optional | `5` | Configuration value for test quality min keywords count. |
| `CLOUD_DOG__TEST__QUALITY__MIN_TRIGGER_WORDS_COUNT` | `5` | Optional | `5` | Configuration value for test quality min trigger words count. |
| `CLOUD_DOG__TEST__QUALITY__MIN_STRUCTURAL_SCORE` | `1.0` | Optional | `1.0` | Configuration value for test quality min structural score. |
| `CLOUD_DOG__TEST__QUALITY__MIN_DATABASE_DESCRIPTION_CHARS` | `200` | Optional | `200` | Configuration value for test quality min database description chars. |
| `CLOUD_DOG__TEST__QUALITY__MIN_DATABASE_SCOPE_CHARS` | `200` | Optional | `200` | Configuration value for test quality min database scope chars. |
| `CLOUD_DOG__TEST__QUALITY__MIN_DATABASE_KEYWORDS` | `10` | Optional | `10` | Configuration value for test quality min database keywords. |
| `CLOUD_DOG__TEST__QUALITY__MIN_DATABASE_THEMES` | `3` | Optional | `3` | Configuration value for test quality min database themes. |
| `CLOUD_DOG__TEST__QUALITY__MIN_DATABASE_USE_CASES` | `3` | Optional | `3` | Configuration value for test quality min database use cases. |
| `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_GENERAL_LEN` | `200` | Optional | `200` | Configuration value for test quality min system general len. |
| `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_TABLES_LEN` | `1000` | Optional | `1000` | Configuration value for test quality min system tables len. |
| `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_GENERAL_DISTINCT_2` | `0.3` | Optional | `0.3` | Configuration value for test quality min system general distinct 2. |
| `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_GENERAL_DISTINCT_3` | `0.5` | Optional | `0.5` | Configuration value for test quality min system general distinct 3. |
| `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_GENERAL_DISTINCT_4` | `0.7` | Optional | `0.7` | Configuration value for test quality min system general distinct 4. |
| `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_TABLES_DISTINCT_2` | `0.3` | Optional | `0.3` | Configuration value for test quality min system tables distinct 2. |
| `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_TABLES_DISTINCT_3` | `0.5` | Optional | `0.5` | Configuration value for test quality min system tables distinct 3. |
| `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_TABLES_DISTINCT_4` | `0.7` | Optional | `0.7` | Configuration value for test quality min system tables distinct 4. |
| `CLOUD_DOG__TEST__QUALITY__REBUILD_TIMEOUT` | `600` | Optional | `600` | Timeout or duration control for test quality rebuild. |
| `CLOUD_DOG__TEST__QUALITY__REBUILD_REQUEST_TIMEOUT` | `120` | Optional | `120` | Timeout or duration control for test quality rebuild request. |
| `CLOUD_DOG__TEST__QUALITY__REBUILD_MAX_TABLES` | `6` | Optional | `6` | Configuration value for test quality rebuild max tables. |
| `CLOUD_DOG__TEST__QUALITY__BASELINE_PATH` | `test_results/IT2.17_context_quality_baseline_local.json` | Optional | `test_results/IT2.17_context_quality_baseline_local.json` | Configuration value for test quality baseline path. |
| `CLOUD_DOG__TEST__QUALITY__BASELINE_WRITE` | `false` | Optional | `false` | Configuration value for test quality baseline write. |
| `CLOUD_DOG__TEST__QUALITY__BASELINE_TOLERANCE` | `0.2` | Optional | `0.2` | Configuration value for test quality baseline tolerance. |
| `CLOUD_DOG__TEST__QUALITY__FORBIDDEN_PHRASES` | `["contains structured data for analysis", "provides structured columns for analysis", "table provides structured columns...` | Optional | `<set as needed>` | Configuration value for test quality forbidden phrases. |
| `CLOUD_DOG__TEST__IT2_18__REBUILD_READY_TIMEOUT` | `300` | Optional | `300` | Timeout or duration control for test it2 18 rebuild ready. |

## `tls`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__TLS__ENABLED` | `false` | Optional | `false` | Toggle for tls. |

## `web_server`

| Variable | Default | Required | Example | Description |
|----------|---------|----------|---------|-------------|
| `CLOUD_DOG__WEB_SERVER__ENABLED` | `true` | Optional | `true` | Toggle for web server. |
| `CLOUD_DOG__WEB_SERVER__HOST` | `0.0.0.0` | Optional | `0.0.0.0` | Host binding or upstream host for web server. |
| `CLOUD_DOG__WEB_SERVER__PORT` | `8080` | Optional | `8080` | Port for web server connections. |
| `CLOUD_DOG__WEB_SERVER__TLS` | `false` | Optional | `false` | Configuration value for web server tls. |
| `CLOUD_DOG__WEB_SERVER__MAX_STARTUP_RETRIES` | `3` | Optional | `3` | Configuration value for web server max startup retries. |
| `CLOUD_DOG__WEB_SERVER__USERNAME` | `${vault.dev.services.sqlagent0.web_username || 'admin'}` | Optional | `service-admin` | Configuration value for web server username. |
| `CLOUD_DOG__WEB_SERVER__PASSWORD` | `<secret>` | Deployment dependent | `your-secure-password` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__WEB_SERVER__API_BASE_URL` | `http://localhost:8083` | Deployment dependent | `http://localhost:8083` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__WEB_SERVER__SPA_DIST_DIR` | `../cloud-dog-ai-ui-monorepo/apps/sql-agent/dist` | Optional | `../cloud-dog-ai-ui-monorepo/apps/sql-agent/dist` | Configuration value for web server spa dist dir. |
| `CLOUD_DOG__WEB_SERVER__A2A_PROXY_URL` | `ws://localhost:8082` | Deployment dependent | `ws://localhost:8082` | Endpoint or connection URL for web server a2a proxy. |
| `CLOUD_DOG__WEB_SERVER__A2A_PROXY_VERIFY_TLS` | `true` | Optional | `true` | Configuration value for web server a2a proxy verify tls. |
| `CLOUD_DOG__WEB_SERVER__A2A_PROXY_API_KEY` | `<secret>` | Deployment dependent | `your-api-key` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__WEB_SERVER__MCP_PROXY_URL` | `http://localhost:8081` | Deployment dependent | `http://localhost:8081` | Endpoint or connection URL for web server mcp proxy. |
| `CLOUD_DOG__WEB_SERVER__MCP_PROXY_VERIFY_TLS` | `true` | Optional | `true` | Configuration value for web server mcp proxy verify tls. |
| `CLOUD_DOG__WEB_SERVER__MCP_PROXY_API_KEY` | `<secret>` | Deployment dependent | `your-api-key` | Credential or authentication setting for the related subsystem. |
| `CLOUD_DOG__WEB_SERVER__MCP_PROXY_TIMEOUT_SECONDS` | `480` | Optional | `480` | Timeout or duration control for web server mcp proxy timeout. |
| `CLOUD_DOG__WEB_SERVER__SESSION_MAX_AGE` | `1800` | Optional | `1800` | Configuration value for web server session max age. |
| `CLOUD_DOG__WEB_SERVER__SESSION_TIMEOUT` | `1800` | Optional | `1800` | Timeout or duration control for web server session. |
| `CLOUD_DOG__WEB_SERVER__CORS_ORIGINS` | `["http://localhost:8080", "http://127.0.0.1:8080"]` | Optional | `<set as needed>` | Configuration value for web server cors origins. |
| `CLOUD_DOG__WEB_SERVER__STATUS_REFRESH_INTERVAL` | `10000` | Optional | `10000` | Configuration value for web server status refresh interval. |
| `CLOUD_DOG__WEB_SERVER__JOBS_REFRESH_INTERVAL` | `10000` | Optional | `10000` | Configuration value for web server jobs refresh interval. |
| `CLOUD_DOG__WEB_SERVER__CONNECTION_CHECK_INTERVAL` | `5000` | Optional | `5000` | Configuration value for web server connection check interval. |

## Vault Support

| Variable | Purpose | Example |
|----------|---------|---------|
| `VAULT_ADDR` | Vault server URL when using secret-backed config resolution. | `https://your-vault-server` |
| `VAULT_TOKEN` | Token-based authentication for Vault when applicable. | `your-vault-token` |
| `VAULT_MOUNT_POINT` | Secret mount used by your Vault deployment. | `secret` |
| `VAULT_CONFIG_PATH` | Config path holding service settings. | `services/your-service` |
