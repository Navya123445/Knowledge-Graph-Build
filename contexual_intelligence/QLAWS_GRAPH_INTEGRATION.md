# QLaws-Graph Integration Summary

This document describes the integration of `qlaws-graph` functionality into the `contexual_intelligence` pipeline.

## Overview

The integration merges the qlaws-graph Document → Clause → Term schema with the existing contextual_intelligence Matter Graph, allowing both systems to work with the same Neo4j database instance.

## Changes Made

### 1. Configuration Updates

**File: `config/settings.py`**
- Added `NEO4J_USER` and `NEO4J_PASSWORD` configuration variables
- Updated connection logic to support both API key (cloud) and basic auth (local)
- Default values match qlaws-graph configuration: `bolt://localhost:7687`, user: `neo4j`, password: `legaltech123`

**File: `env.example`**
- Updated Neo4j configuration section with new variables
- Added comments explaining authentication options

### 2. Neo4j Client Enhancements

**File: `services/ontology/neo4j_client.py`**
- Updated `connect()` method to support both API key and basic auth
- Added qlaws-graph compatible methods:
  - `create_document_with_terms()` - Create document nodes
  - `add_clause_with_terms()` - Add clauses with associated terms
  - `add_term_to_clause()` - Link terms to clauses
  - `get_document_graph()` - Retrieve document → clause → term graph

### 3. Ontology Schema Updates

**File: `config/ontology_schema.py`**
- Added `NodeType.TERM` to node types
- Added `EdgeType.HAS_TERM` for Clause → Term relationships
- Created `TermNode` dataclass for term properties
- Updated `ONTOLOGY_SCHEMA` registry to include Term nodes and HAS_TERM edges

### 4. Schema Initialization

**File: `services/ontology/neo4j_client.py`**
- Added Term constraints: `term_name_unique`
- Added Term indexes: `term_name_idx`
- Added Document client index: `document_client_idx` (for qlaws-graph compatibility)
- Attempts to create `doc_id` constraint for qlaws-graph compatibility (gracefully handles conflicts)

### 5. Graph Builder Integration

**File: `services/ontology/graph_builder.py`**
- Added `_extract_terms_from_clause()` method to extract legal terms from clause content
- Integrated term extraction into document processing pipeline
- Terms are automatically extracted and linked to clauses when building graphs

### 6. QLaws Graph Adapter

**File: `services/ontology/qlaws_graph_adapter.py`** (NEW)
- Created adapter class for qlaws-graph compatibility
- Provides high-level methods matching qlaws-graph API:
  - `create_document()` - Create documents
  - `add_clause()` - Add clauses with terms
  - `get_document_graph()` - Get graph structure
  - `add_term_to_clause()` - Add terms
  - `get_clauses_for_document()` - Query clauses
  - `get_terms_for_clause()` - Query terms

## Usage Examples

### Using the QLaws Graph Adapter

```python
from services.ontology import QLawsGraphAdapter

# Initialize adapter
adapter = QLawsGraphAdapter()

# Create a document
doc = adapter.create_document(
    doc_id="DOC-001",
    title="Purchase Agreement",
    client="Acme Corp"
)

# Add a clause with terms
adapter.add_clause(
    doc_id="DOC-001",
    clause_id="CLAUSE-001",
    text="Confidential Information means all non-public information...",
    clause_type="Confidentiality",
    terms=[
        {"name": "Confidential Information", "definition": "all non-public information"}
    ]
)

# Get document graph
graph = adapter.get_document_graph("DOC-001")
```

### Using Neo4j Client Directly

```python
from services.ontology import Neo4jClient

neo4j = Neo4jClient()
neo4j.connect()

# Create document with terms
doc = neo4j.create_document_with_terms(
    doc_id="DOC-001",
    title="Purchase Agreement",
    client="Acme Corp"
)

# Add term to clause
neo4j.add_term_to_clause(
    clause_id="CLAUSE-001",
    term_name="Purchase Price",
    definition="The total consideration paid"
)
```

### Automatic Term Extraction

When processing documents through `AutonomousGraphBuilder`, terms are automatically extracted:

```python
from services.ontology import AutonomousGraphBuilder
from config.schemas import Document

graph_builder = AutonomousGraphBuilder()

# Process document - terms will be automatically extracted
summary = graph_builder.build_graph_from_document(
    document=document,
    matter_id="MATTER-001"
)
```

## Database Schema

The integrated schema supports both:

1. **Contextual Intelligence Schema:**
   - Matter → Document → Clause → DecisionAtom
   - Policy, Party, Person, Organization nodes
   - Complex relationships (ALIGNS_WITH, VIOLATES, etc.)

2. **QLaws-Graph Schema:**
   - Document → Clause → Term
   - Simple containment relationships (CONTAINS, HAS_TERM)

Both schemas coexist in the same Neo4j database, allowing:
- Documents to have both DecisionAtoms and Terms
- Clauses to link to both DecisionAtoms and Terms
- Unified querying across both schemas

## Configuration

Update your `.env` file:

```env
# Neo4j Configuration (for local qlaws-graph)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=legaltech123
NEO4J_DATABASE=neo4j

# Or use API key for cloud instances
# NEO4J_URI=neo4j+s://your-instance.databases.neo4j.io
# NEO4J_API_KEY=your-api-key
```

## Running qlaws-graph Neo4j Instance

To use the same Neo4j instance as qlaws-graph:

```bash
cd qlaws-graph
docker-compose up -d
```

This starts Neo4j on `bolt://localhost:7687` with credentials:
- Username: `neo4j`
- Password: `legaltech123`

## Testing the Integration

1. **Test Connection:**
```python
from services.ontology import Neo4jClient

neo4j = Neo4jClient()
if neo4j.test_connection():
    print("Connected successfully!")
```

2. **Test Document Creation:**
```python
from services.ontology import QLawsGraphAdapter

adapter = QLawsGraphAdapter()
doc = adapter.create_document("TEST-001", "Test Doc", "Test Client")
print(f"Created document: {doc}")
```

3. **Test Graph Query:**
```python
graph = adapter.get_document_graph("TEST-001")
print(f"Graph has {len(graph)} records")
```

## Notes

- The integration maintains backward compatibility with existing contextual_intelligence code
- Term extraction uses simple pattern matching; can be enhanced with LLM-based extraction
- Both `document_id` and `doc_id` properties are supported for Document nodes
- Schema initialization handles constraint conflicts gracefully
- Terms and DecisionAtoms can coexist in the same clause

## Future Enhancements

1. Enhanced term extraction using LLM
2. Term-to-Term relationships (synonyms, related terms)
3. Term definitions from legal dictionaries
4. Cross-referencing between Terms and DecisionAtoms
5. Term-based search and query capabilities

