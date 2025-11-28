# Technical Schema: Directory Structure & Pipeline Flow

## 📁 Directory Structure

```
contexual_intelligence/
│
├── 📂 api/                          # API Layer (FastAPI)
│   ├── __init__.py
│   ├── main.py                      # FastAPI app, REST endpoints
│   ├── middleware.py                # CORS, auth middleware
│   └── README.md
│
├── 📂 config/                        # Configuration & Schemas
│   ├── __init__.py
│   ├── settings.py                  # Environment variables, app config
│   ├── schemas.py                   # Pydantic models (Document, DecisionAtom)
│   └── ontology_schema.py           # Graph schema (NodeType, EdgeType, TermType)
│
├── 📂 services/                     # Core Service Modules
│   ├── __init__.py
│   │
│   ├── 📂 ingestion/                # Document Ingestion Service
│   │   ├── __init__.py
│   │   ├── document_ingestion_service.py  # PDF parsing, classification
│   │   └── clause_segmentation.py        # Clause boundary detection
│   │
│   ├── 📂 extraction/               # Decision Atom Extraction
│   │   ├── __init__.py
│   │   ├── decision_atom_extractor.py    # LLM-based extraction
│   │   └── README.md
│   │
│   ├── 📂 generation/               # LLM Service
│   │   ├── __init__.py
│   │   └── llm_service.py           # OpenAI/LLM integration
│   │
│   ├── 📂 matter/                   # Matter Management Service
│   │   ├── __init__.py
│   │   ├── matter_service.py        # Matter CRUD operations
│   │   ├── document_service.py      # Document management
│   │   └── postgres_setup.py        # Postgres schema setup
│   │
│   ├── 📂 ontology/                 # Matter Graph & Ontology Service
│   │   ├── __init__.py
│   │   ├── neo4j_client.py          # Neo4j connection & queries
│   │   ├── graph_builder.py         # Autonomous graph construction
│   │   ├── ontology_service.py      # Graph queries, Deal Facts retrieval
│   │   ├── policy_engine.py          # Policy compliance checking
│   │   ├── schema_init.py           # Graph schema initialization
│   │   └── README.md
│   │
│   ├── 📂 drafting/                 # Draft Generation Service
│   │   ├── __init__.py
│   │   ├── draft_generator.py       # SPA indemnity draft generation
│   │   └── clause_reasoner.py       # Clause dependency reasoning
│   │
│   └── 📂 provenance/                # Provenance & Decision Trace
│       ├── __init__.py
│       └── provenance_service.py   # Decision Trace logging & retrieval
│
├── 📂 tests/                        # Unit Tests
│   ├── __init__.py
│   ├── test_matter_service.py
│   └── test_ontology_service.py
│
├── 📂 test_docs/                    # Test Documents (LOI, SPA PDFs)
│   └── [various PDF files]
│
├── 📂 credentials/                  # API Credentials
│   └── credentials_gmail.json
│
├── 📂 weaviate_data/                # Weaviate Vector Store Data
│   ├── schema.db
│   ├── modules.db
│   └── legaldocument/               # Document embeddings
│
├── 📂 venv/                         # Python Virtual Environment
│
├── 📄 main.py                       # (if exists) Main entry point
├── 📄 requirements.txt              # Python dependencies
├── 📄 env.example                   # Environment variables template
├── 📄 README.md                     # Project documentation
├── 📄 SPRINT_CHECKLIST.md           # Development checklist
│
└── 📄 test_*.py                     # Integration test scripts
    ├── test_api_endpoints.py
    ├── test_day9_workflow.py
    ├── test_decision_atoms.py
    ├── test_draft_generation.py
    ├── test_end_to_end.py
    ├── test_ingestion.py
    └── test_policy_engine.py
```

---

