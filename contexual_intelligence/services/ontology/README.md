# Neo4j Client - Testing Guide

## Setup

1. **Install dependencies:**
   ```bash
   pip install neo4j>=5.14.0
   ```

2. **Configure environment variables in `.env`:**
   ```env
   NEO4J_URI=neo4j+s://your-instance.databases.neo4j.io
   NEO4J_API_KEY=your-api-key-here
   NEO4J_DATABASE=neo4j
   ```

## Initialize Schema

Before using the Neo4j client, initialize the schema (constraints and indexes):

```bash
python services/ontology/schema_init.py
```

This will create:
- Unique constraints on `matter_id`, `document_id`, `clause_id`, `atom_id`, `policy_id`, `party_id`
- Indexes on `tenant_id`, `matter_id`, `source_type`, `document_type`, `clause_type`

## Test Connection

```python
from services.ontology.neo4j_client import Neo4jClient

client = Neo4jClient()
if client.test_connection():
    print("✅ Connected to Neo4j!")
else:
    print("❌ Connection failed")
```

## Usage Example

```python
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType

# Initialize client
client = Neo4jClient()
client.connect()

# Create a Matter node
matter_props = {
    "matter_id": "matter_001",
    "tenant_id": "tenant_001",
    "name": "Acme Acquisition",
    "client_id": "client_001",
    "status": "active"
}
matter_id = client.create_node(NodeType.MATTER, matter_props)

# Create a Document node
doc_props = {
    "document_id": "doc_001",
    "title": "LOI - Acme Acquisition",
    "document_type": "LOI",
    "source_type": "pdf",
    "matter_id": "matter_001",
    "tenant_id": "tenant_001"
}
doc_id = client.create_node(NodeType.DOCUMENT, doc_props)

# Create relationship
client.create_relationship(
    source_id="matter_001",
    target_id="doc_001",
    edge_type=EdgeType.MATTER_HAS_DOCUMENT,
    source_label=NodeType.MATTER,
    target_label=NodeType.DOCUMENT
)

# Query
results = client.query(
    "MATCH (m:Matter {matter_id: $matter_id}) RETURN m",
    {"matter_id": "matter_001"}
)

# Close connection
client.close()
```

## Context Manager Usage

```python
with Neo4jClient() as client:
    # Client automatically connects
    matter_id = client.create_node(NodeType.MATTER, {...})
    # Client automatically closes on exit
```

