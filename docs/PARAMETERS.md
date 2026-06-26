---
template-id: T-PAR
template-version: 1.0
applies-to: docs/PARAMETERS.md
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

# Parameters

This reference is generated from `defaults.yaml`. Each key can be overridden by the corresponding environment variable.

## `a2a_server`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `a2a_server.enabled` | `true` | `CLOUD_DOG__A2A_SERVER__ENABLED` | Toggle for a2a server. |
| `a2a_server.port` | `8082` | `CLOUD_DOG__A2A_SERVER__PORT` | Port for a2a server connections. |
| `a2a_server.host` | `0.0.0.0` | `CLOUD_DOG__A2A_SERVER__HOST` | Host binding or upstream host for a2a server. |
| `a2a_server.tls` | `false` | `CLOUD_DOG__A2A_SERVER__TLS` | Configuration value for a2a server tls. |
| `a2a_server.require_client_api_key` | `true` | `CLOUD_DOG__A2A_SERVER__REQUIRE_CLIENT_API_KEY` | Credential or authentication setting for the related subsystem. |
| `a2a_server.client_api_key_header` | `<secret>` | `CLOUD_DOG__A2A_SERVER__CLIENT_API_KEY_HEADER` | Credential or authentication setting for the related subsystem. |
| `a2a_server.proxy_verify_tls` | `true` | `CLOUD_DOG__A2A_SERVER__PROXY_VERIFY_TLS` | Configuration value for a2a server proxy verify tls. |
| `a2a_server.healthcheck_timeout_seconds` | `5` | `CLOUD_DOG__A2A_SERVER__HEALTHCHECK_TIMEOUT_SECONDS` | Timeout or duration control for a2a server healthcheck timeout. |
| `a2a_server.api_base_url` | `http://localhost:8083` | `CLOUD_DOG__A2A_SERVER__API_BASE_URL` | Credential or authentication setting for the related subsystem. |
| `a2a_server.request_timeout` | `480` | `CLOUD_DOG__A2A_SERVER__REQUEST_TIMEOUT` | Timeout or duration control for a2a server request. |
| `a2a_server.max_retries` | `3` | `CLOUD_DOG__A2A_SERVER__MAX_RETRIES` | Configuration value for a2a server max retries. |
| `a2a_server.poll_interval_seconds` | `1.0` | `CLOUD_DOG__A2A_SERVER__POLL_INTERVAL_SECONDS` | Timeout or duration control for a2a server poll interval. |
| `a2a_server.max_startup_retries` | `3` | `CLOUD_DOG__A2A_SERVER__MAX_STARTUP_RETRIES` | Configuration value for a2a server max startup retries. |
| `a2a_server.config_event_file` | `./logs/a2a-config-events.jsonl` | `CLOUD_DOG__A2A_SERVER__CONFIG_EVENT_FILE` | Configuration value for a2a server config event file. |

