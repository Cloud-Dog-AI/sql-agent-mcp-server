---
template-id: T-CCH
template-version: 1.0
applies-to: docs/CACHE-ARCHITECTURE.md
registry: service
required: conditional
when-applicable: "tool-call cache"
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

# sql-agent Tool Call Cache Architecture

## Purpose

This document defines the planned cache design for tool calls that depend on LLM or other expensive external components. It is planning guidance only and does not imply that a cache is already implemented in production code.

## Cache Key Design

```text
key = hash(
    query_text,
    context_hash,            # SHA256 of system_context.md
    model_name,
    temperature,
    max_tokens,
    prompt_template_hash,    # SHA256 of active prompt file
    schema_version           # increments on context rebuild
)
```

## Cache Invalidation Triggers

1. `/context/rebuild_system_context` called: flush the entire cache.
2. LLM config changed in `defaults.yaml` or env: flush on next startup or reload boundary.
3. Prompt file modified: flush entries associated with that prompt hash.
4. TTL expiry: expire individual entries when their configured lifetime elapses.

## Backend Options

1. In-memory dict
   - simplest option
   - lost on restart
   - best fit for a single-instance deployment

2. Redis or Valkey
   - shared across API instances
   - survives process restart
   - appropriate production default once cache behaviour is proven

3. VDB (Chroma or equivalent)
   - supports semantic similarity matching for near-duplicate queries
   - allows future fuzzy cache hits such as "top 5 countries" vs "show the 5 highest countries"
   - higher operational and correctness complexity than exact-key cache

## Recommendation

- Default: in-memory backend with configurable TTL and explicit invalidation hooks.
- Production evolution: Redis or Valkey using existing platform infrastructure patterns already present around shared services.
- Future extension: VDB-backed semantic cache only after exact-match cache behaviour is proven and measured.

## Integration Point

The cache sits between the request entrypoint and the expensive tool or LLM execution path:

```text
API request -> cache check -> HIT: return cached -> MISS: call LLM/tool -> store in cache -> return
```

This must remain transparent to callers so existing API, Web UI, MCP, and A2A contracts do not need cache-specific branching.

## Self-Healing and Invalidation Strategy

- Context rebuild increments `schema_version` and flushes cache state.
- Prompt-template hash isolates entries created against earlier prompt revisions.
- LLM configuration fingerprint isolates entries created under earlier model settings.
- TTL provides bounded retention even if explicit invalidation is missed.
- Manual API flush provides operational recovery when cache state is suspected to be stale.

## Package Decision

The long-term direction should be a platform package, tentatively `cloud_dog_cache`, because the behaviour is reusable:

- `sql-agent` can cache LLM/tool responses.
- `expert-agent` can cache repeated LLM completions.
- `notification-agent` can cache translation or formatting responses.

Recommended delivery path:

1. implement and validate cache behaviour inside `sql-agent`
2. capture real operational metrics and invalidation lessons
3. extract the stable subset into `cloud_dog_cache`

## Implementation Backlog

| # | Task | Scope |
|---|---|---|
| `357-A` | Implement cache manager with in-memory backend | sql-agent |
| `357-B` | Wire cache into query pipeline transparently | sql-agent |
| `357-C` | Add cache config to `defaults.yaml` | sql-agent |
| `357-D` | Add cache API endpoints (`/cache/status`, `/cache/flush`) | sql-agent |
| `357-E` | Add Redis backend option | sql-agent |
| `357-F` | Add context-change invalidation trigger | sql-agent |
| `357-G` | Add cache tests (`UT` and `IT`) | sql-agent |
| `357-H` | Extract stable design into `cloud_dog_cache` | platform |
| `357-I` | Adopt `cloud_dog_cache` for translation-result caching | notification-agent |
| `357-J` | Adopt `cloud_dog_cache` for LLM-response caching | expert-agent |
