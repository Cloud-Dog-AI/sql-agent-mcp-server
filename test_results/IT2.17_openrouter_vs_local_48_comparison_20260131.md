# IT2.17 OpenRouter vs Local 48-Table Comparison

Date: 2026-01-31

## Inputs

- Local 48 context:
  - `backups/context_backup_20260131_172210/context.json`
  - `backups/context_backup_20260131_172210/system_context.md`
- OpenRouter 48 context:
  - `working/cache_openrouter_quality/context.json`
  - `working/cache_openrouter_quality/system_context.md`

## Method

Structural and content comparisons performed across:
- table list equality
- schema column sets per table
- field metadata completeness (descriptions, readable names, translations)
- keyword and trigger word list equality per table
- system context text similarity (SequenceMatcher)

## Results

- Tables: 48 vs 48 (no missing tables)
- Schema columns: 0 mismatches
- Field metadata completeness:
  - local missing: 0 descriptions, 0 readable names, 0 translations
  - openrouter missing: 0 descriptions, 0 readable names, 0 translations
- Keyword lists: 48/48 tables differ
- Trigger word lists: 48/48 tables differ
- System context similarity (SequenceMatcher): 0.5673

## Notes

- Structural parity is strong (tables + schema + field metadata).
- Content variance is expected across LLM sources, reflected in keywords,
  trigger words, and system context text.