## `agent`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `agent.top_k` | `10` | `CLOUD_DOG__AGENT__TOP_K` | Configuration value for agent top k. |
| `agent.misspelling_correction_timeout` | `120` | `CLOUD_DOG__AGENT__MISSPELLING_CORRECTION_TIMEOUT` | Timeout or duration control for agent misspelling correction. |
| `agent.misspelling_correction_temperature` | `0.1` | `CLOUD_DOG__AGENT__MISSPELLING_CORRECTION_TEMPERATURE` | Configuration value for agent misspelling correction temperature. |
| `agent.misspelling_correction_num_predict` | `512` | `CLOUD_DOG__AGENT__MISSPELLING_CORRECTION_NUM_PREDICT` | Configuration value for agent misspelling correction num predict. |
| `agent.misspelling_correction_num_ctx` | `2048` | `CLOUD_DOG__AGENT__MISSPELLING_CORRECTION_NUM_CTX` | Configuration value for agent misspelling correction num ctx. |
| `agent.sql_normalization_enabled` | `true` | `CLOUD_DOG__AGENT__SQL_NORMALIZATION_ENABLED` | Toggle for agent sql normalization. |
| `agent.context_query_tool_enabled` | `true` | `CLOUD_DOG__AGENT__CONTEXT_QUERY_TOOL_ENABLED` | Toggle for agent context query tool. |
| `agent.use_reflection` | `true` | `CLOUD_DOG__AGENT__USE_REFLECTION` | Configuration value for agent use reflection. |
| `agent.database_context_announcement` | `
============================================================...` | `CLOUD_DOG__AGENT__DATABASE_CONTEXT_ANNOUNCEMENT` | Configuration value for agent database context announcement. |
| `agent.system_prompt` | `You are a SQL expert for this database. Generate executable S...` | `CLOUD_DOG__AGENT__SYSTEM_PROMPT` | Configuration value for agent system prompt. |
| `agent.system_prompt_filename` | `prompts/system_prompt.txt` | `CLOUD_DOG__AGENT__SYSTEM_PROMPT_FILENAME` | Configuration value for agent system prompt filename. |
| `agent.json_discovery_prompt` | `Respond with exactly one JSON object following this schema:

...` | `CLOUD_DOG__AGENT__JSON_DISCOVERY_PROMPT` | Configuration value for agent json discovery prompt. |
| `agent.json_discovery_prompt_filename` | `prompts/json_discovery_prompt.txt` | `CLOUD_DOG__AGENT__JSON_DISCOVERY_PROMPT_FILENAME` | Configuration value for agent json discovery prompt filename. |
| `agent.json_sql_generation_prompt` | `Respond with exactly one JSON object following this schema:

...` | `CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT` | Configuration value for agent json sql generation prompt. |
| `agent.json_sql_generation_prompt_filename` | `prompts/json_sql_generation_prompt.txt` | `CLOUD_DOG__AGENT__JSON_SQL_GENERATION_PROMPT_FILENAME` | Configuration value for agent json sql generation prompt filename. |
| `agent.json_sql_generation_contract_retries` | `1` | `CLOUD_DOG__AGENT__JSON_SQL_GENERATION_CONTRACT_RETRIES` | Configuration value for agent json sql generation contract retries. |
| `agent.json_sql_generation_contract_retry_temperature` | `0.0` | `CLOUD_DOG__AGENT__JSON_SQL_GENERATION_CONTRACT_RETRY_TEMPERATURE` | Configuration value for agent json sql generation contract retry temperature. |
| `agent.model_overrides.qwen3_5_9b.json_discovery_prompt_filename` | `prompts/model_overrides/qwen3_5_9b/json_discovery_prompt.txt` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_DISCOVERY_PROMPT_FILENAME` | Configuration value for agent model overrides qwen3 5 9b json discovery prompt filename. |
| `agent.model_overrides.qwen3_5_9b.json_think` | `false` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_THINK` | Configuration value for agent model overrides qwen3 5 9b json think. |
| `agent.model_overrides.qwen3_5_9b.json_sql_generation_prompt_filename` | `prompts/model_overrides/qwen3_5_9b/json_sql_generation_prompt...` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_SQL_GENERATION_PROMPT_FILENAME` | Configuration value for agent model overrides qwen3 5 9b json sql generation prompt filename. |
| `agent.model_overrides.qwen3_5_9b.json_discovery_timeout` | `480` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_DISCOVERY_TIMEOUT` | Timeout or duration control for agent model overrides qwen3 5 9b json discovery. |
| `agent.model_overrides.qwen3_5_9b.json_sql_generation_timeout` | `480` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_SQL_GENERATION_TIMEOUT` | Timeout or duration control for agent model overrides qwen3 5 9b json sql generation. |
| `agent.model_overrides.qwen3_5_9b.json_discovery_num_predict` | `1024` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_DISCOVERY_NUM_PREDICT` | Configuration value for agent model overrides qwen3 5 9b json discovery num predict. |
| `agent.model_overrides.qwen3_5_9b.json_sql_generation_num_predict` | `3072` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_SQL_GENERATION_NUM_PREDICT` | Configuration value for agent model overrides qwen3 5 9b json sql generation num predict. |
| `agent.model_overrides.qwen3_5_9b.json_structured_top_k_tables` | `4` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_STRUCTURED_TOP_K_TABLES` | Configuration value for agent model overrides qwen3 5 9b json structured top k tables. |
| `agent.model_overrides.qwen3_5_9b.json_structured_field_limit` | `16` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_STRUCTURED_FIELD_LIMIT` | Configuration value for agent model overrides qwen3 5 9b json structured field limit. |
| `agent.model_overrides.qwen3_5_9b.json_auto_field_details_limit` | `4` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_AUTO_FIELD_DETAILS_LIMIT` | Configuration value for agent model overrides qwen3 5 9b json auto field details limit. |
| `agent.model_overrides.qwen3_5_9b.json_sql_generation_max_tool_results_chars` | `18000` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__JSON_SQL_GENERATION_MAX_TOOL_RESULTS_CHARS` | Configuration value for agent model overrides qwen3 5 9b json sql generation max tool results chars. |
| `agent.model_overrides.qwen3_5_9b.skip_misspelling_correction` | `true` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_5_9B__SKIP_MISSPELLING_CORRECTION` | Configuration value for agent model overrides qwen3 5 9b skip misspelling correction. |
| `agent.model_overrides.qwen3_14b.json_think` | `false` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__JSON_THINK` | Configuration value for agent model overrides qwen3 14b json think. |
| `agent.model_overrides.qwen3_14b.misspelling_correction_timeout` | `300` | `CLOUD_DOG__AGENT__MODEL_OVERRIDES__QWEN3_14B__MISSPELLING_CORRECTION_TIMEOUT` | Timeout or duration control for agent model overrides qwen3 14b misspelling correction. |

## `api_server`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `api_server.enabled` | `true` | `CLOUD_DOG__API_SERVER__ENABLED` | Credential or authentication setting for the related subsystem. |
| `api_server.host` | `0.0.0.0` | `CLOUD_DOG__API_SERVER__HOST` | Host binding or upstream host for api server. |
| `api_server.port` | `8083` | `CLOUD_DOG__API_SERVER__PORT` | Port for api server connections. |
| `api_server.tls` | `false` | `CLOUD_DOG__API_SERVER__TLS` | Credential or authentication setting for the related subsystem. |
| `api_server.api_key` | `<secret>` | `CLOUD_DOG__API_SERVER__API_KEY` | Credential or authentication setting for the related subsystem. |
| `api_server.cors_origins` | `[]` | `CLOUD_DOG__API_SERVER__CORS_ORIGINS` | Credential or authentication setting for the related subsystem. |
| `api_server.request_timeout` | `300` | `CLOUD_DOG__API_SERVER__REQUEST_TIMEOUT` | Credential or authentication setting for the related subsystem. |
| `api_server.max_request_size` | `10485760` | `CLOUD_DOG__API_SERVER__MAX_REQUEST_SIZE` | Credential or authentication setting for the related subsystem. |
| `api_server.max_startup_retries` | `3` | `CLOUD_DOG__API_SERVER__MAX_STARTUP_RETRIES` | Credential or authentication setting for the related subsystem. |

## `app`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `app.id` | `1` | `CLOUD_DOG__APP__ID` | Configuration value for app id. |
| `app.server_id` | `${HOSTNAME:sql-agent-local}` | `CLOUD_DOG__APP__SERVER_ID` | Configuration value for app server id. |
| `app.version` | `1.0.0` | `CLOUD_DOG__APP__VERSION` | Configuration value for app version. |
| `app.title` | `SQL Agent MCP Server` | `CLOUD_DOG__APP__TITLE` | Configuration value for app title. |
| `app.description` | `Natural Language SQL Agent with MCP, A2A, REST and Web interf...` | `CLOUD_DOG__APP__DESCRIPTION` | Configuration value for app description. |
| `app.server_name` | `localhost` | `CLOUD_DOG__APP__SERVER_NAME` | Configuration value for app server name. |
| `app.certificate` | `certificates/cert.pem` | `CLOUD_DOG__APP__CERTIFICATE` | Configuration value for app certificate. |
| `app.key` | `certificates/key.pem` | `CLOUD_DOG__APP__KEY` | Credential or authentication setting for the related subsystem. |
| `app.certificate_chain` | `certificates/certificate_chain.pem` | `CLOUD_DOG__APP__CERTIFICATE_CHAIN` | Configuration value for app certificate chain. |
| `app.cachefolder` | `./cache` | `CLOUD_DOG__APP__CACHEFOLDER` | Configuration value for app cachefolder. |

## `cache`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `cache.enabled` | `true` | `CLOUD_DOG__CACHE__ENABLED` | Toggle for cache. |
| `cache.backend` | `memory` | `CLOUD_DOG__CACHE__BACKEND` | Configuration value for cache backend. |
| `cache.ttl_seconds` | `3600` | `CLOUD_DOG__CACHE__TTL_SECONDS` | Timeout or duration control for cache ttl. |
| `cache.max_entries` | `1000` | `CLOUD_DOG__CACHE__MAX_ENTRIES` | Configuration value for cache max entries. |

## `context`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `context.enabled` | `true` | `CLOUD_DOG__CONTEXT__ENABLED` | Toggle for context. |
| `context.file` | `./cache/context.json` | `CLOUD_DOG__CONTEXT__FILE` | Configuration value for context file. |
| `context.cache_file` | `./cache/context.json` | `CLOUD_DOG__CONTEXT__CACHE_FILE` | Configuration value for context cache file. |
| `context.auto_refresh` | `true` | `CLOUD_DOG__CONTEXT__AUTO_REFRESH` | Configuration value for context auto refresh. |
| `context.backup_dir` | `./cache/` | `CLOUD_DOG__CONTEXT__BACKUP_DIR` | Configuration value for context backup dir. |
| `context.backup_retention_days` | `200` | `CLOUD_DOG__CONTEXT__BACKUP_RETENTION_DAYS` | Configuration value for context backup retention days. |
| `context.backup_keep_minimum` | `5` | `CLOUD_DOG__CONTEXT__BACKUP_KEEP_MINIMUM` | Configuration value for context backup keep minimum. |
| `context.state_file` | `./cache/context_state.json` | `CLOUD_DOG__CONTEXT__STATE_FILE` | Configuration value for context state file. |
| `context.build_lock_max_age_seconds` | `7200` | `CLOUD_DOG__CONTEXT__BUILD_LOCK_MAX_AGE_SECONDS` | Timeout or duration control for context build lock max age. |
| `context.startup_validation_rebuild.enabled` | `true` | `CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED` | Toggle for context startup validation rebuild. |
| `context.startup_validation_rebuild.max_tables` | `10` | `CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__MAX_TABLES` | Configuration value for context startup validation rebuild max tables. |
| `context.enhancement.sample_rows` | `10` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__SAMPLE_ROWS` | Configuration value for context enhancement sample rows. |
| `context.enhancement.target_size_tokens` | `16000` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__TARGET_SIZE_TOKENS` | Configuration value for context enhancement target size tokens. |
| `context.enhancement.temperature` | `0.1` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__TEMPERATURE` | Configuration value for context enhancement temperature. |
| `context.enhancement.num_ctx` | `32768` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__NUM_CTX` | Configuration value for context enhancement num ctx. |
| `context.enhancement.num_predict` | `2048` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__NUM_PREDICT` | Configuration value for context enhancement num predict. |
| `context.enhancement.retry_max_num_predict` | `4096` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__RETRY_MAX_NUM_PREDICT` | Configuration value for context enhancement retry max num predict. |
| `context.enhancement.parallel_tables` | `3` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__PARALLEL_TABLES` | Configuration value for context enhancement parallel tables. |
| `context.enhancement.llm_timeout` | `240` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_TIMEOUT` | Timeout or duration control for context enhancement llm. |
| `context.enhancement.force_json_output` | `true` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__FORCE_JSON_OUTPUT` | Configuration value for context enhancement force json output. |
| `context.enhancement.force_think_false` | `true` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__FORCE_THINK_FALSE` | Configuration value for context enhancement force think false. |
| `context.enhancement.llm_json_format` | `json` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_JSON_FORMAT` | Configuration value for context enhancement llm json format. |
| `context.enhancement.metadata_description_max_chars` | `1200` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__METADATA_DESCRIPTION_MAX_CHARS` | Configuration value for context enhancement metadata description max chars. |
| `context.enhancement.general_description_max_chars` | `4000` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GENERAL_DESCRIPTION_MAX_CHARS` | Configuration value for context enhancement general description max chars. |
| `context.enhancement.metadata_text_max_chars` | `4000` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__METADATA_TEXT_MAX_CHARS` | Configuration value for context enhancement metadata text max chars. |
| `context.enhancement.llm_min_description_chars` | `400` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_MIN_DESCRIPTION_CHARS` | Configuration value for context enhancement llm min description chars. |
| `context.enhancement.llm_min_keywords_count` | `15` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_MIN_KEYWORDS_COUNT` | Configuration value for context enhancement llm min keywords count. |
| `context.enhancement.llm_upgrade_table_regex` | `.*` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_UPGRADE_TABLE_REGEX` | Configuration value for context enhancement llm upgrade table regex. |
| `context.enhancement.llm_target_description_chars` | `750` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__LLM_TARGET_DESCRIPTION_CHARS` | Configuration value for context enhancement llm target description chars. |
| `context.enhancement.field_metadata_topup_max_attempts` | `3` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__FIELD_METADATA_TOPUP_MAX_ATTEMPTS` | Configuration value for context enhancement field metadata topup max attempts. |
| `context.enhancement.fail_on_quality_minimums` | `false` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__FAIL_ON_QUALITY_MINIMUMS` | Configuration value for context enhancement fail on quality minimums. |
| `context.enhancement.column_alias_fixes.country_name` | `country` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__COUNTRY_NAME` | Configuration value for context enhancement column alias fixes country name. |
| `context.enhancement.column_alias_fixes.CountryName` | `country` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__COUNTRYNAME` | Configuration value for context enhancement column alias fixes CountryName. |
| `context.enhancement.column_alias_fixes.countryname` | `country` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__COUNTRYNAME` | Configuration value for context enhancement column alias fixes countryname. |
| `context.enhancement.column_alias_fixes.pm25_concentration` | `air_pollution` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__PM25_CONCENTRATION` | Configuration value for context enhancement column alias fixes pm25 concentration. |
| `context.enhancement.column_alias_fixes.pm2_5_concentration` | `air_pollution` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__PM2_5_CONCENTRATION` | Configuration value for context enhancement column alias fixes pm2 5 concentration. |
| `context.enhancement.column_alias_fixes.iso_alpha3` | `iso_code` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__ISO_ALPHA3` | Configuration value for context enhancement column alias fixes iso alpha3. |
| `context.enhancement.column_alias_fixes.region` | `country` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__COLUMN_ALIAS_FIXES__REGION` | Configuration value for context enhancement column alias fixes region. |
| `context.enhancement.gap_filling.enabled` | `true` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__ENABLED` | Toggle for context enhancement gap filling. |
| `context.enhancement.gap_filling.llm_only` | `true` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__LLM_ONLY` | Configuration value for context enhancement gap filling llm only. |
| `context.enhancement.gap_filling.min_keywords` | `5` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__MIN_KEYWORDS` | Configuration value for context enhancement gap filling min keywords. |
| `context.enhancement.gap_filling.min_trigger_words` | `5` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__MIN_TRIGGER_WORDS` | Configuration value for context enhancement gap filling min trigger words. |
| `context.enhancement.gap_filling.timeout` | `240` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__TIMEOUT` | Timeout or duration control for context enhancement gap filling. |
| `context.enhancement.gap_filling.num_predict` | `2048` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__NUM_PREDICT` | Configuration value for context enhancement gap filling num predict. |
| `context.enhancement.gap_filling.retry_count` | `3` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__RETRY_COUNT` | Configuration value for context enhancement gap filling retry count. |
| `context.enhancement.gap_filling.retry_delay` | `2` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__RETRY_DELAY` | Configuration value for context enhancement gap filling retry delay. |
| `context.enhancement.gap_filling.max_forbidden_list_size` | `50` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__MAX_FORBIDDEN_LIST_SIZE` | Configuration value for context enhancement gap filling max forbidden list size. |
| `context.enhancement.gap_filling.target_keywords` | `10` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__TARGET_KEYWORDS` | Configuration value for context enhancement gap filling target keywords. |
| `context.enhancement.gap_filling.target_trigger_words` | `10` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__TARGET_TRIGGER_WORDS` | Configuration value for context enhancement gap filling target trigger words. |
| `context.enhancement.gap_filling.max_iterations` | `5` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__MAX_ITERATIONS` | Configuration value for context enhancement gap filling max iterations. |
| `context.enhancement.gap_filling.description_max_length` | `800` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__DESCRIPTION_MAX_LENGTH` | Configuration value for context enhancement gap filling description max length. |
| `context.enhancement.gap_filling.forbidden_keywords_display_limit` | `40` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__FORBIDDEN_KEYWORDS_DISPLAY_LIMIT` | Configuration value for context enhancement gap filling forbidden keywords display limit. |
| `context.enhancement.gap_filling.forbidden_trigger_words_display_limit` | `40` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__FORBIDDEN_TRIGGER_WORDS_DISPLAY_LIMIT` | Configuration value for context enhancement gap filling forbidden trigger words display limit. |
| `context.enhancement.gap_filling.current_keywords_display_limit` | `15` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__CURRENT_KEYWORDS_DISPLAY_LIMIT` | Configuration value for context enhancement gap filling current keywords display limit. |
| `context.enhancement.gap_filling.current_trigger_words_display_limit` | `15` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__CURRENT_TRIGGER_WORDS_DISPLAY_LIMIT` | Configuration value for context enhancement gap filling current trigger words display limit. |
| `context.enhancement.gap_filling.include_examples` | `true` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__INCLUDE_EXAMPLES` | Configuration value for context enhancement gap filling include examples. |
| `context.enhancement.gap_filling.prompt_template` | `You are generating comprehensive search keywords and trigger ...` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__PROMPT_TEMPLATE` | Configuration value for context enhancement gap filling prompt template. |
| `context.enhancement.gap_filling.example_keywords` | `EXAMPLES OF GOOD KEYWORD VARIATIONS:
- If table is about "con...` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__EXAMPLE_KEYWORDS` | Configuration value for context enhancement gap filling example keywords. |
| `context.enhancement.gap_filling.example_trigger_words` | `EXAMPLES OF GOOD TRIGGER_WORD VARIATIONS:
- "what percentage ...` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__GAP_FILLING__EXAMPLE_TRIGGER_WORDS` | Configuration value for context enhancement gap filling example trigger words. |
| `context.enhancement.ambiguity_resolution.use_semantic_scoring` | `true` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__USE_SEMANTIC_SCORING` | Configuration value for context enhancement ambiguity resolution use semantic scoring. |
| `context.enhancement.ambiguity_resolution.use_llm_tie_breaker` | `false` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__USE_LLM_TIE_BREAKER` | Configuration value for context enhancement ambiguity resolution use llm tie breaker. |
| `context.enhancement.ambiguity_resolution.llm_tie_breaker_threshold` | `5` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__LLM_TIE_BREAKER_THRESHOLD` | Configuration value for context enhancement ambiguity resolution llm tie breaker threshold. |
| `context.enhancement.ambiguity_resolution.semantic_similarity_weight` | `0.3` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SEMANTIC_SIMILARITY_WEIGHT` | Configuration value for context enhancement ambiguity resolution semantic similarity weight. |
| `context.enhancement.ambiguity_resolution.scoring_weights.name_token_overlap` | `10` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__NAME_TOKEN_OVERLAP` | Credential or authentication setting for the related subsystem. |
| `context.enhancement.ambiguity_resolution.scoring_weights.title_match` | `15` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__TITLE_MATCH` | Configuration value for context enhancement ambiguity resolution scoring weights title match. |
| `context.enhancement.ambiguity_resolution.scoring_weights.description_match` | `10` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__DESCRIPTION_MATCH` | Configuration value for context enhancement ambiguity resolution scoring weights description match. |
| `context.enhancement.ambiguity_resolution.scoring_weights.description_proximity` | `5` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__DESCRIPTION_PROXIMITY` | Configuration value for context enhancement ambiguity resolution scoring weights description proximity. |
| `context.enhancement.ambiguity_resolution.scoring_weights.keywords_match` | `5` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__KEYWORDS_MATCH` | Configuration value for context enhancement ambiguity resolution scoring weights keywords match. |
| `context.enhancement.ambiguity_resolution.scoring_weights.column_match` | `3` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__COLUMN_MATCH` | Configuration value for context enhancement ambiguity resolution scoring weights column match. |
| `context.enhancement.ambiguity_resolution.scoring_weights.source_match` | `2` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__SOURCE_MATCH` | Configuration value for context enhancement ambiguity resolution scoring weights source match. |
| `context.enhancement.ambiguity_resolution.scoring_weights.exact_keyword` | `5` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__EXACT_KEYWORD` | Configuration value for context enhancement ambiguity resolution scoring weights exact keyword. |
| `context.enhancement.ambiguity_resolution.scoring_weights.trigger_word_part` | `2` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__TRIGGER_WORD_PART` | Configuration value for context enhancement ambiguity resolution scoring weights trigger word part. |
| `context.enhancement.ambiguity_resolution.scoring_weights.trigger_word_word` | `1` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__TRIGGER_WORD_WORD` | Configuration value for context enhancement ambiguity resolution scoring weights trigger word word. |
| `context.enhancement.ambiguity_resolution.scoring_weights.description_length_bonus` | `5` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__DESCRIPTION_LENGTH_BONUS` | Configuration value for context enhancement ambiguity resolution scoring weights description length bonus. |
| `context.enhancement.ambiguity_resolution.scoring_weights.table_name_length_bonus` | `3` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__SCORING_WEIGHTS__TABLE_NAME_LENGTH_BONUS` | Configuration value for context enhancement ambiguity resolution scoring weights table name length bonus. |
| `context.enhancement.ambiguity_resolution.llm_tie_breaker_prompt` | `Given the keyword/trigger_word: "{keyword}"
And these table d...` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__AMBIGUITY_RESOLUTION__LLM_TIE_BREAKER_PROMPT` | Configuration value for context enhancement ambiguity resolution llm tie breaker prompt. |
| `context.enhancement.refinement_prompt` | `You are a database documentation expert. Create a comprehensi...` | `CLOUD_DOG__CONTEXT__ENHANCEMENT__REFINEMENT_PROMPT` | Configuration value for context enhancement refinement prompt. |
| `context.skip_on_startup` | `false` | `CLOUD_DOG__CONTEXT__SKIP_ON_STARTUP` | Configuration value for context skip on startup. |
| `context.force_regenerate` | `false` | `CLOUD_DOG__CONTEXT__FORCE_REGENERATE` | Configuration value for context force regenerate. |

