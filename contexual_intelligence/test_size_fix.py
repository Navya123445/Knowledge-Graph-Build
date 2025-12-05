"""Test the COUNT {} syntax fix"""
from services.ontology.neo4j_client import Neo4jClient

client = Neo4jClient()
client.connect()

print("Testing COUNT {} syntax (replacement for deprecated size())...\n")

# Test the fixed query
query = """
MATCH (c:Clause {document_id: "doc_8cfe742dd3e6"})
RETURN c.title as clause_title, 
       COUNT { (c)-[:CLAUSE_HAS_DECISION_ATOM]->() } as atoms_count
ORDER BY atoms_count DESC
"""

result = client.query(query)
print("✅ Query executed successfully!")
print("\nResults:")
for r in result:
    print(f"  - {r['clause_title']}: {r['atoms_count']} Decision Atoms")

client.close()
print("\n✅ COUNT {} syntax works correctly!")

