# IT2.6 - Local Context Generation (Integration)

This integration suite validates local context generation using the same production code paths (`ContextBuilder` + `ContextStore` + `ContextValidator`).

RULES alignment:
- Tests are **env-driven** (require `--env`)
- Tests **fail hard** on missing prerequisites (no `pytest.skip`)
- No hardcoded URLs/ports/keys inside the tests

## Features

- **Local context build + validation**: Builds a small context (2–4 tables) and validates it
- **Enrichment smoke coverage**: Ensures the minimum metadata invariants (description/keywords/trigger_words) are satisfied
- **Gap filling persistence**: Ensures the persisted `context.json` meets minimum thresholds and matches in-memory state
- **API-context dedup integration** (optional): Validates `/context/validate` and `/context/full` on a running API server

## Usage

All runs require an env profile:

```bash
python3 -m pytest --env private/env-<profile> -v -s -x <test-file>
```

Recommended: run these tests **one file at a time** (they can be long-running due to real DB + LLM).

### Local build + validation
```bash
python3 -m pytest --env private/env-<profile> -v -s -x \
  tests/integration/IT2.6_LocalContextGeneration/test_local_context_generation.py
```

### Enrichment (1–4 tables)
```bash
python3 -m pytest --env private/env-<profile> -v -s -x \
  tests/integration/IT2.6_LocalContextGeneration/test_table_enrichment_1_table.py

python3 -m pytest --env private/env-<profile> -v -s -x \
  tests/integration/IT2.6_LocalContextGeneration/test_table_enrichment_2_tables.py

python3 -m pytest --env private/env-<profile> -v -s -x \
  tests/integration/IT2.6_LocalContextGeneration/test_table_enrichment_3_tables.py

python3 -m pytest --env private/env-<profile> -v -s -x \
  tests/integration/IT2.6_LocalContextGeneration/test_table_enrichment_4_tables.py
```

### Complex schema handling (fast skeleton build)
```bash
python3 -m pytest --env private/env-<profile> -v -s -x \
  tests/integration/IT2.6_LocalContextGeneration/test_table_enrichment_4_complex_tables.py
```

### Gap filling persistence (writes to a temp cache dir)
```bash
python3 -m pytest --env private/env-<profile> -v -s -x \
  tests/integration/IT2.6_LocalContextGeneration/test_gap_filling_persistence.py
```

### API-context dedup integration (requires API server running)
```bash
python3 -m pytest --env private/env-<profile> -v -s -x \
  tests/integration/IT2.6_LocalContextGeneration/test_enhanced_deduplication_integration.py
```

## Notes

- Uses the same `src` code as production (ContextBuilder, ContextValidator, etc.)
- All configuration is loaded from the `--env` file
- Tests write to temporary directories (do not mutate repo `cache/` during runs)