## `context_query_tool`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `context_query_tool.enabled` | `true` | `CLOUD_DOG__CONTEXT_QUERY_TOOL__ENABLED` | Toggle for context query tool. |
| `context_query_tool.context_file` | `./cache/context.json` | `CLOUD_DOG__CONTEXT_QUERY_TOOL__CONTEXT_FILE` | Configuration value for context query tool context file. |
| `context_query_tool.include_in_system_prompt` | `true` | `CLOUD_DOG__CONTEXT_QUERY_TOOL__INCLUDE_IN_SYSTEM_PROMPT` | Configuration value for context query tool include in system prompt. |
| `context_query_tool.max_search_results` | `10` | `CLOUD_DOG__CONTEXT_QUERY_TOOL__MAX_SEARCH_RESULTS` | Configuration value for context query tool max search results. |

## `db`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `db.uri` | `${vault.dev.databases.sqlagent_mysql.uri || ''}` | `CLOUD_DOG__DB__URI` | Endpoint or connection URL for db. |
| `db.server_db_uri` | `-` | `CLOUD_DOG__DB__SERVER_DB_URI` | Endpoint or connection URL for db server db. |
| `db.server_db` | `./database/server.db` | `CLOUD_DOG__DB__SERVER_DB` | Configuration value for db server db. |
| `db.purge_max_age` | `30d` | `CLOUD_DOG__DB__PURGE_MAX_AGE` | Configuration value for db purge max age. |
| `db.purge_max_records` | `10000` | `CLOUD_DOG__DB__PURGE_MAX_RECORDS` | Configuration value for db purge max records. |
| `db.metadata_table` | `-` | `CLOUD_DOG__DB__METADATA_TABLE` | Configuration value for db metadata table. |
| `db.metadata_text` | `-` | `CLOUD_DOG__DB__METADATA_TEXT` | Configuration value for db metadata text. |
| `db.metadata_uri` | `./private/metadata.md` | `CLOUD_DOG__DB__METADATA_URI` | Endpoint or connection URL for db metadata. |
| `db.metadata_max_chars` | `200000` | `CLOUD_DOG__DB__METADATA_MAX_CHARS` | Configuration value for db metadata max chars. |
| `db.include_tables` | `-` | `CLOUD_DOG__DB__INCLUDE_TABLES` | Configuration value for db include tables. |
| `db.exclude_tables` | `metadata` | `CLOUD_DOG__DB__EXCLUDE_TABLES` | Configuration value for db exclude tables. |
| `db.include_tables_limit` | `0` | `CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT` | Configuration value for db include tables limit. |
| `db.context_ttl` | `2592000` | `CLOUD_DOG__DB__CONTEXT_TTL` | Configuration value for db context ttl. |
| `db.context_max_records` | `10` | `CLOUD_DOG__DB__CONTEXT_MAX_RECORDS` | Configuration value for db context max records. |
| `db.field_analysis_enabled` | `true` | `CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED` | Toggle for db field analysis. |
| `db.field_analysis_max_records` | `1000` | `CLOUD_DOG__DB__FIELD_ANALYSIS_MAX_RECORDS` | Configuration value for db field analysis max records. |
| `db.field_analysis_max_varchar_length` | `256` | `CLOUD_DOG__DB__FIELD_ANALYSIS_MAX_VARCHAR_LENGTH` | Configuration value for db field analysis max varchar length. |
| `db.field_analysis_timeout_per_field` | `120` | `CLOUD_DOG__DB__FIELD_ANALYSIS_TIMEOUT_PER_FIELD` | Configuration value for db field analysis timeout per field. |
| `db.field_analysis_max_fields` | `500` | `CLOUD_DOG__DB__FIELD_ANALYSIS_MAX_FIELDS` | Configuration value for db field analysis max fields. |
| `db.max_distinct_scan_rows` | `100000` | `CLOUD_DOG__DB__MAX_DISTINCT_SCAN_ROWS` | Configuration value for db max distinct scan rows. |
| `db.analysis_query_timeout_seconds` | `10` | `CLOUD_DOG__DB__ANALYSIS_QUERY_TIMEOUT_SECONDS` | Timeout or duration control for db analysis query timeout. |