## 🔄 Pipeline Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         API LAYER (FastAPI)                            │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │  api/main.py                                                     │  │
│  │  - POST /matters                                                 │  │
│  │  - POST /matters/{id}/documents                                 │  │
│  │  - GET  /matters/{id}/deal_facts                                │  │
│  │  - POST /matters/{id}/draft/indemnity                           │  │
│  │  - GET  /clauses/{id}/trace                                     │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      SERVICE LAYER                                      │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │  INGESTION PIPELINE                                              │  │
│  │  ┌───────────────────────────────────────────────────────────┐  │  │
│  │  │ services/ingestion/document_ingestion_service.py         │  │  │
│  │  │  ├─ PDF Parsing (pdfplumber → PyPDF2 fallback)           │  │  │
│  │  │  ├─ Document Classification (LOI/SPA/other)             │  │  │
│  │  │  └─ Text Extraction & Cleaning                           │  │  │
│  │  └───────────────────────────────────────────────────────────┘  │  │
│  │                              │                                   │  │
│  │                              ▼                                   │  │
│  │  ┌───────────────────────────────────────────────────────────┐  │  │
│  │  │ services/ingestion/clause_segmentation.py                │  │  │
│  │  │  └─ Clause Boundary Detection                            │  │  │
│  │  └───────────────────────────────────────────────────────────┘  │  │
│  └─────────────────────────────────────────────────────────────────┘  │
│                              │                                          │
│                              ▼                                          │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │  EXTRACTION PIPELINE                                             │  │
│  │  ┌───────────────────────────────────────────────────────────┐  │  │
│  │  │ services/extraction/decision_atom_extractor.py            │  │  │
│  │  │  ├─ LLM-based Decision Atom Extraction                    │  │  │
│  │  │  ├─ Extract: cap_percent, basket_type, survival, etc.    │  │  │
│  │  │  └─ Confidence Scoring                                    │  │  │
│  │  └───────────────────────────────────────────────────────────┘  │  │
│  └─────────────────────────────────────────────────────────────────┘  │
│                              │                                          │
│                              ▼                                          │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │  GRAPH BUILDING                                                  │  │
│  │  ┌───────────────────────────────────────────────────────────┐  │  │
│  │  │ services/ontology/graph_builder.py                       │  │  │
│  │  │  ├─ Create Matter Node                                   │  │  │
│  │  │  ├─ Create Document Node                                 │  │  │
│  │  │  ├─ Create Clause Nodes                                  │  │  │
│  │  │  ├─ Create DecisionAtom Nodes                            │  │  │
│  │  │  └─ Create Relationships (edges)                          │  │  │
│  │  └───────────────────────────────────────────────────────────┘  │  │
│  │                              │                                   │  │
│  │                              ▼                                   │  │
│  │  ┌───────────────────────────────────────────────────────────┐  │  │
│  │  │ services/ontology/neo4j_client.py                         │  │  │
│  │  │  └─ Neo4j Graph Database Operations                      │  │  │
│  │  └───────────────────────────────────────────────────────────┘  │  │
│  └─────────────────────────────────────────────────────────────────┘  │
│                              │                                          │
│                              ▼                                          │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │  DRAFT GENERATION PIPELINE                                       │  │
│  │  ┌───────────────────────────────────────────────────────────┐  │  │
│  │  │ services/drafting/draft_generator.py                     │  │  │
│  │  │  ├─ Retrieve Decision Atoms (Deal Facts)                │  │  │
│  │  │  ├─ Retrieve Precedents                                 │  │  │
│  │  │  ├─ Policy Evaluation                                   │  │  │
│  │  │  └─ Generate SPA Indemnity Draft                        │  │  │
│  │  └───────────────────────────────────────────────────────────┘  │  │
│  │                              │                                   │  │
│  │                              ▼                                   │  │
│  │  ┌───────────────────────────────────────────────────────────┐  │  │
│  │  │ services/generation/llm_service.py                       │  │  │
│  │  │  └─ LLM API Calls (OpenAI)                              │  │  │
│  │  └───────────────────────────────────────────────────────────┘  │  │
│  │                              │                                   │  │
│  │                              ▼                                   │  │
│  │  ┌───────────────────────────────────────────────────────────┐  │  │
│  │  │ services/provenance/provenance_service.py                │  │  │
│  │  │  └─ Log Decision Trace (source atoms, policies, etc.)  │  │  │
│  │  └───────────────────────────────────────────────────────────┘  │  │
│  └─────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      DATA LAYER                                         │
│                                                                         │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐   │
│  │   Neo4j Graph    │  │   Postgres SQL   │  │   Weaviate        │   │
│  │   Database       │  │   Database       │  │   Vector Store     │   │
│  │                  │  │                  │  │                   │   │
│  │  - Matter Graph  │  │  - Matters      │  │  - Document       │   │
│  │  - Nodes         │  │  - Documents     │  │    Embeddings     │   │
│  │  - Edges         │  │  - Clauses       │  │  - Semantic        │   │
│  │  - DecisionAtoms │  │  - Versions     │  │    Search         │   │
│  └──────────────────┘  └──────────────────┘  └──────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 🔗 Service Dependencies Graph

