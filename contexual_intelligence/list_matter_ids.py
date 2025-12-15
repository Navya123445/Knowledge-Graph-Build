"""List 5 matter IDs from Neo4j"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from services.ontology.neo4j_client import Neo4jClient

client = Neo4jClient()
if not client.connect():
    print("❌ Failed to connect to Neo4j")
    sys.exit(1)

query = """
MATCH (m:Matter)
RETURN m.matter_id as matter_id, m.name as name, m.tenant_id as tenant_id
ORDER BY m.matter_id
LIMIT 5
"""

results = client.query(query)

if results:
    print("=" * 60)
    print("Matter IDs in Neo4j")
    print("=" * 60)
    for i, record in enumerate(results, 1):
        print(f"{i}. Matter ID: {record['matter_id']}")
        if record.get('name'):
            print(f"   Name: {record['name']}")
        if record.get('tenant_id'):
            print(f"   Tenant: {record['tenant_id']}")
        print()
    print("=" * 60)
else:
    print("No matters found in Neo4j database.")

client.close()