## `languages`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `languages.default` | `en` | `CLOUD_DOG__LANGUAGES__DEFAULT` | Configuration value for languages default. |
| `languages.prebuild` | `[]` | `CLOUD_DOG__LANGUAGES__PREBUILD` | Configuration value for languages prebuild. |
| `languages.supported` | `[]` | `CLOUD_DOG__LANGUAGES__SUPPORTED` | Configuration value for languages supported. |
| `languages.enforce_built` | `false` | `CLOUD_DOG__LANGUAGES__ENFORCE_BUILT` | Configuration value for languages enforce built. |
| `languages.min_keywords` | `5` | `CLOUD_DOG__LANGUAGES__MIN_KEYWORDS` | Configuration value for languages min keywords. |
| `languages.min_trigger_words` | `5` | `CLOUD_DOG__LANGUAGES__MIN_TRIGGER_WORDS` | Configuration value for languages min trigger words. |
| `languages.prebuild_num_predict` | `768` | `CLOUD_DOG__LANGUAGES__PREBUILD_NUM_PREDICT` | Configuration value for languages prebuild num predict. |
| `languages.prebuild_source_description_max_chars` | `800` | `CLOUD_DOG__LANGUAGES__PREBUILD_SOURCE_DESCRIPTION_MAX_CHARS` | Configuration value for languages prebuild source description max chars. |
| `languages.prebuild_output_description_max_chars` | `600` | `CLOUD_DOG__LANGUAGES__PREBUILD_OUTPUT_DESCRIPTION_MAX_CHARS` | Configuration value for languages prebuild output description max chars. |
| `languages.prebuild_force_think_false` | `true` | `CLOUD_DOG__LANGUAGES__PREBUILD_FORCE_THINK_FALSE` | Configuration value for languages prebuild force think false. |
| `languages.prebuild_source_fallback_enabled` | `false` | `CLOUD_DOG__LANGUAGES__PREBUILD_SOURCE_FALLBACK_ENABLED` | Toggle for languages prebuild source fallback. |
| `languages.prebuild_source_fallback_only` | `false` | `CLOUD_DOG__LANGUAGES__PREBUILD_SOURCE_FALLBACK_ONLY` | Configuration value for languages prebuild source fallback only. |

