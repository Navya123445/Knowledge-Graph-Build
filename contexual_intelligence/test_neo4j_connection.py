"""Test Neo4j connection"""
from services.ontology import Neo4jClient
from config.settings import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD

print("=" * 60)
print("Neo4j Connection Test")
print("=" * 60)
print(f"URI: {NEO4J_URI}")
print(f"User: {NEO4J_USER}")
print(f"Password: {'*' * len(NEO4J_PASSWORD) if NEO4J_PASSWORD else '(not set)'}")
print()

client = Neo4jClient()
print("Attempting connection...")
result = client.test_connection()

if result:
    print("✓ SUCCESS: Connected to Neo4j!")
else:
    print("✗ FAILED: Could not connect to Neo4j")
    print("\nPossible issues:")
    print("  1. Neo4j container is not running")
    print("  2. Wrong connection URI or credentials")
    print("  3. Port 7687 is not accessible")
    print("\nTo start Neo4j:")
    print("  cd ../qlaws-graph")
    print("  docker-compose up -d")

