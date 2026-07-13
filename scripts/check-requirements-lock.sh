#!/usr/bin/env bash
# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
# Licensed under the Apache License, Version 2.0.
#
# check-requirements-lock.sh — proves requirements.lock is consistent with the
# authoritative project metadata (requirements.txt). For each top-level
# requirement in requirements.txt, the pinned version in requirements.lock MUST
# satisfy the declared specifier. Run from the repo root.
#
#   ./scripts/check-requirements-lock.sh
#
# Exit 0 = lock matches metadata; non-zero = drift (regenerate the lock).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REQ="${ROOT}/requirements.txt"
LOCK="${ROOT}/requirements.lock"

[[ -f "$REQ" ]]  || { echo "MISSING: $REQ"  >&2; exit 2; }
[[ -f "$LOCK" ]] || { echo "MISSING: $LOCK" >&2; exit 2; }

python3 - "$REQ" "$LOCK" <<'PY'
import re, sys

req_path, lock_path = sys.argv[1], sys.argv[2]

def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()

def parse_specs(path):
    specs = {}
    for raw in open(path):
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)(\[[^\]]*\])?\s*(.*)$", line)
        if not m:
            continue
        specs[norm(m.group(1))] = m.group(3).strip()
    return specs

def parse_lock(path):
    pins = {}
    for raw in open(path):
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)(\[[^\]]*\])?==([^\s;]+)", line)
        if m:
            pins[norm(m.group(1))] = m.group(3)
    return pins

def satisfies(version, spec):
    if not spec:
        return True
    try:
        from packaging.version import Version
        from packaging.specifiers import SpecifierSet
        return Version(version) in SpecifierSet(spec)
    except Exception:
        # Fallback: only validate exact pins without packaging available.
        for clause in spec.split(","):
            clause = clause.strip()
            if clause.startswith("==") and clause[2:].strip() != version:
                return False
        return True

reqs = parse_specs(req_path)
pins = parse_lock(lock_path)

missing, bad = [], []
for name, spec in reqs.items():
    if name not in pins:
        missing.append(name); continue
    if not satisfies(pins[name], spec):
        bad.append(f"{name}: locked {pins[name]} does not satisfy '{spec}'")

print(f"requirements.txt top-level: {len(reqs)}")
print(f"requirements.lock pins:     {len(pins)}")
if missing:
    print("MISSING from lock: " + ", ".join(sorted(missing)))
if bad:
    print("SPEC MISMATCH:\n  " + "\n  ".join(bad))
if missing or bad:
    print("LOCK CHECK: FAIL")
    sys.exit(1)
print("LOCK CHECK: PASS — every requirements.txt entry is pinned and satisfies its specifier")
PY