```
┌─────────────────────────────────────────────────────────────────────┐
│                         api/main.py                                 │
│  (FastAPI Application - Entry Point)                                │
└─────────────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
┌───────────────┐    ┌───────────────┐    ┌───────────────┐
│ MatterService │    │ Document      │    │ Ontology     │
│               │    │ Ingestion     │    │ Service       │
│ - CRUD        │    │ Service       │    │               │
│ - Postgres    │    │ - PDF Parse   │    │ - Graph Query │
└───────────────┘    │ - Classify    │    │ - Deal Facts  │
                     └───────┬───────┘    └───────┬───────┘
                             │                    │
                             ▼                    ▼
                    ┌─────────────────┐  ┌─────────────────┐
                    │ Decision Atom   │  │ Graph Builder   │
                    │ Extractor       │  │                 │
                    │                 │  │ - Build Graph   │
                    │ - LLM Extract   │  │ - Create Nodes  │
                    └────────┬────────┘  │ - Create Edges  │
                             │           └────────┬────────┘
                             │                    │
                             └──────────┬─────────┘
                                        │
                                        ▼
                              ┌─────────────────┐
                              │   Neo4j Client  │
                              │                 │
                              │ - Graph DB      │
                              └─────────────────┘
                                        │
        ┌───────────────────────────────┼───────────────────────────────┐
        │                               │                               │
        ▼                               ▼                               ▼
┌───────────────┐            ┌───────────────┐            ┌───────────────┐
│ Draft         │            │ Policy        │            │ Provenance    │
│ Generator     │            │ Engine        │            │ Service       │
│               │            │               │            │               │
│ - Generate    │            │ - Evaluate    │            │ - Log Trace   │
│ - Precedents  │            │ - Violations  │            │ - Retrieve    │
└───────┬───────┘            └───────┬───────┘            └───────┬───────┘
        │                            │                            │
        └────────────┬───────────────┴────────────┬──────────────┘
                     │                            │
                     ▼                            ▼
            ┌─────────────────┐          ┌─────────────────┐
            │   LLM Service   │          │  Clause         │
            │                 │          │  Reasoner       │
            │ - OpenAI API    │          │                 │
            │ - Text Gen      │          │ - Dependencies  │
            └─────────────────┘          │ - Consistency   │
                                        └─────────────────┘
```

---

## 📊 Data Flow: LOI → SPA Draft Generation

```
┌──────────────────────────────────────────────────────────────────────┐
│  STEP 1: Document Upload                                             │
│  POST /matters/{matter_id}/documents                                 │
└──────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│  STEP 2: Document Ingestion                                          │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ DocumentIngestionService.ingest_document()                  │   │
│  │  ├─ Parse PDF (pdfplumber/PyPDF2)                          │   │
│  │  ├─ Classify Document Type (LOI/SPA/other)                 │   │
│  │  └─ Extract & Clean Text                                    │   │
│  └──────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│  STEP 3: Clause Segmentation                                         │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ ClauseSegmentation.segment_document()                       │   │
│  │  └─ Identify Indemnity-Related Sections                     │   │
│  └──────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│  STEP 4: Decision Atom Extraction                                    │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ DecisionAtomExtractor.extract_atoms()                        │   │
│  │  ├─ LLM Prompt: Extract Deal Facts                           │   │
│  │  ├─ Parse: cap_percent, basket_type, survival, escrow, etc. │   │
│  │  └─ Confidence Scoring                                       │   │
│  └──────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│  STEP 5: Graph Building                                             │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ AutonomousGraphBuilder.build_graph_from_document()          │   │
│  │  ├─ Create Matter Node (if new)                             │   │
│  │  ├─ Create Document Node                                    │   │
│  │  ├─ Create Clause Nodes                                     │   │
│  │  ├─ Create DecisionAtom Nodes                               │   │
│  │  └─ Create Relationships:                                    │   │
│  │      - MATTER_HAS_DOCUMENT                                   │   │
│  │      - DOCUMENT_HAS_CLAUSE                                   │   │
│  │      - CLAUSE_HAS_DECISION_ATOM                              │   │
│  └──────────────────────────────────────────────────────────────┘   │
│                              │                                       │
│                              ▼                                       │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ Neo4jClient (Persist to Graph DB)                           │   │
│  └──────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│  STEP 6: Draft Generation Request                                   │
│  POST /matters/{matter_id}/draft/indemnity                           │
└──────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│  STEP 7: Retrieve Context                                           │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ OntologyService.get_matter_deal_facts(matter_id)            │   │
│  │  └─ Get all Decision Atoms for matter                       │   │
│  │                                                              │   │
│  │ OntologyService.find_precedent_documents()                  │   │
│  │  └─ Find similar matters by Decision Atoms                  │   │
│  │                                                              │   │
│  │ PolicyEngine.evaluate_policy(decision_atoms)               │   │
│  │  └─ Check policy compliance                                 │   │
│  └──────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│  STEP 8: Generate Draft                                             │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ DraftGenerator.generate_indemnity_draft()                   │   │
│  │  ├─ Build Prompt:                                           │   │
│  │  │   - Decision Atoms (Deal Facts)                         │   │
│  │  │   - Policy Constraints                                   │   │
│  │  │   - Precedent Clauses                                    │   │
│  │  ├─ LLMService.generate_text()                              │   │
│  │  └─ Return SPA Indemnity Sections                           │   │
│  └──────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│  STEP 9: Log Provenance                                             │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ ProvenanceService.log_draft_generation()                     │   │
│  │  ├─ Source Decision Atoms                                   │   │
│  │  ├─ Policies Evaluated                                      │   │
│  │  ├─ Precedents Referenced                                   │   │
│  │  └─ Create Decision Trace                                   │   │
│  └──────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│  STEP 10: Return Draft                                              │
│  Response: {                                                        │
│    "draft_text": "...",                                             │
│    "decision_atoms_used": [...],                                    │
│    "metadata": {...}                                                 │
│  }                                                                   │
└──────────────────────────────────────────────────────────────────────┘
```

