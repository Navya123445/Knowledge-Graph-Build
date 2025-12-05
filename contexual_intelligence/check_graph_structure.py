"""Check graph structure and verify matter_id"""
from services.ontology.neo4j_client import Neo4jClient

client = Neo4jClient()
client.connect()

print("="*80)
print("CHECKING GRAPH STRUCTURE")
print("="*80)

# Check Matters
print("\n1. Matters in graph:")
result = client.query("MATCH (m:Matter) RETURN m.matter_id as matter_id, m.tenant_id as tenant_id ORDER BY m.created_at DESC LIMIT 5")
for r in result:
    print(f"   - matter_id: {r.get('matter_id')}, tenant_id: {r.get('tenant_id')}")

# Check Documents
print("\n2. Documents (Zephyr/LOI):")
result = client.query("""
    MATCH (d:Document) 
    WHERE d.title CONTAINS 'Zephyr' OR d.title CONTAINS 'LOI'
    RETURN d.document_id as doc_id, d.title as title, d.matter_id as matter_id, d.tenant_id as tenant_id
    ORDER BY d.created_at DESC 
    LIMIT 3
""")
for r in result:
    print(f"   - doc_id: {r.get('doc_id')}, matter_id: {r.get('matter_id')}, title: {r.get('title')}")

# Check relationship types from Document
print("\n3. Relationship types from Document:")
result = client.query("""
    MATCH (d:Document)-[r]->(n)
    WHERE d.title CONTAINS 'Zephyr' OR d.title CONTAINS 'LOI'
    RETURN type(r) as rel_type, labels(n)[0] as target_label, count(*) as count
    ORDER BY count DESC
    LIMIT 10
""")
for r in result:
    print(f"   - {r.get('rel_type')} -> {r.get('target_label')}: {r.get('count')}")

# Check all relationship types in graph
print("\n4. All relationship types in graph:")
result = client.query("""
    MATCH ()-[r]->()
    RETURN type(r) as rel_type, count(*) as count
    ORDER BY count DESC
    LIMIT 20
""")
for r in result:
    print(f"   - {r.get('rel_type')}: {r.get('count')}")

# Check Decision Atoms
print("\n5. Decision Atoms:")
result = client.query("""
    MATCH (a:DecisionAtom)
    RETURN count(a) as count, collect(DISTINCT labels(a))[0] as labels
    LIMIT 1
""")
for r in result:
    print(f"   - Total count: {r.get('count')}")

# Check Decision Atoms for specific matter
print("\n6. Decision Atoms for matter 'zephyr_e2e_test_001':")
result = client.query("""
    MATCH (a:DecisionAtom)
    WHERE a.matter_id = 'zephyr_e2e_test_001' OR a.document_id CONTAINS '8cfe'
    RETURN count(a) as count
""")
for r in result:
    print(f"   - Count: {r.get('count')}")

# Check how Decision Atoms are connected
print("\n7. How Decision Atoms are connected:")
result = client.query("""
    MATCH (a:DecisionAtom)-[r]-()
    RETURN type(r) as rel_type, labels(startNode(r))[0] as start_label, labels(endNode(r))[0] as end_label, count(*) as count
    ORDER BY count DESC
    LIMIT 10
""")
for r in result:
    print(f"   - {r.get('rel_type')}: {r.get('start_label')} -> {r.get('end_label')} ({r.get('count')})")

# Check Clauses
print("\n8. Clauses:")
result = client.query("""
    MATCH (c:Clause)
    RETURN count(c) as count, collect(DISTINCT c.clause_id)[0..3] as sample_ids
""")
for r in result:
    print(f"   - Total count: {r.get('count')}")
    print(f"   - Sample IDs: {r.get('sample_ids')}")

# Check how Clauses are connected
print("\n9. How Clauses are connected:")
result = client.query("""
    MATCH (c:Clause)-[r]-()
    RETURN type(r) as rel_type, labels(startNode(r))[0] as start_label, labels(endNode(r))[0] as end_label, count(*) as count
    ORDER BY count DESC
    LIMIT 10
""")
for r in result:
    print(f"   - {r.get('rel_type')}: {r.get('start_label')} -> {r.get('end_label')} ({r.get('count')})")

# Check complete path from Matter to DecisionAtom
print("\n10. Complete path from Matter to DecisionAtom:")
result = client.query("""
    MATCH path = (m:Matter {matter_id: 'zephyr_e2e_test_001'})-[*1..5]-(a:DecisionAtom)
    RETURN length(path) as path_length, [r in relationships(path) | type(r)] as rel_types, count(*) as count
    ORDER BY path_length
    LIMIT 5
""")
for r in result:
    print(f"   - Path length: {r.get('path_length')}, Relationships: {r.get('rel_types')}, Count: {r.get('count')}")

client.close()
print("\n" + "="*80)

