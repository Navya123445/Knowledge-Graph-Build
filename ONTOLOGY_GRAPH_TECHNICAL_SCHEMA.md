# Ontology Graph Technical Schema & Pipeline Documentation

## Table of Contents
1. [Overview](#overview)
2. [Neo4j Graph Schema](#neo4j-graph-schema)
3. [Pipeline Flow](#pipeline-flow)
4. [Output CSV Schema](#output-csv-schema)
5. [Node Types Reference](#node-types-reference)
6. [Edge Types Reference](#edge-types-reference)

---

## Overview

The Legal Ontology Graph Pipeline is an autonomous, agentic system that ingests legal documents (PDFs, Word docs, emails) and builds a comprehensive knowledge graph in Neo4j. The graph represents legal concepts, relationships, obligations, parties, and decision atoms extracted from documents.

### Key Capabilities
- **Document Ingestion**: Parses PDFs with OCR correction
- **Clause Segmentation**: Identifies and segments legal clauses
- **Node Extraction**: Extracts 50+ node types (parties, terms, concepts, obligations, SPA module nodes, graph layer nodes)
- **Relationship Building**: Creates 60+ edge types connecting nodes
- **Decision Atom Extraction**: Extracts typed legal values (purchase price, survival periods, SAFE/Convertible Note terms, etc.) with enhanced validation
- **Graph Export**: Exports complete graph to CSV for analysis
- **Three-Layer Architecture**: Matter Graph (instance), Clause Graph (library), Policy Graph (firm)
- **Production-Ready Features**: Robust error handling, automatic post-processing, multi-tier fallback systems, quality validation, retry logic

---

## Neo4j Graph Schema

### Graph Structure Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    MATTER (Root Node)                        │
│  - matter_id, name, status, client_id, tenant_id            │
└────────────────────┬────────────────────────────────────────┘
                     │ MATTER_HAS_DOCUMENT
                     ▼
┌─────────────────────────────────────────────────────────────┐
│                    DOCUMENT                                  │
│  - document_id, title, document_type, source_type,          │
│    file_path, matter_id                                     │
└──────┬──────────────────────────────┬───────────────────────┘
       │ DOCUMENT_HAS_CLAUSE          │ DOCUMENT_HAS_SCHEDULE
       ▼                              ▼
┌──────────────────┐          ┌──────────────────┐
│     CLAUSE       │          │    SCHEDULE       │
│  - clause_id,    │          │  - schedule_id,   │
│    title,        │          │    name,          │
│    clause_type,  │          │    schedule_type │
│    content       │          └───────────────────┘
└──────┬───────────┘
       │ CLAUSE_HAS_DECISION_ATOM
       ▼
┌─────────────────────────────────────────────────────────────┐
│              DECISION_ATOM (Typed Legal Values)             │
│  - atom_id, name (TermType), value, value_type,            │
│    source_type, confidence_score, clause_id                 │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                    ONTOLOGY NODES                            │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ DefinedTerm  │  │ LegalConcept │  │EconomicTerm  │      │
│  │ - name       │  │ - name       │  │ - name       │      │
│  │ - definition │  │ - definition │  │ - value      │      │
│  │ - source     │  │ - triggers   │  │ - currency   │      │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
│         │                  │                  │              │
│         │ DEFINED_IN       │ QUALIFIES        │ CALCULATED_  │
│         │ REFERENCED_IN    │ TRIGGERS         │ FROM         │
│         │ CLAUSE_DEFINES   │                  │              │
│         │                  │                  │              │
│         └──────────────────┴──────────────────┘              │
│                          │                                    │
│                          ▼                                    │
│                  ┌──────────────┐                            │
│                  │    CLAUSE    │                            │
│                  └──────┬───────┘                            │
│                         │ SELECTED_FROM                      │
│                         ▼                                    │
│              ┌──────────────────┐                            │
│              │ ClauseTemplate   │ (Clause Graph - Library)    │
│              └──────────────────┘                            │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │    PARTY     │  │  OBLIGATION  │  │TimingConcept │      │
│  │ - name       │  │ - description │  │ - name       │      │
│  │ - party_type │  │ - party       │  │ - duration   │      │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
│         │                  │                  │              │
│         │ OBLIGATED_TO     │ SURVIVES_UNTIL   │ DUE_AT       │
│         │ GUARANTEES       │ BACKED_BY         │              │
│         │ HAS_ROLE         │                  │              │
│         │                  │                  │              │
│         └──────────────────┴──────────────────┘              │
│                          │                                    │
│                          ▼                                    │
│              ┌──────────────────┐                            │
│              │   PartyRole      │                            │
│              │ - role_name      │                            │
│              │ - role_type      │                            │
│              └──────────────────┘                            │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │   EVIDENCE   │  │     RISK     │  │  THRESHOLD   │      │
│  │ - evidence_  │  │ - risk_type  │  │ - threshold_ │      │
│  │   type       │  │ - severity   │  │   type       │      │
│  │ - content    │  │ - mitigation │  │ - value      │      │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
│         │                  │                  │              │
│         │ DISCLOSED_IN      │ CAPPED_BY        │              │
│         │                   │ SUBJECT_TO       │              │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │              SPA MODULE NODES                        │   │
│  │  Consideration, RepresentationsWarranties,          │   │
│  │  Covenants, IndemnityLimitations, DisclosureSchedules│   │
│  │  EscrowArrangement, SurvivalPeriod, DealStructure,   │   │
│  │  EquityInstrument, Cap, Basket                       │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │              POLICY GRAPH NODES                      │   │
│  │  PolicyRule, PolicyEvaluation, PolicyDecision,      │   │
│  │  PolicyFlag                                          │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

### Base Node Properties

All nodes in Neo4j share these base properties:

```python
{
    "id": "uuid",                    # Unique node identifier
    "tenant_id": "default",          # Multi-tenant isolation
    "created_at": "ISO8601",         # Creation timestamp
    "updated_at": "ISO8601",         # Last update timestamp
    "metadata": {}                   # Additional metadata dict
}
```

### Node Labels

Nodes can have **multiple labels** in Neo4j:
- **Primary Label**: Node type (e.g., `DefinedTerm`, `Party`, `Clause`)
- **Secondary Labels**: Additional classifications (e.g., `LegalConcept`, `EconomicTerm`)

Example: A node can be labeled as both `DefinedTerm` and `Term` if it's a defined term.

---

## Pipeline Flow

### Stage 1: Document Ingestion

```
┌─────────────────────────────────────────────────────────────┐
│ 1.1 File Validation                                         │
│     - Check file exists                                     │
│     - Validate file size                                    │
│     - Detect file type (PDF, DOCX, etc.)                   │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 1.2 PDF Parsing                                             │
│     - Extract text using PyMuPDF (fitz)                    │
│     - Extract metadata (title, pages, etc.)                │
│     - Cache parsed content                                  │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 1.3 OCR Correction                                          │
│     - Detect garbled text (regex patterns)                 │
│     - Apply regex corrections (40+ patterns)                │
│     - LLM-based correction for complex garbled text         │
│     - Correct legal terms (Seller, Buyer, Guarantor, etc.) │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 1.4 Document Classification                                 │
│     - Classify document type (SPA, LOI, etc.)              │
│     - Load document-specific patterns from repository       │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 1.5 Create Document Node                                    │
│     - Generate document_id                                  │
│     - Create Document node in Neo4j                        │
│     - Link to Matter node                                   │
└─────────────────────────────────────────────────────────────┘
```

**Output**: Document node created in Neo4j with cleaned text content.

---

### Stage 2: Clause Segmentation

```
┌─────────────────────────────────────────────────────────────┐
│ 2.1 Text Analysis                                           │
│     - Identify clause boundaries (numbered sections)       │
│     - Detect clause titles (e.g., "1.1 Definitions")      │
│     - Extract clause hierarchy                              │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 2.2 Clause Extraction                                        │
│     - Segment document into clauses                        │
│     - Extract clause metadata (title, type, page numbers)  │
│     - Store clause content                                  │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 2.3 Create Clause Nodes                                     │
│     - Generate clause_id for each clause                   │
│     - Create Clause node in Neo4j                          │
│     - Link to Document node (DOCUMENT_HAS_CLAUSE)          │
└─────────────────────────────────────────────────────────────┘
```

**Output**: Multiple Clause nodes created, linked to Document node.

---

### Stage 3: Graph Building & Extraction (Enhanced with Production Features)

This is the most complex stage with multiple parallel extraction processes:

```
┌─────────────────────────────────────────────────────────────┐
│ 3.1 Pattern Loading                                         │
│     - Load extraction patterns from document_type_repository│
│     - Filter patterns by document type                      │
│     - Load node patterns (DefinedTerm, EconomicTerm, etc.) │
│     - Load relationship patterns                            │
│     - Detect document type (SAFE/Convertible Note vs SPA)   │
│     - Select appropriate extraction schema                   │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 3.2 Decision Atom Extraction                                │
│     - Extract typed legal values from clauses               │
│     - Types: purchase_price, cap_percent, survival_months,   │
│              basket_amount, basket_amount_tipping_percent,  │
│              de_minimis_percent, principal_amount,         │
│              conversion_cap_amount, pro_rata_right, etc.    │
│     - Enhanced validation and quality scoring               │
│     - SAFE/Convertible Note term extraction                 │
│     - Create DecisionAtom nodes                             │
│     - Link to Clause (CLAUSE_HAS_DECISION_ATOM)            │
│     - Error handling with graceful degradation             │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 3.3 Critical Node Extraction (Parallel)                    │
│                                                             │
│  ┌──────────────────┐  ┌──────────────────┐              │
│  │ DefinedTerm       │  │ EconomicTerm      │              │
│  │ Extractor         │  │ Extractor         │              │
│  │ - Business        │  │ - PurchasePrice   │              │
│  │ - EffectiveTime   │  │ - WorkingCapital  │              │
│  │ - BusinessDay     │  │ - NetDebt         │              │
│  └────────┬──────────┘  └────────┬──────────┘              │
│           │                      │                          │
│  ┌──────────────────┐  ┌──────────────────┐              │
│  │ LegalConcept      │  │ Party            │              │
│  │ Extractor         │  │ Extractor        │              │
│  │ - MAE             │  │ - Seller         │              │
│  │ - Breach          │  │ - Buyer          │              │
│  │ - ThirdPartyConsent│ │ - Guarantors     │              │
│  └────────┬──────────┘  └────────┬──────────┘              │
│           │                      │                          │
│  ┌──────────────────┐  ┌──────────────────┐              │
│  │ TimingConcept    │  │ LegalEntity      │              │
│  │ Extractor        │  │ Extractor        │              │
│  │ - EffectiveTime  │  │ - ZephyrEntity   │              │
│  │ - BusinessDay    │  │                  │              │
│  │ - TimePeriod     │  │                  │              │
│  └────────┬──────────┘  └────────┬──────────┘              │
│           │                      │                          │
│           └──────────┬───────────┘                          │
│                     ▼                                        │
│         ┌───────────────────────┐                           │
│         │ Create Nodes in Neo4j │                           │
│         └───────────────────────┘                           │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 3.4 Relationship Building                                    │
│     - DefinedTerm → Clause (DEFINED_IN)                     │
│     - EconomicTerm → EconomicTerm (CALCULATED_FROM)          │
│     - Party → Obligation (OBLIGATED_TO)                     │
│     - Qualifier → Warranty (QUALIFIES)                      │
│     - Obligation → TimingConcept (DUE_AT)                   │
│     - ... (50+ relationship types)                           │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 3.5 Node Promotion                                           │
│     - Promote DefinedTerm → Party (if party name)          │
│     - Promote LegalEntity → Party (if guarantor)            │
│     - Create ObligationSet nodes (grouped obligations)      │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 3.6 Relationship Enhancement                                 │
│     - Add party relationship edges (BACKED_BY)              │
│     - Add guarantee relationships (GUARANTEES)              │
│     - Add survival relationships (SURVIVES_UNTIL)           │
│     - Enhanced party name enrichment                        │
│     - Multi-tier party extraction (Decision Atoms → Graph → LLM)│
└─────────────────────────────────────────────────────────────┘
```

**Output**: Complete ontology graph with nodes and relationships in Neo4j.

---

### Stage 4: Draft Generation (Production-Ready)

```
┌─────────────────────────────────────────────────────────────┐
│ 4.1 Document Type Detection                                 │
│     - Analyze Decision Atoms for SAFE indicators           │
│     - Check document title for type keywords                │
│     - Select appropriate template (SAFE vs SPA)              │
│     - Load document-specific configuration                   │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 4.2 Party Extraction (3-Tier Fallback)                      │
│     - Tier 1: Extract from Decision Atoms                   │
│       (company_name, target_company, investor_name)         │
│     - Tier 2: Extract from Graph Database                   │
│       (Party nodes with relationships)                       │
│     - Tier 3: LLM Extraction (fallback)                      │
│     - Map company_name to both "company" and "target" roles │
│     - Quality validation and confidence scoring             │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 4.3 Draft Generation                                         │
│     - Generate draft using LLM with retry logic (3 attempts)│
│     - Style-aware generation with reference SPAs            │
│     - Error handling with graceful degradation             │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 4.4 Post-Processing Pipeline                                │
│     - Fix party name corruption                             │
│     - Replace generic names ("The Company" → actual name)   │
│     - Fix duplicate section numbering                       │
│     - Correct calculation errors (basket, de minimis)         │
│     - Each step has error handling (continues on failure)  │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 4.5 Quality Validation                                       │
│     - Validate section numbering                            │
│     - Check for generic placeholders                        │
│     - Verify calculation accuracy                           │
│     - Track quality metrics                                │
└─────────────────────────────────────────────────────────────┘
```

**Output**: Generated draft document with automatic fixes applied.

---

### Stage 5: Graph Export to CSV

```
┌─────────────────────────────────────────────────────────────┐
│ 5.1 Query Nodes                                             │
│     - Query all nodes filtered by matter_id/document_id    │
│     - Extract node properties and labels                    │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 5.2 Query Edges                                             │
│     - Query all relationships                               │
│     - Extract edge types and properties                     │
│     - Extract source/target node information                │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 5.3 Format CSV Rows                                         │
│     - Format node rows (Record_Type = "Node")               │
│     - Format edge rows (Record_Type = "Edge")               │
│     - Include all properties                                │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 5.4 Write CSV File                                          │
│     - Write to timestamped CSV file                         │
│     - Include headers                                       │
└─────────────────────────────────────────────────────────────┘
```

**Output**: Single CSV file with all nodes and edges.

---

## Output CSV Schema

The exported CSV contains **two record types** in a single file:

### Record Type: "Node"

| Column | Description | Example |
|--------|-------------|---------|
| `Record_Type` | Always "Node" | "Node" |
| `Node_Type` | Type of node | "DefinedTerm", "Party", "Clause" |
| `Node_ID` | Unique node identifier | "088ada75-a4bf-401f-a05e-070577dfe157" |
| `Node_Label` | Human-readable label | "Business", "Seller", "1.1 Definitions" |
| `Matter_ID` | Matter identifier | "test_zephyr_-_spa_20251215_233645" |
| `Document_ID` | Document identifier | "doc_78ef22e8eb99" |
| `Clause_ID` | Clause identifier (if applicable) | "clause_83ae54ea" |
| `Atom_ID` | Decision Atom identifier (if applicable) | "atom_9a69c2f89e8f" |
| `Name` | Node name (for Matter) | "SPA Matter" |
| `Title` | Document/clause title | "Zephyr - SPA.pdf" |
| `Term_Name` | Term name (for DefinedTerm/Term) | "Business" |
| `Definition` | Term definition | "Business means the development and sale..." |
| `Atom_Name` | Decision Atom name | "purchase_price" |
| `Value` | Decision Atom value | "EUR 107500000.00" |
| `Value_Type` | Value type | "float", "int", "string" |
| `Confidence` | Extraction confidence | 0.9 |
| `Context` | Extraction context | "First 200 chars of context..." |
| `Created_At` | Creation timestamp | "2025-12-15T23:37:42.885959" |
| `Updated_At` | Update timestamp | "2025-12-15T23:37:42.885963" |

### Record Type: "Edge"

| Column | Description | Example |
|--------|-------------|---------|
| `Record_Type` | Always "Edge" | "Edge" |
| `Edge_Type` | Type of relationship | "DEFINED_IN", "OBLIGATED_TO", "CALCULATED_FROM" |
| `Source_Node` | Source node identifier | "DefinedTerm:088ada75..." |
| `Target_Node` | Target node identifier | "Clause:clause_83ae54ea" |
| `Source_Label` | Source node label | "Business" |
| `Target_Label` | Target node label | "1.1 Definitions" |
| `Edge_Properties` | JSON string of edge properties | `{"confidence": 0.9, "inferred": True}` |
| `Matter_ID` | Matter identifier | "test_zephyr_-_spa_20251215_233645" |
| `Document_ID` | Document identifier | "doc_78ef22e8eb99" |
| `Clause_ID` | Clause identifier (if applicable) | "clause_83ae54ea" |
| `Created_At` | Creation timestamp | "2025-12-15T23:37:42.885959" |

### CSV File Structure

```
Record_Type,Node_Type,Node_ID,Node_Label,Matter_ID,Document_ID,...
Node,Clause,clause_83ae54ea,1. Indemnification,,doc_78ef22e8eb99,...
Node,DefinedTerm,088ada75-...,Business,,doc_78ef22e8eb99,...
Node,Party,a96679b3-...,Seller,test_zephyr_...,doc_78ef22e8eb99,...
Edge,,,test_zephyr_...,doc_78ef22e8eb99,...,DEFINED_IN,DefinedTerm:...,Clause:...
```

---

## Node Types Reference

### Core Structural Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `Matter` | Root matter/case | `matter_id`, `name`, `status`, `client_id` |
| `Document` | Legal document | `document_id`, `title`, `document_type`, `source_type`, `file_path` |
| `Clause` | Document clause/section | `clause_id`, `title`, `clause_type`, `content`, `start_page`, `end_page` |
| `Schedule` | Document schedule/appendix | `schedule_id`, `name`, `schedule_type` |
| `DisclosureItem` | Disclosure item in schedule | `disclosure_item_id`, `description`, `schedule_reference`, `category` |

### Term & Concept Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `DefinedTerm` | Explicitly defined term | `name`, `definition`, `definition_source_clause`, `evidence_text` |
| `Term` | Generic legal term | `name`, `definition` |
| `LegalConcept` | Legal concept (implicit/explicit) | `name`, `definition`, `triggers`, `qualifies` |
| `ContextualConcept` | Contextual concept (jurisdiction, scope) | `name`, `spatial_scope`, `temporal_scope` |
| `MetaConcept` | Meta-level structural concept | `name`, `description`, `meta_type` |

### Economic & Financial Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `EconomicTerm` | Economic term | `name`, `value`, `value_type`, `currency`, `calculation_methodology` |
| `FinancialTerm` | Financial calculation term | Same as EconomicTerm |

### Obligation & Performance Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `Obligation` | Legal obligation | `obligation_id`, `description`, `party_obligor`, `party_obligee`, `performance_deadline` |
| `ObligationSet` | Grouped obligations | `obligation_set_id`, `name`, `grouped_obligations`, `party` |
| `Right` | Permissive right (who may do what) | `right_id`, `description`, `party_holder`, `right_type`, `exercise_condition` |
| `Covenant` | Covenant/undertaking | `covenant_id`, `description`, `covenant_type`, `party`, `survives_closing` |
| `Warranty` | Warranty/representation | `warranty_id`, `description`, `warranty_type`, `party`, `survival_period` |
| `Indemnity` | Indemnification provision | `indemnity_id`, `description`, `indemnifying_party`, `cap_amount`, `basket_amount` |

### Party & Entity Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `Party` | Legal party | `party_id`, `name`, `party_type`, `entity_type` |
| `PartyRole` | Party role in transaction | `role_id`, `role_name`, `role_type`, `party_id`, `matter_id` |
| `Person` | Individual person | `person_id`, `name`, `role`, `email` |
| `Organization` | Organization | `organization_id`, `name`, `industry`, `location` |
| `LegalEntity` | Legal entity with ownership | `entity_id`, `name`, `ownership_structure`, `jurisdiction`, `entity_type` |

### Qualifier & Limitation Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `Qualifier` | Qualifier limiting scope | `qualifier_id`, `name`, `limits_scope`, `qualifier_type` |
| `Limitation` | Limitation on obligations | Same as Qualifier |

### Temporal Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `TimingConcept` | Time-related concept | `timing_id`, `name`, `start_date`, `end_date`, `duration`, `survival_period` |
| `EventConcept` | Event (closing, conditions) | `event_id`, `name`, `event_trigger`, `event_type`, `event_date` |

### Contractual Object Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `ContractualObject` | Contract, asset, share | `object_id`, `name`, `object_type`, `terms_reference` |
| `DeliverableObject` | Deliverable/closing item | `deliverable_id`, `name`, `delivery_requirements`, `delivered_by` |
| `Asset` | Asset being transferred | Same as ContractualObject |
| `Share` | Shares/securities | Same as ContractualObject |

### Decision & Policy Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `DecisionAtom` | Typed unit of legal meaning | `atom_id`, `name` (TermType), `value`, `value_type`, `source_type`, `confidence_score` (supports SAFE/Convertible Note terms: principal_amount, conversion_cap_amount, conversion_discount_percent, interest_rate_percent, maturity_period_months, pro_rata_right, etc.) |
| `Policy` | Policy/playbook rule | `policy_id`, `policy_name`, `policy_type`, `condition_expression`, `action` |
| `Condition` | Condition precedent/subsequent | `condition_id`, `description`, `condition_type`, `required_for`, `can_be_waived` |
| `ConditionPrecedent` | Condition that must be satisfied | Same as Condition |
| `ApprovalConsent` | Regulatory/third-party approvals | `approval_id`, `description`, `approval_type`, `required_for`, `granting_party`, `approval_status` |
| `Evidence` | Evidence for extraction | `evidence_id`, `evidence_type`, `content`, `source_document`, `extraction_method`, `confidence` |

### Risk & Liability Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `Risk` | Actual risk (litigation, IP, data, etc.) | `risk_id`, `description`, `risk_type`, `severity`, `mitigation` |
| `RiskAllocation` | Risk allocation mechanism | Generic concept properties |
| `Threshold` | Generic threshold (cap, basket, materiality) | `threshold_id`, `threshold_type`, `value`, `threshold_basis`, `applies_to` |

### Outcome & Venue Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `Outcome` | Matter outcome | `outcome_id`, `status`, `value`, `currency`, `date` |
| `Venue` | Court/arbitration forum | `venue_id`, `name`, `venue_type`, `jurisdiction` |
| `Jurisdiction` | Legal jurisdiction | `jurisdiction_id`, `name`, `country`, `state_province` |
| `Industry` | Industry classification | `industry_id`, `name`, `category` |

### SPA Module Nodes (Stock Purchase Agreement Specializations)

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `Consideration` | Purchase price mechanics | Purchase price structure and payment terms |
| `RepresentationsWarranties` | Rep categories | Warranty categories and scopes |
| `Covenants` | Ongoing obligations | Post-closing covenants |
| `IndemnityLimitations` | Cap, basket, survival | Indemnity limitation structure |
| `DisclosureSchedules` | Schedule mappings | Container for disclosure items |
| `EscrowArrangement` | Escrow holdback arrangements | Escrow terms and conditions |
| `SurvivalPeriod` | Survival periods | Survival period specifications |
| `DealStructure` | Share vs asset deal | Deal structure type |
| `EquityInstrument` | Equity instruments | Shares, options, etc. |
| `Cap` | Indemnity cap | Cap amount/percentage (instance of Threshold) |
| `Basket` | Indemnity basket | Basket type and amount (instance of Threshold) |

### Clause Graph Nodes (Library Layer)

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `ClauseTemplate` | Clause template in library | Template with inputs required, dependencies, negotiability |

### Policy Graph Nodes (Firm Layer)

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `PolicyRule` | Policy rule definition | Rule condition and action |
| `PolicyEvaluation` | Policy evaluation process | Evaluation process/outcome |
| `PolicyDecision` | Policy decision outcome | Final decision: approve/reject/override |
| `PolicyFlag` | Policy compliance flag | Specific compliance issue flag |

---

## Edge Types Reference

### Structural Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `MATTER_HAS_DOCUMENT` | Matter → Document | Matter contains document |
| `DOCUMENT_HAS_CLAUSE` | Document → Clause | Document contains clause |
| `DOCUMENT_HAS_SCHEDULE` | Document → Schedule | Document has schedule |
| `CLAUSE_HAS_DECISION_ATOM` | Clause → DecisionAtom | Clause contains decision atom |
| `MATTER_HAS_DECISION_ATOM` | Matter → DecisionAtom | Matter contains decision atom |
| `DOCUMENT_HAS_DECISION_ATOM` | Document → DecisionAtom | Document contains decision atom |
| `HAS_TERM` | Clause → Term | Clause has term (from qlaws-graph) |
| `CONTAINS` | Container → Contained | Generic containment |
| `PART_OF` | Contained → Container | Inverse of CONTAINS |

### Term & Definition Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `DEFINED_IN` | DefinedTerm → Clause | Term is defined in clause |
| `CLAUSE_DEFINES_TERM` | Clause → DefinedTerm | Clause defines term (alternative direction) |
| `REFERENCED_IN` | Term/Concept → Clause | Term referenced in clause |
| `TERM_REFERENCED_IN_CLAUSE` | Term/Concept → Clause | Term referenced in clause (explicit naming) |
| `HAS_SYNONYM` | DefinedTerm → DefinedTerm | Term has synonym |
| `BELONGS_TO_DOMAIN` | Term → Domain | Term belongs to domain |
| `ANCHORS` | DefinedTerm → Node | Term anchors/foundations node |
| `TRIGGERS` | DefinedTerm/Concept → Condition/Event | Term triggers condition/event |

### Economic & Financial Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `INCLUDED_IN` | EconomicTerm → EconomicTerm | Term included in calculation (e.g., WorkingCapital → PurchasePrice) |
| `CALCULATED_FROM` | EconomicTerm → EconomicTerm | Term calculated from another (e.g., PurchasePrice → WorkingCapital) |
| `ADJUSTED_BY` | EconomicTerm → EconomicTerm | Term adjusted by another |
| `REFERENCED_IN_SCHEDULE` | EconomicTerm → Schedule | Term referenced in schedule |

### Decision Atom Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `DECISION_ATOM_DERIVED_FROM` | DecisionAtom → Source | Decision atom derived from source |
| `DECISION_ATOM_AFFECTS_CLAUSE` | DecisionAtom → Clause | Decision atom affects clause |
| `DECISION_ATOM_VIOLATES_POLICY` | DecisionAtom → Policy | Decision atom violates policy |

### Obligation Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `OBLIGATED_TO` | Party → Obligation | Party is obligated to perform |
| `OBLIGATES` | Covenant/Clause → Party | Creates obligation for party |
| `PERFORMED_BY` | Obligation → Party | Who performs the obligation |
| `BACKED_BY` | Obligation/ObligationSet → Party | Obligation backed by guarantor |
| `GUARANTEES` | Party → ObligationSet | Party guarantees obligations |
| `SURVIVES_UNTIL` | Obligation/Warranty → TimingConcept | Obligation survives until time period |
| `REP_CATEGORY_SURVIVES_UNTIL` | RepresentationsWarranties → SurvivalPeriod | Rep category survives until period |
| `DUE_AT` | Obligation → TimingConcept | Obligation due at time |
| `REQUIRES` | Obligation → Approval/Consent/Event | Obligation requires approval/consent/event |

### Qualifier & Limitation Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `QUALIFIES` | Qualifier → Warranty/Clause | Qualifier limits scope |
| `QUALIFIED_BY` | Warranty/Clause → Qualifier | Warranty qualified by qualifier |
| `LIMITS` | Qualifier/Limitation → Warranty/Clause | Limits scope |
| `LIMITED_BY` | Warranty/Clause → Qualifier/Limitation | Limited by qualifier |
| `RESTRICTED_BY` | Concept → ContextualConcept | Concept restricted by context |

### Temporal Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `TRIGGERED_BY` | EventConcept → Condition/Event | Event triggered by condition |
| `SET_BY` | TimingConcept → Clause | Timing set by clause |
| `TERMINATES_UPON` | Covenant/Obligation → EventConcept | Terminates upon event |
| `PRECEDES` | Document → Document | Document precedes another |
| `SUPERSEDES` | Document → Document | Document supersedes another |

### Event & Condition Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `REQUIRED_FOR` | ConditionPrecedent → EventConcept | Condition required for event |
| `REQUIRES` | Obligation → Approval/Consent/Event | Obligation requires approval/consent/event |
| `SATISFIED_BY` | ConditionPrecedent → Evidence/Approval/Event | Condition satisfied by evidence/approval/event |
| `DEPENDS_ON` | ConditionPrecedent → Entity | Condition depends on entity |
| `WAIVED_BY` | ConditionPrecedent → Party | Condition waived by party |

### Contractual Object Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `REQUIRES_CONSENT` | ContractualObject → ThirdPartyConsent | Object requires consent |
| `SUPPLEMENTS` | Schedule → Clause | Schedule supplements clause |
| `INCORPORATES` | ContractualObject → ContractualObject | Incorporates another object |
| `PRODUCED_IN` | DeliverableObject → EventConcept | Produced at event |
| `APPLIES_TO` | Concept → ContractualObject | Concept applies to object |

### Risk & Liability Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `CAPPED_BY` | Indemnity → Cap | Indemnity capped by cap |
| `SUBJECT_TO` | Indemnity → Basket | Subject to basket threshold |
| `DISCLOSED_IN` | Rep/Risk → Schedule/DisclosureItem | Rep/risk disclosed in schedule/item |

### Participation Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `PARTY_TO` | Party/Person → Matter/Document | Party to matter/document |
| `HAS_PARTY` | Matter/Document → Party | Matter/document has party |
| `HAS_ROLE` | Matter/Document → PartyRole → Party | Matter/document has party role |
| `WORKED_ON` | Person → Matter/Document | Person worked on matter |
| `AUTHORED` | Person → Document | Person authored document |
| `CLAUSE_APPROVED_BY` | Clause → Person | Clause approved by person |
| `REPRESENTED_BY` | Party → Person | Party represented by person |

### Ownership & Entity Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `OWNED_BY` | LegalEntity → Party | Entity owned by party |
| `OPERATES` | LegalEntity → Jurisdiction | Entity operates in jurisdiction |

### Legal Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `FILED_IN` | Matter → Venue | Matter filed in venue |
| `GOVERNING_LAW` | Clause/Document → Jurisdiction | Governed by law |
| `RESULTED_IN` | Matter → Outcome | Matter resulted in outcome |
| `GOVERNS` | ContextualConcept → Document/Clause | Concept governs document |

### Policy Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `ALIGNS_WITH` | Clause/DecisionAtom → Policy | Clause/atom aligns with policy |
| `VIOLATES` | Clause/DecisionAtom → Policy | Clause/atom violates policy |
| `GOVERNED_BY` | Matter/Clause → Policy | Matter/clause governed by policy |
| `EVALUATED_BY` | Clause/Term → PolicyRule | Clause/term evaluated by policy rule |
| `RESULTS_IN` | Clause/Term → PolicyDecision/Flag | Evaluation results in decision/flag |
| `SELECTED_FROM` | Clause instance → ClauseTemplate | Clause instance selected from template |

### Semantic Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `REFERENCES` | Document → Document, Clause → Clause | References another |
| `SIMILAR_TO` | Clause → Clause, DecisionAtom → DecisionAtom | Similar to another |
| `AFFECTS` | DecisionAtom → Clause | Decision atom affects clause |
| `RELATES_TO` | Entity → Entity | Generic relationship |

---

## Example Graph Query

### Find all DefinedTerms in a Document

```cypher
MATCH (d:Document {document_id: "doc_78ef22e8eb99"})
MATCH (dt:DefinedTerm)-[:DEFINED_IN]->(c:Clause)-[:PART_OF]->(d)
RETURN dt.name, dt.definition, c.title
```

### Find Purchase Price and Related Economic Terms

```cypher
MATCH (pp:EconomicTerm {name: "PurchasePrice"})
MATCH (pp)-[:CALCULATED_FROM]->(related:EconomicTerm)
RETURN pp.name, pp.value, pp.currency, related.name, related.value
```

### Find All Obligations for a Party

```cypher
MATCH (p:Party {name: "Seller"})
MATCH (p)-[:OBLIGATED_TO]->(o:Obligation)
MATCH (o)-[:DUE_AT]->(t:TimingConcept)
RETURN o.description, t.name, t.duration
```

### Find Guarantee Structure

```cypher
MATCH (g:Party {party_type: "guarantor"})
MATCH (g)-[:GUARANTEES]->(os:ObligationSet)
MATCH (os)-[:BACKED_BY]->(p:Party)
RETURN g.name, os.name, p.name
```

---

## Summary

This pipeline creates a comprehensive legal knowledge graph that:

1. **Ingests** legal documents with OCR correction
2. **Segments** documents into clauses
3. **Extracts** 50+ node types (parties, terms, concepts, obligations, SPA module nodes, graph layer nodes)
4. **Creates** 60+ relationship types connecting nodes
5. **Extracts** Decision Atoms (typed legal values) with enhanced validation and SAFE/Convertible Note support
6. **Exports** complete graph to CSV for analysis
7. **Supports** Three-Layer Architecture: Matter Graph (instance), Clause Graph (library), Policy Graph (firm)
8. **Generates** drafts with production-ready post-processing and quality validation

The graph enables powerful queries for:
- Finding all defined terms in a document
- Understanding obligation structures
- Tracking guarantee relationships
- Analyzing economic term calculations
- Identifying legal concept relationships
- Querying clause templates from library layer
- Evaluating policy compliance from firm layer
- Tracking SPA-specific structures (consideration, indemnity limitations, etc.)

### Key Schema Enhancements

- **SPA Module**: Specialized nodes for Stock Purchase Agreements (Consideration, RepresentationsWarranties, Covenants, IndemnityLimitations, DisclosureSchedules, EscrowArrangement, SurvivalPeriod, DealStructure, EquityInstrument, Cap, Basket)
- **Clause Graph**: Library layer with ClauseTemplate nodes for reusable clause templates
- **Policy Graph**: Firm layer with PolicyRule, PolicyEvaluation, PolicyDecision, and PolicyFlag nodes
- **Enhanced Party Model**: PartyRole nodes for transaction-specific roles (Buyer/Seller/Disclosing Party)
- **Evidence Tracking**: Evidence nodes for provenance and extraction source tracking
- **Risk Management**: Risk and Threshold nodes for risk allocation and limitation tracking
- **Decision Atom Relationships**: Enhanced relationships for decision atom derivation and policy violation tracking
- **SAFE/Convertible Note Support**: Extended Decision Atom types for venture capital documents (principal_amount, conversion_cap_amount, conversion_discount_percent, interest_rate_percent, maturity_period_months, pro_rata_right, etc.)

### Production-Ready Features (2025-01-13)

- **Robust Error Handling**: All critical operations wrapped in try-except blocks with graceful degradation
- **Multi-Tier Fallback Systems**: Party extraction (Decision Atoms → Graph → LLM), Document type detection (Decision Atoms → Title → Default)
- **Automatic Post-Processing**: Party name fixes, section numbering correction, calculation error fixes, generic placeholder replacement
- **Quality Validation**: Entity name validation, party extraction metrics, data quality scoring, confidence thresholds
- **Retry Logic**: LLM generation (3 attempts), database queries with fallback options
- **Enhanced Party Extraction**: 3-tier fallback, role mapping (company_name → target), quality validation
- **Document Type Detection**: Automatic SAFE/Convertible Note detection from Decision Atoms and document title
- **Calculation Improvements**: Automatic basket amount calculation from percentages, de minimis conversion, proper currency formatting

---

**Document Version**: 2.1  
**Last Updated**: 2025-01-13  
**Author**: Ontology Pipeline Team