## `learning`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `learning.enabled` | `false` | `CLOUD_DOG__LEARNING__ENABLED` | Toggle for learning. |
| `learning.cache_dir` | `./cache` | `CLOUD_DOG__LEARNING__CACHE_DIR` | Configuration value for learning cache dir. |
| `learning.max_size_mb` | `5.0` | `CLOUD_DOG__LEARNING__MAX_SIZE_MB` | Configuration value for learning max size mb. |
| `learning.max_context_chars` | `500` | `CLOUD_DOG__LEARNING__MAX_CONTEXT_CHARS` | Configuration value for learning max context chars. |
| `learning.max_examples` | `2` | `CLOUD_DOG__LEARNING__MAX_EXAMPLES` | Configuration value for learning max examples. |

## `llm`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `llm.provider` | `${vault.dev.models.ollama_qwen3_14b_llm2.provider || 'ollama'}` | `CLOUD_DOG__LLM__PROVIDER` | Configuration value for llm provider. |
| `llm.base_url` | `${vault.dev.models.ollama_qwen3_14b_llm2.base_url || 'http://...` | `CLOUD_DOG__LLM__BASE_URL` | Endpoint or connection URL for llm base. |
| `llm.model` | `${vault.dev.models.ollama_qwen3_14b_llm2.model || ''}` | `CLOUD_DOG__LLM__MODEL` | Configuration value for llm model. |
| `llm.temperature` | `0.2` | `CLOUD_DOG__LLM__TEMPERATURE` | Configuration value for llm temperature. |
| `llm.top_p` | `0.9` | `CLOUD_DOG__LLM__TOP_P` | Configuration value for llm top p. |
| `llm.top_k` | `40` | `CLOUD_DOG__LLM__TOP_K` | Configuration value for llm top k. |
| `llm.repeat_penalty` | `1.1` | `CLOUD_DOG__LLM__REPEAT_PENALTY` | Configuration value for llm repeat penalty. |
| `llm.mirostat` | `0` | `CLOUD_DOG__LLM__MIROSTAT` | Configuration value for llm mirostat. |
| `llm.mirostat_tau` | `5.0` | `CLOUD_DOG__LLM__MIROSTAT_TAU` | Configuration value for llm mirostat tau. |
| `llm.mirostat_eta` | `0.1` | `CLOUD_DOG__LLM__MIROSTAT_ETA` | Configuration value for llm mirostat eta. |
| `llm.seed` | `-` | `CLOUD_DOG__LLM__SEED` | Configuration value for llm seed. |
| `llm.max_tokens` | `32768` | `CLOUD_DOG__LLM__MAX_TOKENS` | Configuration value for llm max tokens. |
| `llm.num_predict` | `32768` | `CLOUD_DOG__LLM__NUM_PREDICT` | Configuration value for llm num predict. |
| `llm.num_ctx` | `32768` | `CLOUD_DOG__LLM__NUM_CTX` | Configuration value for llm num ctx. |
| `llm.context_window` | `32768` | `CLOUD_DOG__LLM__CONTEXT_WINDOW` | Configuration value for llm context window. |
| `llm.stop` | `[]` | `CLOUD_DOG__LLM__STOP` | Configuration value for llm stop. |
| `llm.format` | `-` | `CLOUD_DOG__LLM__FORMAT` | Configuration value for llm format. |
| `llm.think` | `-` | `CLOUD_DOG__LLM__THINK` | Configuration value for llm think. |
| `llm.query_flow_mode` | `direct` | `CLOUD_DOG__LLM__QUERY_FLOW_MODE` | Configuration value for llm query flow mode. |
| `llm.retry_count` | `3` | `CLOUD_DOG__LLM__RETRY_COUNT` | Configuration value for llm retry count. |
| `llm.retry_delay` | `2` | `CLOUD_DOG__LLM__RETRY_DELAY` | Configuration value for llm retry delay. |
| `llm.timeout` | `240` | `CLOUD_DOG__LLM__TIMEOUT` | Timeout or duration control for llm. |
| `llm.frequency_penalty` | `0` | `CLOUD_DOG__LLM__FREQUENCY_PENALTY` | Configuration value for llm frequency penalty. |
| `llm.presence_penalty` | `0` | `CLOUD_DOG__LLM__PRESENCE_PENALTY` | Configuration value for llm presence penalty. |
| `llm.stream` | `false` | `CLOUD_DOG__LLM__STREAM` | Configuration value for llm stream. |
| `llm.n` | `1` | `CLOUD_DOG__LLM__N` | Configuration value for llm n. |
| `llm.key` | `${vault.dev.models.ollama_qwen3_14b_llm2.api_key || ''}` | `CLOUD_DOG__LLM__KEY` | Credential or authentication setting for the related subsystem. |
| `llm.auto_pull` | `false` | `CLOUD_DOG__LLM__AUTO_PULL` | Configuration value for llm auto pull. |
| `llm.ignore_tls` | `false` | `CLOUD_DOG__LLM__IGNORE_TLS` | Configuration value for llm ignore tls. |
| `llm.startup_timeout` | `120` | `CLOUD_DOG__LLM__STARTUP_TIMEOUT` | Timeout or duration control for llm startup. |
| `llm.query_timeout` | `480` | `CLOUD_DOG__LLM__QUERY_TIMEOUT` | Timeout or duration control for llm query. |
| `llm.tool_calling_format` | `auto` | `CLOUD_DOG__LLM__TOOL_CALLING_FORMAT` | Configuration value for llm tool calling format. |

## `log`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `log.level` | `INFO` | `CLOUD_DOG__LOG__LEVEL` | Configuration value for log level. |
| `log.console` | `true` | `CLOUD_DOG__LOG__CONSOLE` | Configuration value for log console. |
| `log.instance_id` | `${HOSTNAME:sql-agent-local}` | `CLOUD_DOG__LOG__INSTANCE_ID` | Configuration value for log instance id. |
| `log.service_instance` | `${HOSTNAME:sql-agent-local}` | `CLOUD_DOG__LOG__SERVICE_INSTANCE` | Configuration value for log service instance. |
| `log.environment` | `${CLOUD_DOG_ENVIRONMENT:dev}` | `CLOUD_DOG__LOG__ENVIRONMENT` | Configuration value for log environment. |
| `log.format` | `standard` | `CLOUD_DOG__LOG__FORMAT` | Configuration value for log format. |
| `log.dump_config` | `false` | `CLOUD_DOG__LOG__DUMP_CONFIG` | Configuration value for log dump config. |
| `log.api_server_log` | `./logs/api_server.log` | `CLOUD_DOG__LOG__API_SERVER_LOG` | Credential or authentication setting for the related subsystem. |
| `log.web_server_log` | `./logs/web_server.log` | `CLOUD_DOG__LOG__WEB_SERVER_LOG` | Configuration value for log web server log. |
| `log.mcp_server_log` | `./logs/mcp_server.log` | `CLOUD_DOG__LOG__MCP_SERVER_LOG` | Configuration value for log mcp server log. |
| `log.a2a_server_log` | `./logs/a2a_server.log` | `CLOUD_DOG__LOG__A2A_SERVER_LOG` | Configuration value for log a2a server log. |
| `log.audit_enabled` | `true` | `CLOUD_DOG__LOG__AUDIT_ENABLED` | Toggle for log audit. |
| `log.audit_log_file` | `./logs/audit.log.jsonl` | `CLOUD_DOG__LOG__AUDIT_LOG_FILE` | Configuration value for log audit log file. |
| `log.enable_access_log` | `false` | `CLOUD_DOG__LOG__ENABLE_ACCESS_LOG` | Configuration value for log enable access log. |
| `log.max_bytes` | `10485760` | `CLOUD_DOG__LOG__MAX_BYTES` | Configuration value for log max bytes. |
| `log.backup_count` | `10` | `CLOUD_DOG__LOG__BACKUP_COUNT` | Configuration value for log backup count. |
| `log.compress` | `true` | `CLOUD_DOG__LOG__COMPRESS` | Configuration value for log compress. |
| `log.rotation_type` | `size` | `CLOUD_DOG__LOG__ROTATION_TYPE` | Configuration value for log rotation type. |
| `log.retention_days` | `30` | `CLOUD_DOG__LOG__RETENTION_DAYS` | Configuration value for log retention days. |
| `log.retention.hot_days` | `14` | `CLOUD_DOG__LOG__RETENTION__HOT_DAYS` | Configuration value for log retention hot days. |
| `log.retention.cold_days` | `60` | `CLOUD_DOG__LOG__RETENTION__COLD_DAYS` | Configuration value for log retention cold days. |
| `log.retention.archive_format` | `gz` | `CLOUD_DOG__LOG__RETENTION__ARCHIVE_FORMAT` | Configuration value for log retention archive format. |
| `log.integrity.enabled` | `true` | `CLOUD_DOG__LOG__INTEGRITY__ENABLED` | Toggle for log integrity. |
| `log.integrity.interval_seconds` | `300` | `CLOUD_DOG__LOG__INTEGRITY__INTERVAL_SECONDS` | Timeout or duration control for log integrity interval. |
| `log.integrity.log_file` | `./logs/audit-integrity.log` | `CLOUD_DOG__LOG__INTEGRITY__LOG_FILE` | Configuration value for log integrity log file. |
| `log.integrity.hash_algorithm` | `sha256` | `CLOUD_DOG__LOG__INTEGRITY__HASH_ALGORITHM` | Configuration value for log integrity hash algorithm. |
| `log.rotation.mode` | `size` | `CLOUD_DOG__LOG__ROTATION__MODE` | Configuration value for log rotation mode. |
| `log.rotation.max_bytes` | `10485760` | `CLOUD_DOG__LOG__ROTATION__MAX_BYTES` | Configuration value for log rotation max bytes. |
| `log.rotation.backup_count` | `10` | `CLOUD_DOG__LOG__ROTATION__BACKUP_COUNT` | Configuration value for log rotation backup count. |
| `log.rotation.when` | `midnight` | `CLOUD_DOG__LOG__ROTATION__WHEN` | Configuration value for log rotation when. |
| `log.rotation.interval` | `1` | `CLOUD_DOG__LOG__ROTATION__INTERVAL` | Configuration value for log rotation interval. |
| `log.rotation.compress` | `true` | `CLOUD_DOG__LOG__ROTATION__COMPRESS` | Configuration value for log rotation compress. |

