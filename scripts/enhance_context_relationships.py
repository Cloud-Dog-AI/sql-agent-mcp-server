#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
# SQL Agent MCP Server repository
#
"""
Enhance context.json with foreign key/join detection

Analyzes common field names across tables and adds likely relationship information
"""

import json
import sys
from pathlib import Path
from collections import defaultdict

def analyze_relationships(context_data):
    """Analyze common fields across tables and identify likely joins"""
    
    # Collect fields by name
    field_usage = defaultdict(list)  # field_name -> [(table_name, field_info), ...]
    
    for table in context_data.get('tables', []):
        table_name = table.get('name')
        for column in table.get('schema', {}).get('columns', []):
            field_name = column.get('name')
            field_type = column.get('type')
            field_usage[field_name].append({
                'table': table_name,
                'type': field_type,
                'nullable': column.get('nullable', True)
            })
    
    # Identify common join fields (used in 2+ tables)
    common_fields = {
        field: tables 
        for field, tables in field_usage.items() 
        if len(tables) >= 2
    }
    
    # High-confidence join fields
    join_fields = ['country', 'iso_code', 'year', 'idx', 'id', 'country_code']
    
    print(f"\n📊 Common Fields Analysis:")
    print(f"   Total unique fields: {len(field_usage)}")
    print(f"   Common fields (2+ tables): {len(common_fields)}")
    print(f"\n🔗 High-confidence join fields:")
    
    for field in join_fields:
        if field in common_fields:
            table_list = [t['table'] for t in common_fields[field]]
            print(f"   - {field}: {len(table_list)} tables - {', '.join(table_list[:5])}{'...' if len(table_list) > 5 else ''}")
    
    # Enhance each table with relationship information
    for table in context_data.get('tables', []):
        table_name = table.get('name')
        table_fields = [col.get('name') for col in table.get('schema', {}).get('columns', [])]
        
        # Find potential joins
        relationships = []
        related_tables = set()
        
        for field_name in table_fields:
            if field_name in common_fields and field_name in join_fields:
                # Find other tables with this field
                for other_table_info in common_fields[field_name]:
                    other_table = other_table_info['table']
                    if other_table != table_name:
                        related_tables.add(other_table)
                        relationships.append({
                            'field': field_name,
                            'related_table': other_table,
                            'confidence': 'high' if field_name in ['country', 'iso_code', 'year'] else 'medium'
                        })
        
        # Add to existing relationships or create new ones
        existing_relationships = table.get('relationships', [])
        
        # Generate relationship descriptions
        new_descriptions = []
        if 'iso_code' in table_fields or 'country' in table_fields:
            join_field = 'iso_code' if 'iso_code' in table_fields else 'country'
            other_tables = [r['related_table'] for r in relationships if r['field'] == join_field]
            if other_tables:
                new_descriptions.append(
                    f"Can be joined with {len(other_tables)} tables via `{join_field}`: " +
                    f"{', '.join(sorted(set(other_tables))[:3])}{'...' if len(set(other_tables)) > 3 else ''}"
                )
        
        if 'year' in table_fields:
            year_tables = [r['related_table'] for r in relationships if r['field'] == 'year']
            if year_tables:
                new_descriptions.append(
                    f"Time-series joins possible via `year` with: " +
                    f"{', '.join(sorted(set(year_tables))[:3])}{'...' if len(set(year_tables)) > 3 else ''}"
                )
        
        if 'idx' in table_fields or 'id' in table_fields:
            new_descriptions.append("Contains unique identifier for primary key operations")
        
        # Merge with existing relationships
        all_relationships = existing_relationships.copy()
        for desc in new_descriptions:
            if desc not in all_relationships:
                all_relationships.append(desc)
        
        table['relationships'] = all_relationships
        table['common_join_fields'] = [r['field'] for r in relationships if r['confidence'] == 'high']
    
    return context_data, common_fields

def main():
    """Main function"""
    context_file = Path('cache/context.json')
    
    if not context_file.exists():
        print(f"❌ Context file not found: {context_file}")
        sys.exit(1)
    
    print("🔍 Loading context.json...")
    with open(context_file, 'r', encoding='utf-8') as f:
        context_data = json.load(f)
    
    print(f"   ✅ Loaded {len(context_data.get('tables', []))} tables")
    
    # Analyze and enhance relationships
    enhanced_context, common_fields = analyze_relationships(context_data)
    
    # Create backup
    import datetime
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = context_file.parent / f"context_{timestamp}.json"
    
    with open(backup_file, 'w', encoding='utf-8') as f:
        json.dump(context_data, f, indent=2, ensure_ascii=False)
    print(f"\n💾 Created backup: {backup_file}")
    
    # Save enhanced context
    with open(context_file, 'w', encoding='utf-8') as f:
        json.dump(enhanced_context, f, indent=2, ensure_ascii=False)
    
    print(f"✅ Enhanced context saved to {context_file}")
    
    # Summary
    print(f"\n📈 Enhancement Summary:")
    tables_with_joins = sum(1 for t in enhanced_context['tables'] if t.get('common_join_fields'))
    print(f"   Tables with join fields: {tables_with_joins}/{len(enhanced_context['tables'])}")
    print(f"   Total relationships added/updated: {sum(len(t.get('relationships', [])) for t in enhanced_context['tables'])}")
    
    # Show sample
    print(f"\n📋 Sample enhanced table:")
    sample_table = enhanced_context['tables'][7]  # gallup_world_happiness_index
    print(f"   Table: {sample_table['name']}")
    print(f"   Join fields: {sample_table.get('common_join_fields', [])}")
    print(f"   Relationships:")
    for rel in sample_table.get('relationships', [])[:3]:
        print(f"      - {rel}")

if __name__ == '__main__':
    main()

