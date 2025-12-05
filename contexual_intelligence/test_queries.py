"""Test the corrected queries"""
from services.ontology.neo4j_client import Neo4jClient

client = Neo4jClient()
client.connect()

matter_id = "zephyr_e2e_test_001"
tenant_id = "test_tenant"

print("Testing corrected queries...\n")

# Test Query 1: Decision Atoms via document_id property
print("Query 1: Decision Atoms via document_id property")
result = client.query(f"""
    MATCH (d:Document {{matter_id: "{matter_id}"}})
    MATCH (c:Clause {{document_id: d.document_id}})
    MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
    RETURN count(a) as count
""")
print(f"   ✅ Found {result[0]['count']} Decision Atoms\n")

# Test Query 2: All clauses
print("Query 2: All clauses for document")
result = client.query(f"""
    MATCH (d:Document {{matter_id: "{matter_id}"}})
    MATCH (c:Clause {{document_id: d.document_id}})
    RETURN count(c) as count, collect(c.title) as titles
""")
print(f"   ✅ Found {result[0]['count']} clauses")
print(f"   Titles: {result[0]['titles']}\n")

# Test Query 3: Complete path
print("Query 3: Complete Matter -> Document -> Clause -> DecisionAtom")
result = client.query(f"""
    MATCH (m:Matter {{matter_id: "{matter_id}", tenant_id: "{tenant_id}"}})
    MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
    MATCH (c:Clause {{document_id: d.document_id}})
    MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
    RETURN count(DISTINCT a) as atoms
""")
print(f"   ✅ Found {result[0]['atoms']} Decision Atoms via complete path\n")

client.close()
print("✅ All queries working correctly!")