## `mcp_server`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `mcp_server.enabled` | `true` | `CLOUD_DOG__MCP_SERVER__ENABLED` | Toggle for mcp server. |
| `mcp_server.transport` | `legacy_sse` | `CLOUD_DOG__MCP_SERVER__TRANSPORT` | Configuration value for mcp server transport. |
| `mcp_server.port` | `8081` | `CLOUD_DOG__MCP_SERVER__PORT` | Port for mcp server connections. |
| `mcp_server.host` | `0.0.0.0` | `CLOUD_DOG__MCP_SERVER__HOST` | Host binding or upstream host for mcp server. |
| `mcp_server.tls` | `false` | `CLOUD_DOG__MCP_SERVER__TLS` | Configuration value for mcp server tls. |
| `mcp_server.require_client_api_key` | `true` | `CLOUD_DOG__MCP_SERVER__REQUIRE_CLIENT_API_KEY` | Credential or authentication setting for the related subsystem. |
| `mcp_server.client_api_key_header` | `<secret>` | `CLOUD_DOG__MCP_SERVER__CLIENT_API_KEY_HEADER` | Credential or authentication setting for the related subsystem. |
| `mcp_server.proxy_verify_tls` | `true` | `CLOUD_DOG__MCP_SERVER__PROXY_VERIFY_TLS` | Configuration value for mcp server proxy verify tls. |
| `mcp_server.healthcheck_timeout_seconds` | `5` | `CLOUD_DOG__MCP_SERVER__HEALTHCHECK_TIMEOUT_SECONDS` | Timeout or duration control for mcp server healthcheck timeout. |
| `mcp_server.poll_interval_seconds` | `2` | `CLOUD_DOG__MCP_SERVER__POLL_INTERVAL_SECONDS` | Timeout or duration control for mcp server poll interval. |
| `mcp_server.max_startup_retries` | `3` | `CLOUD_DOG__MCP_SERVER__MAX_STARTUP_RETRIES` | Configuration value for mcp server max startup retries. |
| `mcp_server.name` | `sql-agent-mcp` | `CLOUD_DOG__MCP_SERVER__NAME` | Configuration value for mcp server name. |
| `mcp_server.version` | `1.0.0` | `CLOUD_DOG__MCP_SERVER__VERSION` | Configuration value for mcp server version. |
| `mcp_server.api_base_url` | `http://localhost:8083` | `CLOUD_DOG__MCP_SERVER__API_BASE_URL` | Credential or authentication setting for the related subsystem. |
| `mcp_server.api_key` | `<secret>` | `CLOUD_DOG__MCP_SERVER__API_KEY` | Credential or authentication setting for the related subsystem. |
| `mcp_server.request_timeout` | `480` | `CLOUD_DOG__MCP_SERVER__REQUEST_TIMEOUT` | Timeout or duration control for mcp server request. |
| `mcp_server.max_concurrent_requests` | `5` | `CLOUD_DOG__MCP_SERVER__MAX_CONCURRENT_REQUESTS` | Configuration value for mcp server max concurrent requests. |
| `mcp_server.max_retries` | `3` | `CLOUD_DOG__MCP_SERVER__MAX_RETRIES` | Configuration value for mcp server max retries. |

## `query`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `query.log_response` | `true` | `CLOUD_DOG__QUERY__LOG_RESPONSE` | Configuration value for query log response. |
| `query.response_log_max_chars` | `1000` | `CLOUD_DOG__QUERY__RESPONSE_LOG_MAX_CHARS` | Configuration value for query response log max chars. |
| `query.save_responses` | `true` | `CLOUD_DOG__QUERY__SAVE_RESPONSES` | Configuration value for query save responses. |
| `query.responses_folder` | `./query_responses` | `CLOUD_DOG__QUERY__RESPONSES_FOLDER` | Configuration value for query responses folder. |
| `query.progress_log_interval` | `10` | `CLOUD_DOG__QUERY__PROGRESS_LOG_INTERVAL` | Configuration value for query progress log interval. |
| `query.max_concurrent` | `3` | `CLOUD_DOG__QUERY__MAX_CONCURRENT` | Configuration value for query max concurrent. |
| `query.auto_retry_on_error` | `true` | `CLOUD_DOG__QUERY__AUTO_RETRY_ON_ERROR` | Configuration value for query auto retry on error. |
| `query.auto_retry_max_attempts` | `3` | `CLOUD_DOG__QUERY__AUTO_RETRY_MAX_ATTEMPTS` | Configuration value for query auto retry max attempts. |

## `search`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `search.language` | `en` | `CLOUD_DOG__SEARCH__LANGUAGE` | Configuration value for search language. |
| `search.stemming_enabled` | `true` | `CLOUD_DOG__SEARCH__STEMMING_ENABLED` | Toggle for search stemming. |
| `search.llm_fallback_enabled` | `true` | `CLOUD_DOG__SEARCH__LLM_FALLBACK_ENABLED` | Toggle for search llm fallback. |
| `search.llm_fallback_threshold` | `10.0` | `CLOUD_DOG__SEARCH__LLM_FALLBACK_THRESHOLD` | Configuration value for search llm fallback threshold. |
| `search.cache_llm_results` | `true` | `CLOUD_DOG__SEARCH__CACHE_LLM_RESULTS` | Configuration value for search cache llm results. |

