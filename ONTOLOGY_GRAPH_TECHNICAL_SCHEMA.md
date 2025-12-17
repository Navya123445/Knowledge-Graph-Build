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
- **Node Extraction**: Extracts 30+ node types (parties, terms, concepts, obligations)
- **Relationship Building**: Creates 50+ edge types connecting nodes
- **Decision Atom Extraction**: Extracts typed legal values (purchase price, survival periods, etc.)
- **Graph Export**: Exports complete graph to CSV for analysis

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
│         │                  │                  │              │
│         └──────────────────┴──────────────────┘              │
│                          │                                    │
│                          ▼                                    │
│                  ┌──────────────┐                            │
│                  │    CLAUSE    │                            │
│                  └──────────────┘                            │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │    PARTY     │  │  OBLIGATION  │  │TimingConcept │      │
│  │ - name       │  │ - description │  │ - name       │      │
│  │ - party_type │  │ - party       │  │ - duration   │      │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
│         │                  │                  │              │
│         │ OBLIGATED_TO     │ SURVIVES_UNTIL   │ DUE_AT       │
│         │ GUARANTEES       │ BACKED_BY         │              │
│         │                  │                  │              │
│         └──────────────────┴──────────────────┘              │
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

### Stage 3: Graph Building & Extraction

This is the most complex stage with multiple parallel extraction processes:

```
┌─────────────────────────────────────────────────────────────┐
│ 3.1 Pattern Loading                                         │
│     - Load extraction patterns from document_type_repository│
│     - Filter patterns by document type                      │
│     - Load node patterns (DefinedTerm, EconomicTerm, etc.) │
│     - Load relationship patterns                            │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 3.2 Decision Atom Extraction                                │
│     - Extract typed legal values from clauses               │
│     - Types: purchase_price, cap_percent, survival_months,   │
│              basket_amount, etc.                            │
│     - Create DecisionAtom nodes                             │
│     - Link to Clause (CLAUSE_HAS_DECISION_ATOM)            │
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
└─────────────────────────────────────────────────────────────┘
```

**Output**: Complete ontology graph with nodes and relationships in Neo4j.

---

### Stage 4: Graph Export to CSV

```
┌─────────────────────────────────────────────────────────────┐
│ 4.1 Query Nodes                                             │
│     - Query all nodes filtered by matter_id/document_id    │
│     - Extract node properties and labels                    │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 4.2 Query Edges                                             │
│     - Query all relationships                               │
│     - Extract edge types and properties                     │
│     - Extract source/target node information                │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 4.3 Format CSV Rows                                         │
│     - Format node rows (Record_Type = "Node")               │
│     - Format edge rows (Record_Type = "Edge")               │
│     - Include all properties                                │
└────────────────────┬────────────────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────────────────┐
│ 4.4 Write CSV File                                          │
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
| `Covenant` | Covenant/undertaking | `covenant_id`, `description`, `covenant_type`, `party`, `survives_closing` |
| `Warranty` | Warranty/representation | `warranty_id`, `description`, `warranty_type`, `party`, `survival_period` |
| `Indemnity` | Indemnification provision | `indemnity_id`, `description`, `indemnifying_party`, `cap_amount`, `basket_amount` |

### Party & Entity Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `Party` | Legal party | `party_id`, `name`, `party_type`, `entity_type` |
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
| `DecisionAtom` | Typed unit of legal meaning | `atom_id`, `name` (TermType), `value`, `value_type`, `source_type`, `confidence_score` |
| `Policy` | Policy/playbook rule | `policy_id`, `policy_name`, `policy_type`, `condition_expression`, `action` |
| `Condition` | Condition precedent/subsequent | `condition_id`, `description`, `condition_type`, `required_for`, `can_be_waived` |
| `ConditionPrecedent` | Condition that must be satisfied | Same as Condition |

### Risk & Liability Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `RiskAllocation` | Risk allocation mechanism | Generic concept properties |

### Outcome & Venue Nodes

| NodeType | Description | Key Properties |
|----------|-------------|----------------|
| `Outcome` | Matter outcome | `outcome_id`, `status`, `value`, `currency`, `date` |
| `Venue` | Court/arbitration forum | `venue_id`, `name`, `venue_type`, `jurisdiction` |
| `Jurisdiction` | Legal jurisdiction | `jurisdiction_id`, `name`, `country`, `state_province` |
| `Industry` | Industry classification | `industry_id`, `name`, `category` |

---

## Edge Types Reference

### Structural Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `MATTER_HAS_DOCUMENT` | Matter → Document | Matter contains document |
| `DOCUMENT_HAS_CLAUSE` | Document → Clause | Document contains clause |
| `DOCUMENT_HAS_SCHEDULE` | Document → Schedule | Document has schedule |
| `CLAUSE_HAS_DECISION_ATOM` | Clause → DecisionAtom | Clause contains decision atom |
| `CONTAINS` | Container → Contained | Generic containment |
| `PART_OF` | Contained → Container | Inverse of CONTAINS |

### Term & Definition Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `DEFINED_IN` | DefinedTerm → Clause | Term is defined in clause |
| `REFERENCED_IN` | Term/Concept → Clause | Term referenced in clause |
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

### Obligation Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `OBLIGATED_TO` | Party → Obligation | Party is obligated to perform |
| `OBLIGATES` | Covenant/Clause → Party | Creates obligation for party |
| `PERFORMED_BY` | Obligation → Party | Who performs the obligation |
| `BACKED_BY` | Obligation/ObligationSet → Party | Obligation backed by guarantor |
| `GUARANTEES` | Party → ObligationSet | Party guarantees obligations |
| `SURVIVES_UNTIL` | Obligation/Warranty → TimingConcept | Obligation survives until time period |
| `DUE_AT` | Obligation → TimingConcept | Obligation due at time |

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

### Participation Relationships

| EdgeType | Source → Target | Description |
|----------|----------------|-------------|
| `PARTY_TO` | Party/Person → Matter/Document | Party to matter/document |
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
3. **Extracts** 30+ node types (parties, terms, concepts, obligations)
4. **Creates** 50+ relationship types connecting nodes
5. **Extracts** Decision Atoms (typed legal values)
6. **Exports** complete graph to CSV for analysis

The graph enables powerful queries for:
- Finding all defined terms in a document
- Understanding obligation structures
- Tracking guarantee relationships
- Analyzing economic term calculations
- Identifying legal concept relationships

---

**Document Version**: 1.0  
**Last Updated**: 2025-12-15  
**Author**: Ontology Pipeline Team