---

## 🗄️ Database Schema Overview

### Neo4j Graph Database
```
Nodes:
  - Matter (matter_id, tenant_id, name, status)
  - Document (document_id, title, document_type, file_path)
  - Clause (clause_id, clause_type, text, version_number)
  - DecisionAtom (atom_id, name, value, value_type, source_type)
  - PolicyRule (policy_id, condition_expression, action)
  - Party, Person, Organization, Industry, Jurisdiction

Edges:
  - MATTER_HAS_DOCUMENT
  - DOCUMENT_HAS_CLAUSE
  - CLAUSE_HAS_DECISION_ATOM
  - DECISION_ATOM_AFFECTS_CLAUSE
  - DECISION_ATOM_VIOLATES_POLICY
  - CLAUSE_DEPENDS_ON
  - ... (see ontology_schema.py)
```

### Postgres SQL Database
```
Tables:
  - matters (matter_id, tenant_id, name, client_id, status)
  - documents (document_id, matter_id, title, document_type, file_path)
  - clauses (clause_id, document_id, clause_type, text, version_number)
  - clause_versions (version_id, clause_id, text, created_at)
  - decision_atoms (atom_id, matter_id, name, value, value_type, source_type)
  - policy_rules (policy_id, tenant_id, condition_expression, action)
  - provenance_records (trace_id, clause_id, matter_id, decision_atoms_used, ...)
```

### Weaviate Vector Store
```
Collections:
  - legaldocument
    - Properties: document_id, title, content, matter_id, embeddings
    - Used for: Semantic search, precedent retrieval
```

---

## 🔧 Configuration Files

```
config/
├── settings.py          # Environment variables, app configuration
├── schemas.py           # Pydantic models (Document, DecisionAtom, etc.)
└── ontology_schema.py   # Graph schema definitions
    ├── NodeType enum
    ├── EdgeType enum
    ├── TermType enum
    └── Node/Edge dataclasses
```

---

## 🧪 Testing Structure

```
Root Level Test Files:
├── test_api_endpoints.py      # API endpoint tests
├── test_day9_workflow.py      # Day 9 workflow tests
├── test_decision_atoms.py      # Decision Atom extraction tests
├── test_draft_generation.py    # Draft generation tests
├── test_end_to_end.py          # End-to-end pipeline tests
├── test_ingestion.py           # Document ingestion tests
└── test_policy_engine.py       # Policy engine tests

tests/ (Unit Tests):
├── test_matter_service.py      # Matter service unit tests
└── test_ontology_service.py    # Ontology service unit tests
```

---

## 📝 Key Files Reference

| File | Purpose |
|------|---------|
| `api/main.py` | FastAPI application, REST API endpoints |
| `services/ingestion/document_ingestion_service.py` | PDF parsing, document classification |
| `services/extraction/decision_atom_extractor.py` | Extract Decision Atoms from documents |
| `services/ontology/graph_builder.py` | Build Matter Graph from documents |
| `services/ontology/neo4j_client.py` | Neo4j database operations |
| `services/ontology/ontology_service.py` | Graph queries, Deal Facts retrieval |
| `services/drafting/draft_generator.py` | Generate SPA indemnity drafts |
| `services/ontology/policy_engine.py` | Policy compliance checking |
| `services/provenance/provenance_service.py` | Decision Trace logging |
| `config/schemas.py` | Pydantic data models |
| `config/ontology_schema.py` | Graph schema definitions |

---

**Last Updated**: 2025-01-XX
**Version**: 1.0.0

