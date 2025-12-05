"""
Clear Neo4j database completely - removes ALL nodes and relationships
"""

from services.ontology.neo4j_client import Neo4jClient

print("\n" + "="*100)
print("CLEARING NEO4J DATABASE COMPLETELY")
print("="*100)

client = Neo4jClient()
client.connect()

# Clear everything
print("\n[Step 1] Deleting all nodes and relationships...")
print("-"*100)

clear_query = """
MATCH (n)
DETACH DELETE n
"""

try:
    result = client.query(clear_query)
    print("✓ All nodes and relationships deleted")
except Exception as e:
    print(f"Error during cleanup: {e}")

# Verify database is empty
print("\n[Step 2] Verifying database is empty...")
print("-"*100)

count_query = """
MATCH (n)
RETURN count(n) as total_nodes
"""

try:
    result = client.query(count_query)
    node_count = result[0]["total_nodes"] if result else 0
    print(f"✓ Database cleared: {node_count} nodes remaining")
    
    if node_count > 0:
        print(f"⚠️  Warning: {node_count} nodes still exist")
    else:
        print("✅ Database is completely empty")
except Exception as e:
    print(f"Error verifying: {e}")

client.close()
print("\n" + "="*100)
print("DATABASE CLEARED")
print("="*100)

