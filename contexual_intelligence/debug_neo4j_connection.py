"""Debug Neo4j connection without printing secrets"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config.settings import (
    NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, 
    NEO4J_API_KEY, NEO4J_DATABASE
)
from services.ontology.neo4j_client import Neo4jClient
import logging

logging.basicConfig(level=logging.INFO)

print("=" * 60)
print("Neo4j Connection Debug")
print("=" * 60)
print(f"URI: {NEO4J_URI}")
print(f"Database: {NEO4J_DATABASE}")
print(f"User: {NEO4J_USER}")
print(f"Password set: {'Yes' if NEO4J_PASSWORD and NEO4J_PASSWORD != 'your-neo4j-api-key' else 'No'}")
print(f"API Key set: {'Yes' if NEO4J_API_KEY and NEO4J_API_KEY.strip() else 'No'}")
print("=" * 60)

client = Neo4jClient()
result = client.test_connection()

if result:
    print("✅ Connection successful!")
else:
    print("❌ Connection failed - check logs above")
    print("\nTroubleshooting:")
    print("1. Is Neo4j running? Check: docker ps | grep legal_graph_db")
    print("2. Are credentials correct? Check .env file")
    print("3. Is port 7687 accessible? Check: telnet localhost 7687")

client.close()