## `test`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `test.timeout` | `480` | `CLOUD_DOG__TEST__TIMEOUT` | Timeout or duration control for test. |
| `test.log_lines` | `100` | `CLOUD_DOG__TEST__LOG_LINES` | Configuration value for test log lines. |
| `test.performance.operation_timeout_seconds` | `20` | `CLOUD_DOG__TEST__PERFORMANCE__OPERATION_TIMEOUT_SECONDS` | Timeout or duration control for test performance operation timeout. |
| `test.performance.max_avg_latency_seconds` | `3` | `CLOUD_DOG__TEST__PERFORMANCE__MAX_AVG_LATENCY_SECONDS` | Timeout or duration control for test performance max avg latency. |
| `test.performance.max_p95_latency_seconds` | `8` | `CLOUD_DOG__TEST__PERFORMANCE__MAX_P95_LATENCY_SECONDS` | Timeout or duration control for test performance max p95 latency. |
| `test.load.concurrency` | `3` | `CLOUD_DOG__TEST__LOAD__CONCURRENCY` | Configuration value for test load concurrency. |
| `test.load.iterations` | `10` | `CLOUD_DOG__TEST__LOAD__ITERATIONS` | Configuration value for test load iterations. |
| `test.soak.seconds` | `30` | `CLOUD_DOG__TEST__SOAK__SECONDS` | Timeout or duration control for test soak. |
| `test.soak.interval_seconds` | `5` | `CLOUD_DOG__TEST__SOAK__INTERVAL_SECONDS` | Timeout or duration control for test soak interval. |
| `test.mcp.sse_first_event_timeout_seconds` | `5` | `CLOUD_DOG__TEST__MCP__SSE_FIRST_EVENT_TIMEOUT_SECONDS` | Timeout or duration control for test mcp sse first event timeout. |
| `test.mcp.churn_connections` | `10` | `CLOUD_DOG__TEST__MCP__CHURN_CONNECTIONS` | Configuration value for test mcp churn connections. |
| `test.mcp.long_query_question` | `Compare two countries on one public metric using the latest a...` | `CLOUD_DOG__TEST__MCP__LONG_QUERY_QUESTION` | Configuration value for test mcp long query question. |
| `test.a2a.churn_connections` | `10` | `CLOUD_DOG__TEST__A2A__CHURN_CONNECTIONS` | Configuration value for test a2a churn connections. |
| `test.llm.smoke.run_in_ut` | `false` | `CLOUD_DOG__TEST__LLM__SMOKE__RUN_IN_UT` | Configuration value for test llm smoke run in ut. |
| `test.llm.smoke.questions` | `["Return exactly 5 rows with a text label and one numeric score in the latest available year.", "Show 5 rows with a text...` | `CLOUD_DOG__TEST__LLM__SMOKE__QUESTIONS` | Configuration value for test llm smoke questions. |
| `test.llm.smoke.min_thinking_length` | `120` | `CLOUD_DOG__TEST__LLM__SMOKE__MIN_THINKING_LENGTH` | Configuration value for test llm smoke min thinking length. |
| `test.llm.smoke.min_answer_length` | `120` | `CLOUD_DOG__TEST__LLM__SMOKE__MIN_ANSWER_LENGTH` | Configuration value for test llm smoke min answer length. |
| `test.llm.smoke.min_rows` | `1` | `CLOUD_DOG__TEST__LLM__SMOKE__MIN_ROWS` | Configuration value for test llm smoke min rows. |
| `test.llm.smoke.require_sql` | `true` | `CLOUD_DOG__TEST__LLM__SMOKE__REQUIRE_SQL` | Configuration value for test llm smoke require sql. |
| `test.llm.smoke.require_tool_evidence` | `true` | `CLOUD_DOG__TEST__LLM__SMOKE__REQUIRE_TOOL_EVIDENCE` | Configuration value for test llm smoke require tool evidence. |
| `test.llm.smoke.tool_evidence_phrases` | `["PHASE 2 - TOOL EXECUTION", "structured_context_search"]` | `CLOUD_DOG__TEST__LLM__SMOKE__TOOL_EVIDENCE_PHRASES` | Configuration value for test llm smoke tool evidence phrases. |
| `test.llm.smoke.prompt_term_min_length` | `14` | `CLOUD_DOG__TEST__LLM__SMOKE__PROMPT_TERM_MIN_LENGTH` | Configuration value for test llm smoke prompt term min length. |
| `test.llm.smoke.request_timeout` | `60` | `CLOUD_DOG__TEST__LLM__SMOKE__REQUEST_TIMEOUT` | Timeout or duration control for test llm smoke request. |
| `test.llm.smoke.job_timeout` | `600` | `CLOUD_DOG__TEST__LLM__SMOKE__JOB_TIMEOUT` | Timeout or duration control for test llm smoke job. |
| `test.llm.smoke.poll_interval` | `2` | `CLOUD_DOG__TEST__LLM__SMOKE__POLL_INTERVAL` | Configuration value for test llm smoke poll interval. |
| `test.llm.smoke.context_timeout` | `60` | `CLOUD_DOG__TEST__LLM__SMOKE__CONTEXT_TIMEOUT` | Timeout or duration control for test llm smoke context. |
| `test.llm.smoke.ready_timeout` | `300` | `CLOUD_DOG__TEST__LLM__SMOKE__READY_TIMEOUT` | Timeout or duration control for test llm smoke ready. |
| `test.llm.smoke.ready_poll_interval` | `2` | `CLOUD_DOG__TEST__LLM__SMOKE__READY_POLL_INTERVAL` | Configuration value for test llm smoke ready poll interval. |
| `test.llm.smoke.ready_request_timeout` | `10` | `CLOUD_DOG__TEST__LLM__SMOKE__READY_REQUEST_TIMEOUT` | Timeout or duration control for test llm smoke ready request. |
| `test.llm.smoke.expected_table_counts` | `["10", "48"]` | `CLOUD_DOG__TEST__LLM__SMOKE__EXPECTED_TABLE_COUNTS` | Configuration value for test llm smoke expected table counts. |
| `test.llm.smoke.query_attempts` | `1` | `CLOUD_DOG__TEST__LLM__SMOKE__QUERY_ATTEMPTS` | Configuration value for test llm smoke query attempts. |
| `test.llm.equivalence.questions` | `["Which 5 countries have the highest corruption perception scores in the latest available year?", "Which 5 countries hav...` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__QUESTIONS` | Configuration value for test llm equivalence questions. |
| `test.llm.equivalence.request_timeout` | `60` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__REQUEST_TIMEOUT` | Timeout or duration control for test llm equivalence request. |
| `test.llm.equivalence.poll_interval` | `2` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__POLL_INTERVAL` | Configuration value for test llm equivalence poll interval. |
| `test.llm.equivalence.result_timeout` | `120` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__RESULT_TIMEOUT` | Timeout or duration control for test llm equivalence result. |
| `test.llm.equivalence.context_timeout` | `60` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__CONTEXT_TIMEOUT` | Timeout or duration control for test llm equivalence context. |
| `test.llm.equivalence.prompt_term_min_length` | `14` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__PROMPT_TERM_MIN_LENGTH` | Configuration value for test llm equivalence prompt term min length. |
| `test.llm.equivalence.server_control_conflict_markers` | `["Use 'force-stop api'", "address already in use", "port 8040 occupied", "port 8040", "occupied by PID"]` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__SERVER_CONTROL_CONFLICT_MARKERS` | Configuration value for test llm equivalence server control conflict markers. |
| `test.llm.equivalence.numeric_precision` | `6` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__NUMERIC_PRECISION` | Configuration value for test llm equivalence numeric precision. |
| `test.llm.equivalence.row_value_mode` | `label_numeric` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__ROW_VALUE_MODE` | Configuration value for test llm equivalence row value mode. |
| `test.llm.equivalence.max_values` | `2` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__MAX_VALUES` | Configuration value for test llm equivalence max values. |
| `test.llm.equivalence.query_attempts` | `1` | `CLOUD_DOG__TEST__LLM__EQUIVALENCE__QUERY_ATTEMPTS` | Configuration value for test llm equivalence query attempts. |
| `test.quality.expected_table_count` | `48` | `CLOUD_DOG__TEST__QUALITY__EXPECTED_TABLE_COUNT` | Configuration value for test quality expected table count. |
| `test.quality.min_distinct_2` | `0.55` | `CLOUD_DOG__TEST__QUALITY__MIN_DISTINCT_2` | Configuration value for test quality min distinct 2. |
| `test.quality.min_distinct_3` | `0.85` | `CLOUD_DOG__TEST__QUALITY__MIN_DISTINCT_3` | Configuration value for test quality min distinct 3. |
| `test.quality.min_distinct_4` | `0.95` | `CLOUD_DOG__TEST__QUALITY__MIN_DISTINCT_4` | Configuration value for test quality min distinct 4. |
| `test.quality.min_description_chars` | `400` | `CLOUD_DOG__TEST__QUALITY__MIN_DESCRIPTION_CHARS` | Configuration value for test quality min description chars. |
| `test.quality.min_keywords_count` | `5` | `CLOUD_DOG__TEST__QUALITY__MIN_KEYWORDS_COUNT` | Configuration value for test quality min keywords count. |
| `test.quality.min_trigger_words_count` | `5` | `CLOUD_DOG__TEST__QUALITY__MIN_TRIGGER_WORDS_COUNT` | Configuration value for test quality min trigger words count. |
| `test.quality.min_structural_score` | `1.0` | `CLOUD_DOG__TEST__QUALITY__MIN_STRUCTURAL_SCORE` | Configuration value for test quality min structural score. |
| `test.quality.min_database_description_chars` | `200` | `CLOUD_DOG__TEST__QUALITY__MIN_DATABASE_DESCRIPTION_CHARS` | Configuration value for test quality min database description chars. |
| `test.quality.min_database_scope_chars` | `200` | `CLOUD_DOG__TEST__QUALITY__MIN_DATABASE_SCOPE_CHARS` | Configuration value for test quality min database scope chars. |
| `test.quality.min_database_keywords` | `10` | `CLOUD_DOG__TEST__QUALITY__MIN_DATABASE_KEYWORDS` | Configuration value for test quality min database keywords. |
| `test.quality.min_database_themes` | `3` | `CLOUD_DOG__TEST__QUALITY__MIN_DATABASE_THEMES` | Configuration value for test quality min database themes. |
| `test.quality.min_database_use_cases` | `3` | `CLOUD_DOG__TEST__QUALITY__MIN_DATABASE_USE_CASES` | Configuration value for test quality min database use cases. |
| `test.quality.min_system_general_len` | `200` | `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_GENERAL_LEN` | Configuration value for test quality min system general len. |
| `test.quality.min_system_tables_len` | `1000` | `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_TABLES_LEN` | Configuration value for test quality min system tables len. |
| `test.quality.min_system_general_distinct_2` | `0.3` | `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_GENERAL_DISTINCT_2` | Configuration value for test quality min system general distinct 2. |
| `test.quality.min_system_general_distinct_3` | `0.5` | `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_GENERAL_DISTINCT_3` | Configuration value for test quality min system general distinct 3. |
| `test.quality.min_system_general_distinct_4` | `0.7` | `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_GENERAL_DISTINCT_4` | Configuration value for test quality min system general distinct 4. |
| `test.quality.min_system_tables_distinct_2` | `0.3` | `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_TABLES_DISTINCT_2` | Configuration value for test quality min system tables distinct 2. |
| `test.quality.min_system_tables_distinct_3` | `0.5` | `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_TABLES_DISTINCT_3` | Configuration value for test quality min system tables distinct 3. |
| `test.quality.min_system_tables_distinct_4` | `0.7` | `CLOUD_DOG__TEST__QUALITY__MIN_SYSTEM_TABLES_DISTINCT_4` | Configuration value for test quality min system tables distinct 4. |
| `test.quality.rebuild_timeout` | `600` | `CLOUD_DOG__TEST__QUALITY__REBUILD_TIMEOUT` | Timeout or duration control for test quality rebuild. |
| `test.quality.rebuild_request_timeout` | `120` | `CLOUD_DOG__TEST__QUALITY__REBUILD_REQUEST_TIMEOUT` | Timeout or duration control for test quality rebuild request. |
| `test.quality.rebuild_max_tables` | `6` | `CLOUD_DOG__TEST__QUALITY__REBUILD_MAX_TABLES` | Configuration value for test quality rebuild max tables. |
| `test.quality.baseline_path` | `test_results/IT2.17_context_quality_baseline_local.json` | `CLOUD_DOG__TEST__QUALITY__BASELINE_PATH` | Configuration value for test quality baseline path. |
| `test.quality.baseline_write` | `false` | `CLOUD_DOG__TEST__QUALITY__BASELINE_WRITE` | Configuration value for test quality baseline write. |
| `test.quality.baseline_tolerance` | `0.2` | `CLOUD_DOG__TEST__QUALITY__BASELINE_TOLERANCE` | Configuration value for test quality baseline tolerance. |
| `test.quality.forbidden_phrases` | `["contains structured data for analysis", "provides structured columns for analysis", "table provides structured columns...` | `CLOUD_DOG__TEST__QUALITY__FORBIDDEN_PHRASES` | Configuration value for test quality forbidden phrases. |
| `test.it2_18.rebuild_ready_timeout` | `300` | `CLOUD_DOG__TEST__IT2_18__REBUILD_READY_TIMEOUT` | Timeout or duration control for test it2 18 rebuild ready. |

