---
template-id: T-PSY
template-version: 1.0
project: sql-agent-mcp-server
doc-last-updated: 2026-06-14T17:35:58Z
doc-conformance-stamp: 2026-06-14T17:35:58Z
---

# sql-agent-mcp-server — Provider Strategy

_Created by W28C-1710a recovery to receive carry-forward content from `archive/2026-06-12/`._



<!-- W28C-1710a recovery: full content from archive/2026-06-12/LLM-MODELS.md (archived sha256=9343b23a262d, 34 lines) -->

## Recovered domain content — `archive/2026-06-12/LLM-MODELS.md` (34 lines)

_This section carries forward the full content of the archived predecessor doc verbatim. Topic checklist + SHA256 chain in `cloud-dog-ai-platform-standards/working/evidence/W28C-1710a/per-doc/sql-agent-mcp-server/LLM-MODELS.md.topics.tsv`. Archive contents are unchanged (sha256 stable)._

# LLM Model Configuration

## Supported Models

| Model | Provider | Speed | Quality | Use Case |
|-------|----------|-------|---------|----------|
| `qwen3:14b` | Ollama (`llm2`) | Slow | High | Production queries |
| `granite4:tiny-h` | Ollama (`llm1`) | Fast | Medium | Development, testing, CI |

## Switching Models

Set in env file or environment:

```bash
CLOUD_DOG__LLM__BASE_URL=https://your-llm-server
CLOUD_DOG__LLM__MODEL=granite4:tiny-h
```

## granite4 Notes

- Faster than `qwen3:14b` for startup/context probing and Tier 2 verification
- Lower quality SQL for complex joins and nuanced semantic inference
- Recommended for:
  - Tier 2 testing
  - CI pipelines
  - development feedback loops
- Not recommended for:
  - production AT scenarios requiring precise SQL
  - final user-facing quality sign-off
- Timeout settings:
  - reduce to `180s` instead of the larger qwen production budgets
- Context table limit:
  - start with `10`
  - increase to `20-30` only after the initial subset is stable
