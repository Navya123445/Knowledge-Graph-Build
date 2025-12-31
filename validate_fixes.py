#!/usr/bin/env python3
"""Quick validation script to check if fixes are working"""

import sys
import os
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root / "contexual_intelligence"))

from dotenv import load_dotenv
from services.ontology.neo4j_client import Neo4jClient

load_dotenv()
client = Neo4jClient()

# Get the latest document ID from the terminal output
document_id = "doc_8d71a9e93e88"

print("=" * 80)
print("VALIDATION: Checking if fixes are working")
print("=" * 80)

# 1. Check critical DefinedTerms (Business, ApplicableLaw, Encumbrance)
print("\n1. Critical DefinedTerms Properties:")
print("-" * 80)
result = client.query("""
    MATCH (n:DefinedTerm)
    WHERE n.document_id = $document_id 
      AND n.name IN ['Business', 'ApplicableLaw', 'Encumbrance']
    RETURN n.name, 
           n.definition_source_clause IS NOT NULL as has_source, 
           n.page_number IS NOT NULL as has_page,
           n.definition_source_clause,
           n.page_number
    ORDER BY n.name
""", {"document_id": document_id})

if result:
    for r in result:
        status = "[OK]" if r['has_source'] and r['has_page'] else "[FAIL]"
        print(f"{status} {r['n.name']}:")
        print(f"   - definition_source_clause: {r['has_source']} ({r['n.definition_source_clause']})")
        print(f"   - page_number: {r['has_page']} ({r['n.page_number']})")
else:
    print("[FAIL] No critical DefinedTerms found")

# 2. Check all DefinedTerms summary
print("\n2. All DefinedTerms Properties Summary:")
print("-" * 80)
result = client.query("""
    MATCH (n:DefinedTerm)
    WHERE n.document_id = $document_id
    RETURN n.name, 
           n.definition_source_clause IS NOT NULL as has_source, 
           n.page_number IS NOT NULL as has_page
    ORDER BY n.name
""", {"document_id": document_id})

if result:
    total = len(result)
    missing_source = [r for r in result if not r['has_source']]
    missing_page = [r for r in result if not r['has_page']]
    
    print(f"Total DefinedTerms: {total}")
    print(f"Missing definition_source_clause: {len(missing_source)}")
    print(f"Missing page_number: {len(missing_page)}")
    
    if missing_source:
        print(f"\nMissing source ({len(missing_source)}): {[r['n.name'] for r in missing_source[:10]]}")
    if missing_page:
        print(f"Missing page ({len(missing_page)}): {[r['n.name'] for r in missing_page[:10]]}")

# 3. Check edge types
print("\n3. Edge Type Distribution:")
print("-" * 80)
result = client.query("""
    MATCH (n)-[r]->(m)
    WHERE n.document_id = $document_id OR m.document_id = $document_id
    RETURN type(r) as edge_type, count(*) as count
    ORDER BY count DESC
""", {"document_id": document_id})

if result:
    for r in result:
        print(f"{r['edge_type']}: {r['count']}")

# 4. Check semantic edges specifically
print("\n4. Semantic Edges (QUALIFIES, LIMITS, GOVERNED_BY, etc.):")
print("-" * 80)
result = client.query("""
    MATCH (n)-[r]->(m)
    WHERE (n.document_id = $document_id OR m.document_id = $document_id)
      AND type(r) IN ['QUALIFIES', 'LIMITS', 'GOVERNED_BY', 'RESTRICTED_BY', 
                      'SURVIVES_UNTIL', 'TRIGGERED_BY', 'GOVERNS', 'RESTRICTS']
    RETURN type(r) as edge_type, count(*) as count
    ORDER BY count DESC
""", {"document_id": document_id})

if result:
    total_semantic = sum(r['count'] for r in result)
    print(f"Total semantic edges: {total_semantic}")
    for r in result:
        print(f"  {r['edge_type']}: {r['count']}")
else:
    print("[FAIL] No semantic edges found")

print("\n" + "=" * 80)
print("Validation complete!")
print("=" * 80)