## `tls`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `tls.enabled` | `false` | `CLOUD_DOG__TLS__ENABLED` | Toggle for tls. |

## `web_server`

| Key | Default | Environment Override | Description |
|-----|---------|----------------------|-------------|
| `web_server.enabled` | `true` | `CLOUD_DOG__WEB_SERVER__ENABLED` | Toggle for web server. |
| `web_server.host` | `0.0.0.0` | `CLOUD_DOG__WEB_SERVER__HOST` | Host binding or upstream host for web server. |
| `web_server.port` | `8080` | `CLOUD_DOG__WEB_SERVER__PORT` | Port for web server connections. |
| `web_server.tls` | `false` | `CLOUD_DOG__WEB_SERVER__TLS` | Configuration value for web server tls. |
| `web_server.max_startup_retries` | `3` | `CLOUD_DOG__WEB_SERVER__MAX_STARTUP_RETRIES` | Configuration value for web server max startup retries. |
| `web_server.username` | `${vault.dev.services.sqlagent0.web_username || 'admin'}` | `CLOUD_DOG__WEB_SERVER__USERNAME` | Configuration value for web server username. |
| `web_server.password` | `<secret>` | `CLOUD_DOG__WEB_SERVER__PASSWORD` | Credential or authentication setting for the related subsystem. |
| `web_server.api_base_url` | `http://localhost:8083` | `CLOUD_DOG__WEB_SERVER__API_BASE_URL` | Credential or authentication setting for the related subsystem. |
| `web_server.spa_dist_dir` | `../cloud-dog-ai-ui-monorepo/apps/sql-agent/dist` | `CLOUD_DOG__WEB_SERVER__SPA_DIST_DIR` | Configuration value for web server spa dist dir. |
| `web_server.a2a_proxy_url` | `ws://localhost:8082` | `CLOUD_DOG__WEB_SERVER__A2A_PROXY_URL` | Endpoint or connection URL for web server a2a proxy. |
| `web_server.a2a_proxy_verify_tls` | `true` | `CLOUD_DOG__WEB_SERVER__A2A_PROXY_VERIFY_TLS` | Configuration value for web server a2a proxy verify tls. |
| `web_server.a2a_proxy_api_key` | `<secret>` | `CLOUD_DOG__WEB_SERVER__A2A_PROXY_API_KEY` | Credential or authentication setting for the related subsystem. |
| `web_server.mcp_proxy_url` | `http://localhost:8081` | `CLOUD_DOG__WEB_SERVER__MCP_PROXY_URL` | Endpoint or connection URL for web server mcp proxy. |
| `web_server.mcp_proxy_verify_tls` | `true` | `CLOUD_DOG__WEB_SERVER__MCP_PROXY_VERIFY_TLS` | Configuration value for web server mcp proxy verify tls. |
| `web_server.mcp_proxy_api_key` | `<secret>` | `CLOUD_DOG__WEB_SERVER__MCP_PROXY_API_KEY` | Credential or authentication setting for the related subsystem. |
| `web_server.mcp_proxy_timeout_seconds` | `480` | `CLOUD_DOG__WEB_SERVER__MCP_PROXY_TIMEOUT_SECONDS` | Timeout or duration control for web server mcp proxy timeout. |
| `web_server.session_max_age` | `1800` | `CLOUD_DOG__WEB_SERVER__SESSION_MAX_AGE` | Configuration value for web server session max age. |
| `web_server.session_timeout` | `1800` | `CLOUD_DOG__WEB_SERVER__SESSION_TIMEOUT` | Timeout or duration control for web server session. |
| `web_server.cors_origins` | `["http://localhost:8080", "http://127.0.0.1:8080"]` | `CLOUD_DOG__WEB_SERVER__CORS_ORIGINS` | Configuration value for web server cors origins. |
| `web_server.status_refresh_interval` | `10000` | `CLOUD_DOG__WEB_SERVER__STATUS_REFRESH_INTERVAL` | Configuration value for web server status refresh interval. |
| `web_server.jobs_refresh_interval` | `10000` | `CLOUD_DOG__WEB_SERVER__JOBS_REFRESH_INTERVAL` | Configuration value for web server jobs refresh interval. |
| `web_server.connection_check_interval` | `5000` | `CLOUD_DOG__WEB_SERVER__CONNECTION_CHECK_INTERVAL` | Configuration value for web server connection check interval. |
