#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
# SQL Agent MCP Server repository
#
"""
Force specific tables to be rebuilt by removing their analyzed_at timestamp.
This causes the context builder to treat them as stale and rebuild them.
"""

import json
import sys
from pathlib import Path
from datetime import datetime, timedelta

def force_table_rebuild(context_path: Path, table_names: list, dry_run: bool = True):
    """
    Force specific tables to be rebuilt by setting their analyzed_at to an old date
    
    Args:
        context_path: Path to context.json
        table_names: List of table names to force rebuild
        dry_run: If True, just show what would be done
    """
    print(f"Loading context from: {context_path}")
    
    with open(context_path, 'r') as f:
        context = json.load(f)
    
    # Check structure
    if 'tables' not in context:
        print("ERROR: context.json does not have 'tables' array")
        return False
    
    tables_found = []
    tables_not_found = []
    
    # Find tables and update their analyzed_at
    old_date = (datetime.now() - timedelta(days=365)).isoformat()
    
    for table in context['tables']:
        table_name = table.get('name')
        if table_name in table_names:
            tables_found.append(table_name)
            
            if dry_run:
                current_analyzed_at = table.get('analyzed_at', 'NOT SET')
                print(f"\n[DRY RUN] Would update table: {table_name}")
                print(f"  Current analyzed_at: {current_analyzed_at}")
                print(f"  New analyzed_at:     {old_date}")
            else:
                table['analyzed_at'] = old_date
                print(f"✓ Updated {table_name}: analyzed_at -> {old_date}")
    
    # Also set global timestamp to old to bypass cache validation
    # The per-table analyzed_at will control which tables actually get rebuilt
    if not dry_run and tables_found:
        context['timestamp'] = old_date
        context['last_updated'] = old_date
        print(f"✓ Updated global timestamp: {old_date}")
        print(f"   (Forces cache invalidation, but per-table TTL controls actual rebuild)")
    
    # Check which tables were not found
    for name in table_names:
        if name not in tables_found:
            tables_not_found.append(name)
    
    # Summary
    print(f"\n{'='*60}")
    print(f"Tables found and {'would be ' if dry_run else ''}marked for rebuild: {len(tables_found)}")
    for name in tables_found:
        print(f"  ✓ {name}")
    
    if tables_not_found:
        print(f"\nTables NOT found in context: {len(tables_not_found)}")
        for name in tables_not_found:
            print(f"  ✗ {name}")
    
    # Save if not dry run
    if not dry_run:
        print(f"\nSaving updated context to: {context_path}")
        with open(context_path, 'w') as f:
            json.dump(context, f, indent=2)
        print("✓ Saved")
        return True
    else:
        print(f"\n[DRY RUN] No changes made. Run with --apply to apply changes.")
        return False

if __name__ == "__main__":
    # Parse arguments
    if len(sys.argv) < 2:
        print("Usage: python force_table_rebuild.py <table_name> [table_name2] [--apply]")
        print("Example: python force_table_rebuild.py gallup_world_happiness_index --apply")
        sys.exit(1)
    
    # Get table names and flags
    table_names = []
    apply = False
    
    for arg in sys.argv[1:]:
        if arg == "--apply":
            apply = True
        else:
            table_names.append(arg)
    
    if not table_names:
        print("ERROR: No table names provided")
        sys.exit(1)
    
    context_path = Path("cache/context.json")
    if not context_path.exists():
        print(f"ERROR: {context_path} not found")
        sys.exit(1)
    
    # Run
    print(f"Mode: {'APPLY' if apply else 'DRY RUN'}")
    print(f"Tables to rebuild: {', '.join(table_names)}\n")
    
    success = force_table_rebuild(context_path, table_names, dry_run=not apply)
    
    if success:
        print("\n✓ Context updated. Now run context rebuild to regenerate these tables.")
    elif not apply:
        print("\n→ Run with --apply to make changes.")

