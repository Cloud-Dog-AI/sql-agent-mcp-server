# Test Scope Map — sql-agent-mcp-server

## Source to test mapping

| Source module | QT | UT | ST | IT | AT |
|--------------|----|----|----|----|-----|
| `src/agent/sql_agent.py` | — | `UT2.3_LLMService`, `UT2.4_SQLNormalizer` | `tests/system/ST*Agent*` | `IT2.17_ContextQualityMetrics` | `AT1.1_MostCorruptCountries`, `AT1.27_SqlAgent0Regression` |
| `src/agent/sql_normalizer.py` | — | `UT2.4_SQLNormalizer` | `tests/system/ST*SQL*` | `tests/integration/IT*SQL*` | `AT1.17_NestedDerivedTables`, `AT1.20_TemporalJoinSemantic` |
| `src/database/context_builder.py` | `tests/quality/QT*` | `UT2.1_ContextBuilderFinalisation`, `UT2.2_ContextValidator` | `tests/system/ST*Context*` | `IT2.17_ContextQualityMetrics` | `AT1.24_SpanishDiscoveryPrebuiltI18n`, `AT1.26_SpanishLegacyFallbackDiscovery` |
| `src/llm/llm_service.py` | `tests/quality/QT*` | `UT2.3_LLMService`, `UT1.5_OllamaContextInference` | `tests/system/ST*LLM*` | `tests/integration/IT*LLM*` | `AT5.3_LLMCapabilities`, `AT1.28_HighLowSemantic` |
| `src/servers/api/api_server.py` | `tests/quality/QT*` | `UT1.1_ConfigTests` | `tests/system/ST1.1*`, `tests/system/ST1.2*` | `tests/integration/IT2.1*`, `tests/integration/IT2.2*` | `AT2.10_APILogsAdmin`, `AT6.1_CrossInterfaceAdminSecurity` |
| `src/servers/mcp/mcp_server.py` | — | `UT1.9_MCPServerSecurity` | `tests/system/ST*MCP*` | `tests/integration/IT*MCP*` | `AT3.1_MCPApplication`, `AT5.1_CrossInterfaceReadEquivalence` |
| `src/auth/api_key_manager.py` | `tests/quality/QT_COMPLIANCE` | `UT1.7_AuthSuite`, `UT1.10_A2AServerSecurity` | `tests/system/ST*Security*` | `tests/integration/IT*Security*` | `AT6.1_CrossInterfaceAdminSecurity`, `AT6.2_CrossInterfaceSecretHandling` |
| `src/context/context_store.py` | — | `UT2.6_MultiLanguageContext` | `tests/system/ST*Context*` | `IT2.17_ContextQualityMetrics` | `AT1.12_TimeTrendFreedomHouse`, `AT1.29_CompareHappinessHealthJapanIndia` |
| `src/servers/web/web_server.py` | `QT_COMPLIANCE`, `QT_LoggingCompliance` | `UT1.1_ConfigTests` | `ST1.10_WebUIBrowserE2E`, `ST1.11_WebUIPlaywrightMatrix` | `IT2.9_WebUIProxy`, `IT2.14_MetadataAdministration`, `IT2.21_MCPModesCompliance` | `AT2.1_WebUIQueryInterface`, `AT2.2_WebUIJobsManagement`, `AT2.3_WebUIDataContext`, `AT2.4_WebUIConfiguration`, `AT2.5_WebUIAuthentication`, `AT2.6_WebUIStatusActivity`, `AT2.7_WebUILogs`, `AT2.9_WebUITables`, `AT2.10_APILogsAdmin` |
| `src/servers/api/api_server.py::docs/openapi` | `QT_COMPLIANCE` | — | `ST1.1_CoreReadiness` | `IT2.2_A2AProtocol`, `IT2.21_MCPModesCompliance` | `W28E-1806A-AT-DOCS-PANELS` |
| cache/tool-call integration boundary | `QT_COMPLIANCE`, `QT0.1_RepoHygiene` | cache unit tests | `ST2.2_ContextGeneration`, `ST2.3_ContextQuality` | `IT_CacheIntegration`, `IT_CachePerformance`, `W28E-1806A-IT-CACHE-CONTRACT` | query/job application suites |
| audit/logging boundary | `QT_LoggingCompliance` | — | `ST1.1_CoreReadiness`, `ST1.6_CrossInterfaceSecurity` | admin/log API integration suites | `AT2.7_WebUILogs`, `AT2.10_APILogsAdmin`, `W28E-1806A-QT-AUDIT-CORRELATION` |

## Scoped run examples

If you changed `src/database/context_builder.py`, run:

```bash
pytest tests/unit/UT2.1*/ tests/unit/UT2.2*/ tests/system/ST*Context*/ tests/integration/IT2.17*/ tests/application/AT1.24*/ tests/application/AT1.26*/ -v
```

If you changed `src/llm/llm_service.py`, run:

```bash
pytest tests/unit/UT2.3*/ tests/unit/UT1.5*/ tests/system/ST*LLM*/ tests/integration/IT*LLM*/ tests/application/AT5.3*/ tests/application/AT1.28*/ -v
```

If you changed `src/servers/mcp/mcp_server.py`, run:

```bash
pytest tests/unit/UT1.9*/ tests/system/ST*MCP*/ tests/integration/IT*MCP*/ tests/application/AT3.1*/ tests/application/AT5.1*/ -v
```
