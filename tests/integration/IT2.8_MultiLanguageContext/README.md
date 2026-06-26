# IT2.8 Multi-Language Context Integration Tests

## Objective

Validate the multi-language context design:

- `context.json` is extended with language-specific discovery metadata for configured prebuilt languages (e.g. `es`).
- `/context/validate` enforces that required i18n blocks exist and meet minimum quality thresholds.
- The system remains safe: **SQL identifiers are never translated** and `system_context.md` still contains **zero field/column names**.

## Environment

- **Config File:** `private/env-test-it28`
- **Cache Directory:** `working/test_cache_it28`
- **Tables:** 10 (subset via `db.exclude_tables`)

## Prerequisites (RULES.md)

- Start the real API server using `server_control.sh` (no direct python commands).

## Run

```bash
./server_control.sh --env private/env-test-it28 start api
python3 -m pytest --env private/env-test-it28 tests/integration/IT2.8_MultiLanguageContext/ -v -s -x
```

## Expected Result (after implementation)

- All tests PASS with:
  - `status == PASSED`
  - `errors == []`
  - `warnings == []`

