"""Check how clauses are connected to documents"""
from services.ontology.neo4j_client import Neo4jClient

client = Neo4jClient()
client.connect()

print("="*80)
print("CHECKING CLAUSE CONNECTIONS")
print("="*80)

# Check clauses and their document_id
print("\n1. Clauses with document_id:")
result = client.query("""
    MATCH (c:Clause)
    RETURN c.clause_id as clause_id, c.document_id as document_id, c.title as title
    LIMIT 5
""")
for r in result:
    print(f"   - clause_id: {r.get('clause_id')}, document_id: {r.get('document_id')}, title: {r.get('title', 'N/A')[:50]}")

# Check if DOCUMENT_HAS_CLAUSE relationship exists
print("\n2. DOCUMENT_HAS_CLAUSE relationships:")
result = client.query("""
    MATCH (d:Document)-[r:DOCUMENT_HAS_CLAUSE]->(c:Clause)
    RETURN count(r) as count
""")
for r in result:
    print(f"   - Count: {r.get('count')}")

# Check all relationships from Document
print("\n3. All relationships FROM Document:")
result = client.query("""
    MATCH (d:Document {document_id: 'doc_8cfe742dd3e6'})-[r]->(n)
    RETURN type(r) as rel_type, labels(n)[0] as target_label, count(*) as count
    ORDER BY count DESC
""")
for r in result:
    print(f"   - {r.get('rel_type')} -> {r.get('target_label')}: {r.get('count')}")

# Check path from Document to Clause
print("\n4. Path from Document to Clause:")
result = client.query("""
    MATCH path = (d:Document {document_id: 'doc_8cfe742dd3e6'})-[*1..3]-(c:Clause)
    RETURN [r in relationships(path) | type(r)] as rel_types, length(path) as path_len, count(*) as count
    ORDER BY path_len
    LIMIT 5
""")
for r in result:
    print(f"   - Path length: {r.get('path_len')}, Relationships: {r.get('rel_types')}, Count: {r.get('count')}")

# Check if we can query Decision Atoms via document_id property
print("\n5. Decision Atoms via document_id property:")
result = client.query("""
    MATCH (a:DecisionAtom)
    WHERE a.document_id = 'doc_8cfe742dd3e6' OR a.document_id CONTAINS '8cfe'
    RETURN count(a) as count, collect(a.name)[0..5] as sample_names
""")
for r in result:
    print(f"   - Count: {r.get('count')}, Sample names: {r.get('sample_names')}")

# Check Decision Atoms via clause_id
print("\n6. Decision Atoms via clause_id property:")
result = client.query("""
    MATCH (a:DecisionAtom)
    WHERE a.clause_id IS NOT NULL
    RETURN count(a) as count, collect(DISTINCT a.clause_id)[0..5] as clause_ids
""")
for r in result:
    print(f"   - Count: {r.get('count')}, Clause IDs: {r.get('clause_ids')}")

client.close()

