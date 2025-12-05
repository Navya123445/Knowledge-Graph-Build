"""Quick script to check clauses in Neo4j"""
from services.ontology.neo4j_client import Neo4jClient

client = Neo4jClient()
matter_id = "loi_zephyr_test_001"

# Get document IDs
doc_query = "MATCH (d:Document {matter_id: $matter_id}) RETURN collect(d.id) as doc_ids"
doc_result = client.query(doc_query, {"matter_id": matter_id})
doc_ids = doc_result[0]['doc_ids'] if doc_result else []
print(f"Document IDs for matter: {doc_ids}")

# Check clauses with document_id
clause_query1 = "MATCH (c:Clause) WHERE c.document_id IN $doc_ids RETURN c.id as id, c.title as title, c.document_id as doc_id"
clauses1 = client.query(clause_query1, {"doc_ids": doc_ids})
print(f"\nClauses with document_id match: {len(clauses1)}")
for c in clauses1:
    print(f"  - {c.get('id')}: {c.get('title', 'N/A')[:50]} (doc_id: {c.get('doc_id')})")

# Check clauses with matter_id
clause_query2 = "MATCH (c:Clause) WHERE c.matter_id = $matter_id RETURN c.id as id, c.title as title, c.matter_id as matter_id"
clauses2 = client.query(clause_query2, {"matter_id": matter_id})
print(f"\nClauses with matter_id match: {len(clauses2)}")
for c in clauses2:
    print(f"  - {c.get('id')}: {c.get('title', 'N/A')[:50]} (matter_id: {c.get('matter_id')})")

# Check all clauses
all_clauses_query = "MATCH (c:Clause) RETURN c.id as id, c.title as title, c.document_id as doc_id, c.matter_id as matter_id LIMIT 10"
all_clauses = client.query(all_clauses_query, {})
print(f"\nTotal clauses in graph (sample of 10): {len(all_clauses)}")
for c in all_clauses:
    print(f"  - {c.get('id')}: {c.get('title', 'N/A')[:50]} (doc_id: {c.get('doc_id')}, matter_id: {c.get('matter_id')})")

# Check clause relationships to document
rel_query = """
MATCH (d:Document {matter_id: $matter_id})<-[:DEFINED_IN|OWNED_BY|REFERENCED_IN]-(c:Clause)
RETURN c.id as id, c.title as title, labels(c) as labels
"""
clauses_via_rel = client.query(rel_query, {"matter_id": matter_id})
print(f"\nClauses connected to document via relationships: {len(clauses_via_rel)}")
for c in clauses_via_rel:
    print(f"  - {c.get('id')}: {c.get('title', 'N/A')[:50]}")

# Check for LOI document specifically
if doc_ids:
    loi_doc_id = doc_ids[0]
    print(f"\n=== Checking clauses for LOI document: {loi_doc_id} ===")
    loi_clause_query = "MATCH (c:Clause {document_id: $doc_id}) RETURN c.id as id, c.title as title, c.clause_type as type, c.content as content"
    loi_clauses = client.query(loi_clause_query, {"doc_id": loi_doc_id})
    print(f"Clauses with document_id = {loi_doc_id}: {len(loi_clauses)}")
    for c in loi_clauses:
        print(f"  - ID: {c.get('id')}")
        print(f"    Title: {c.get('title', 'N/A')[:60]}")
        print(f"    Type: {c.get('type', 'N/A')}")
        content = c.get('content', '')
        if content:
            print(f"    Content preview: {content[:100]}...")

client.close()

