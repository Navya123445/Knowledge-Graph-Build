# Services Architecture & Agent Reference Guide

This document provides a comprehensive overview of all services, agents, and scripts in the codebase, including their file locations, purposes, and connections to main entry points.

---

## Table of Contents

1. [Main Entry Point Scripts](#main-entry-point-scripts)
2. [Service Categories Overview](#service-categories-overview)
3. [Ingestion Services](#ingestion-services)
4. [Extraction Services](#extraction-services)
5. [Ontology Services](#ontology-services)
6. [Drafting Services](#drafting-services)
7. [Generation Services](#generation-services)
8. [Learning Services](#learning-services)
9. [Evaluation Services](#evaluation-services)
10. [Matter Services](#matter-services)
11. [Pipeline Services](#pipeline-services)
12. [Provenance Services](#provenance-services)
13. [Service Connection Map](#service-connection-map)

---

## Main Entry Point Scripts

These are the primary scripts that orchestrate the pipeline and use the services.

### 1. `test_any_document.py`
**Location:** `ontology_multi_tenant/test_any_document.py`

**Purpose:** Main test script for running the complete document processing pipeline.

**What it does:**
- Ingests PDF documents
- Builds knowledge graph
- Extracts Decision Atoms
- Generates draft documents
- Exports graph to CSV

**Services Used:**
- `DocumentIngestionService` - Document parsing and ingestion
- `AutonomousGraphBuilder` - Graph construction
- `DraftGenerator` - Draft generation
- `OntologyService` - Graph queries
- `export_graph_to_csv` - CSV export utility

**Connection Flow:**
```
test_any_document.py
  ├─> DocumentIngestionService.ingest_document()
  ├─> AutonomousGraphBuilder.build_graph_from_document()
  ├─> OntologyService.get_matter_deal_facts()
  ├─> DraftGenerator.generate_draft()
  └─> export_graph_to_csv()
```

---

### 2. `setup_few_shot_learning.py`
**Location:** `ontology_multi_tenant/setup_few_shot_learning.py`

**Purpose:** Sets up few-shot learning system by generating extraction schemas from reference SPA documents.

**What it does:**
- Uploads reference SPA documents
- Analyzes SPA structure and patterns
- Performs backward mapping (LOI → SPA)
- Generates extraction schemas
- Validates schemas against hold-out documents

**Services Used:**
- `ReferenceDocumentService` - Reference document management
- `SPAAnalysisService` - SPA structure analysis
- `SchemaService` - Schema generation and validation
- `DocumentIngestionService` - Document upload

**Connection Flow:**
```
setup_few_shot_learning.py
  ├─> ReferenceDocumentService.upload_reference_document()
  ├─> SPAAnalysisService.analyze_spa()
  ├─> SPAAnalysisService.map_loi_to_spa()
  ├─> SchemaService.generate_schema()
  └─> SchemaService.validate_schema()
```

---

### 3. `contexual_intelligence/api/main.py`
**Location:** `contexual_intelligence/api/main.py`

**Purpose:** FastAPI REST API server providing HTTP endpoints for document processing.

**What it does:**
- Matter management endpoints
- Document upload and ingestion
- Decision Atom retrieval
- Draft generation
- Decision Trace retrieval

**Services Used:**
- `MatterService` - Matter management
- `DocumentService` - Document management
- `DocumentIngestionService` - Document ingestion
- `AutonomousGraphBuilder` - Graph building
- `DraftGenerator` - Draft generation
- `OntologyService` - Graph queries
- `RippleChangeService` - Change analysis
- `ClauseAgent` - Clause generation
- `ProvenanceService` - Decision trace tracking

**Connection Flow:**
```
API Endpoints
  ├─> POST /matters → MatterService
  ├─> POST /matters/{matter_id}/documents/upload → DocumentIngestionService
  ├─> POST /matters/{matter_id}/process → AutonomousGraphBuilder
  ├─> GET /matters/{matter_id}/deal-facts → OntologyService
  ├─> POST /matters/{matter_id}/draft/{draft_type} → DraftGenerator
  └─> GET /matters/{matter_id}/decision-traces → ProvenanceService
```

---

## Service Categories Overview

The services are organized into the following categories:

1. **Ingestion Services** - Document parsing, OCR, text extraction
2. **Extraction Services** - Entity extraction, Decision Atoms, legal concepts
3. **Ontology Services** - Graph building, node/edge management, Neo4j operations
4. **Drafting Services** - Document generation, clause creation, drafting workflows
5. **Generation Services** - LLM integration, embeddings
6. **Learning Services** - Few-shot learning, schema generation, reference document management
7. **Evaluation Services** - Quality metrics, A/B testing, validation
8. **Matter Services** - Matter and document management
9. **Pipeline Services** - Async pipeline orchestration
10. **Provenance Services** - Decision trace tracking

---

## Ingestion Services

**Location:** `contexual_intelligence/services/ingestion/`

### 1. `document_ingestion_service.py`
**File:** `contexual_intelligence/services/ingestion/document_ingestion_service.py`

**Purpose:** Primary service for ingesting and parsing PDF documents.

**Key Functions:**
- PDF parsing (PyMuPDF, pdfplumber, PyPDF2 fallback)
- OCR processing for scanned PDFs
- Document classification (LOI, SPA, etc.)
- Text extraction and cleaning
- PDF parsing cache for performance

**Used By:**
- `test_any_document.py` - Main pipeline test script
- `setup_few_shot_learning.py` - Reference document upload
- `contexual_intelligence/api/main.py` - API document upload endpoint

**Dependencies:**
- `LLMService` - Document classification
- `OCRPreprocessor` - OCR preprocessing

---

### 2. `clause_segmentation.py`
**File:** `contexual_intelligence/services/ingestion/clause_segmentation.py`

**Purpose:** Segments documents into clauses for structured processing.

**Key Functions:**
- Clause boundary detection
- Clause title extraction
- Clause content extraction
- Clause hierarchy management

**Used By:**
- `AutonomousGraphBuilder` - Clause segmentation before graph building
- `DocumentIngestionService` - Document structure analysis

**Dependencies:**
- `LLMService` - Intelligent clause detection

---

### 3. `structure_aware_parser.py`
**File:** `contexual_intelligence/services/ingestion/structure_aware_parser.py`

**Purpose:** Parses documents with awareness of structure (sections, subsections, lists).

**Key Functions:**
- Structure detection (headings, lists, tables)
- Hierarchical structure extraction
- Metadata extraction

**Used By:**
- `DocumentIngestionService` - Enhanced parsing
- `ClauseSegmentationService` - Structure-aware segmentation

---

### 4. `ocr_preprocessor.py`
**File:** `contexual_intelligence/services/ingestion/ocr_preprocessor.py`

**Purpose:** Preprocesses images for OCR to improve accuracy.

**Key Functions:**
- Image preprocessing (noise reduction, contrast enhancement)
- Page orientation detection
- Text region detection

**Used By:**
- `DocumentIngestionService` - OCR preprocessing for scanned PDFs

**Dependencies:**
- EasyOCR, PIL/Pillow - Image processing

---

### 5. `tracing_utils.py`
**File:** `contexual_intelligence/services/ingestion/tracing_utils.py`

**Purpose:** Utility functions for OpenTelemetry tracing and instrumentation.

**Key Functions:**
- Tracing decorators
- Instrumentation helpers
- Performance monitoring

**Used By:**
- Various services for observability

---

## Extraction Services

**Location:** `contexual_intelligence/services/extraction/`

### 1. `decision_atom_extractor.py`
**File:** `contexual_intelligence/services/extraction/decision_atom_extractor.py`

**Purpose:** Extracts Decision Atoms (structured deal facts) from documents.

**Key Functions:**
- Decision Atom extraction (amounts, percentages, dates, etc.)
- Type detection (currency, percentage, date, boolean, text)
- Confidence scoring
- Context extraction

**Used By:**
- `AutonomousGraphBuilder` - Primary Decision Atom extraction
- `EnhancedLOIExtractor` - LOI-specific extraction
- `SchemaGuidedExtractor` - Schema-guided extraction

**Dependencies:**
- `LLMService` - LLM-powered extraction

---

### 2. `schema_guided_extractor.py`
**File:** `contexual_intelligence/services/extraction/schema_guided_extractor.py`

**Purpose:** Uses learned extraction schemas from reference SPAs for improved extraction accuracy (40-60% improvement).

**Key Functions:**
- Schema loading from `SchemaService`
- Schema-guided entity extraction
- Few-shot learning integration
- Pattern matching from reference documents

**Used By:**
- `AutonomousGraphBuilder` - Schema-guided extraction step

**Dependencies:**
- `SchemaService` - Schema management
- `DecisionAtomExtractor` - Base extraction
- `LLMService` - LLM-powered extraction
- `ReferenceDocumentService` - Few-shot examples

---

### 3. `enhanced_loi_extractor.py`
**File:** `contexual_intelligence/services/extraction/enhanced_loi_extractor.py`

**Purpose:** Specialized extractor for Letter of Intent (LOI) documents.

**Key Functions:**
- LOI-specific entity extraction
- Party identification
- Deal term extraction
- LOI structure analysis

**Used By:**
- `AutonomousGraphBuilder` - LOI document processing

**Dependencies:**
- `DecisionAtomExtractor` - Base extraction
- `LLMService` - LLM-powered extraction

---

### 4. `enhanced_spa_parser.py`
**File:** `contexual_intelligence/services/extraction/enhanced_spa_parser.py`

**Purpose:** Specialized parser for Sale and Purchase Agreement (SPA) documents.

**Key Functions:**
- SPA structure parsing
- SPA-specific entity extraction
- Section identification
- Clause extraction

**Used By:**
- `SPAAnalysisService` - SPA analysis
- `AutonomousGraphBuilder` - SPA document processing

**Dependencies:**
- `LLMService` - LLM-powered parsing

---

### 5. `critical_node_extractor.py`
**File:** `contexual_intelligence/services/extraction/critical_node_extractor.py`

**Purpose:** Extracts critical nodes that match reference ontology patterns.

**Key Functions:**
- Reference ontology matching
- Critical entity identification
- Canonical node filtering

**Used By:**
- `AutonomousGraphBuilder` - Critical node extraction

**Dependencies:**
- `CanonicalNodeExtractor` - Reference ontology matching

---

### 6. `legal_concept_extractor.py`
**File:** `contexual_intelligence/services/extraction/legal_concept_extractor.py`

**Purpose:** Extracts legal concepts and terminology from documents.

**Key Functions:**
- Legal concept identification
- Terminology extraction
- Concept relationship detection

**Used By:**
- `AutonomousGraphBuilder` - Legal concept extraction

**Dependencies:**
- `LLMService` - LLM-powered concept extraction

---

### 7. `obligation_extractor.py`
**File:** `contexual_intelligence/services/extraction/obligation_extractor.py`

**Purpose:** Extracts obligations (duties, requirements) from documents.

**Key Functions:**
- Obligation identification
- Obligation type classification
- Party-obligation relationships

**Used By:**
- `AutonomousGraphBuilder` - Obligation extraction

**Dependencies:**
- `LLMService` - LLM-powered extraction

---

### 8. `template_extractor.py`
**File:** `contexual_intelligence/services/extraction/template_extractor.py`

**Purpose:** Template-based extraction using dynamic patterns.

**Key Functions:**
- Pattern-based extraction
- Dynamic pattern matching
- Relationship pattern extraction

**Used By:**
- `AutonomousGraphBuilder` - Template-based extraction

**Dependencies:**
- `OntologyTemplateManager` - Template management

---

### 9. `advanced_node_extractor.py`
**File:** `contexual_intelligence/services/extraction/advanced_node_extractor.py`

**Purpose:** Advanced node extraction for missing or complex node types.

**Key Functions:**
- Missing node detection
- Complex entity extraction
- Node type inference

**Used By:**
- `AutonomousGraphBuilder` - Advanced extraction

**Dependencies:**
- `Neo4jClient` - Graph queries

---

### 10. `spa_module_extractor.py`
**File:** `contexual_intelligence/services/extraction/spa_module_extractor.py`

**Purpose:** Specialized extractor for SPA-specific modules and sections.

**Key Functions:**
- SPA module identification
- Module-specific extraction
- SPA structure analysis

**Used By:**
- `AutonomousGraphBuilder` - SPA module extraction

---

### 11. `enhanced_warranty_extractor.py`
**File:** `contexual_intelligence/services/extraction/enhanced_warranty_extractor.py`

**Purpose:** Specialized extractor for warranty clauses and terms.

**Key Functions:**
- Warranty identification
- Warranty term extraction
- Warranty scope analysis

**Used By:**
- `AutonomousGraphBuilder` - Warranty extraction

---

### 12. `formula_extractor.py`
**File:** `contexual_intelligence/services/extraction/formula_extractor.py`

**Purpose:** Extracts formulas and calculations from documents.

**Key Functions:**
- Formula detection
- Calculation extraction
- Formula parsing

**Used By:**
- `AutonomousGraphBuilder` - Formula extraction

---

## Ontology Services

**Location:** `contexual_intelligence/services/ontology/`

### 1. `graph_builder.py` (AutonomousGraphBuilder)
**File:** `contexual_intelligence/services/ontology/graph_builder.py`

**Purpose:** Main orchestrator for building knowledge graphs from documents. This is the core agent that coordinates all extraction and graph construction.

**Key Functions:**
- Document to graph conversion
- Node and edge creation
- Decision Atom extraction coordination
- Multi-stage graph building
- Schema-guided extraction integration

**Used By:**
- `test_any_document.py` - Main pipeline
- `contexual_intelligence/api/main.py` - API endpoints

**Dependencies:**
- All extraction services
- All ontology services
- `Neo4jClient` - Database operations
- `MatterService`, `DocumentService` - Matter/document management

**Key Sub-services Initialized:**
- `DecisionAtomExtractor`
- `SchemaGuidedExtractor`
- `EnhancedLOIExtractor`
- `TemplateExtractor`
- `ObligationExtractor`
- `LegalConceptExtractor`
- `AdvancedNodeExtractor`
- `SPAModuleExtractor`
- `CriticalNodeExtractor`
- `HybridGraphBuilder`
- `NodePromotionService`
- `GraphEnhancementService`
- `DraftGraphService`
- `GraphMergeService`
- `CanonicalNodeExtractor`
- `PartyNameEnrichmentService`
- `ObligationSetCreator`
- `OntologyObligationCreator`
- `EdgePropertyInferencer`
- `GraphLayersService`
- `PolicyEngine`
- `EmbeddingService`

---

### 2. `neo4j_client.py`
**File:** `contexual_intelligence/services/ontology/neo4j_client.py`

**Purpose:** Neo4j database client for all graph operations.

**Key Functions:**
- Neo4j connection management
- Cypher query execution
- Node/edge creation and updates
- Schema initialization
- Transaction management

**Used By:**
- All ontology services
- All services that interact with Neo4j

**Dependencies:**
- Neo4j Python driver

---

### 3. `ontology_service.py`
**File:** `contexual_intelligence/services/ontology/ontology_service.py`

**Purpose:** High-level ontology operations and queries.

**Key Functions:**
- Decision Atom retrieval (Deal Facts)
- Document information queries
- Matter queries
- Graph traversal operations

**Used By:**
- `test_any_document.py` - Decision Atom retrieval
- `DraftGenerator` - Decision Atom queries
- `contexual_intelligence/api/main.py` - API queries

**Dependencies:**
- `Neo4jClient` - Database operations

---

### 4. `hybrid_graph_builder.py`
**File:** `contexual_intelligence/services/ontology/hybrid_graph_builder.py`

**Purpose:** Hybrid graph building combining multiple extraction methods.

**Key Functions:**
- Multi-method extraction
- Result merging
- Confidence scoring

**Used By:**
- `AutonomousGraphBuilder` - Hybrid extraction mode

**Dependencies:**
- Multiple extraction services

---

### 5. `node_promotion_service.py`
**File:** `contexual_intelligence/services/ontology/node_promotion_service.py`

**Purpose:** Promotes generic nodes (e.g., DefinedTerm) to specific types based on context.

**Key Functions:**
- Node type promotion
- Context analysis
- Type inference

**Used By:**
- `AutonomousGraphBuilder` - Node promotion step

**Dependencies:**
- `Neo4jClient` - Graph queries

---

### 6. `graph_enhancement_service.py`
**File:** `contexual_intelligence/services/ontology/graph_enhancement_service.py`

**Purpose:** Enhances graph with additional relationships and properties.

**Key Functions:**
- Party relationship enhancement
- Edge property inference
- Graph enrichment

**Used By:**
- `AutonomousGraphBuilder` - Graph enhancement step

**Dependencies:**
- `EdgePropertyInferencer` - Edge property inference
- `Neo4jClient` - Graph operations

---

### 7. `draft_graph_service.py`
**File:** `contexual_intelligence/services/ontology/draft_graph_service.py`

**Purpose:** Manages draft graphs (staging area before merging to main graph).

**Key Functions:**
- Draft graph creation
- Staging operations
- Graph merging preparation

**Used By:**
- `AutonomousGraphBuilder` - Draft graph workflow

**Dependencies:**
- `Neo4jClient` - Graph operations

---

### 8. `graph_merge_service.py`
**File:** `contexual_intelligence/services/ontology/graph_merge_service.py`

**Purpose:** Merges draft graphs into the main graph with conflict resolution.

**Key Functions:**
- Graph merging
- Conflict detection and resolution
- Duplicate node handling

**Used By:**
- `AutonomousGraphBuilder` - Graph merge step

**Dependencies:**
- `DeterministicIDService` - ID generation
- `Neo4jClient` - Graph operations

---

### 9. `canonical_node_extractor.py`
**File:** `contexual_intelligence/services/ontology/canonical_node_extractor.py`

**Purpose:** Extracts nodes aligned with reference ontology (canonical forms).

**Key Functions:**
- Reference ontology matching
- Canonical node extraction
- Ontology alignment

**Used By:**
- `AutonomousGraphBuilder` - Canonical extraction
- `CriticalNodeExtractor` - Reference filtering

**Dependencies:**
- Reference ontology CSV file
- `Neo4jClient` - Graph operations

---

### 10. `party_name_enrichment_service.py`
**File:** `contexual_intelligence/services/ontology/party_name_enrichment_service.py`

**Purpose:** Enriches party nodes by linking actual company names to Seller/Buyer roles.

**Key Functions:**
- Party name extraction
- Role assignment
- Company name linking

**Used By:**
- `AutonomousGraphBuilder` - Party enrichment step

**Dependencies:**
- `Neo4jClient` - Graph operations

---

### 11. `obligation_creator.py`
**File:** `contexual_intelligence/services/ontology/obligation_creator.py`

**Purpose:** Creates obligation nodes and relationships in the graph.

**Key Functions:**
- Obligation node creation
- Obligation set creation
- Ontology-level obligation management

**Used By:**
- `AutonomousGraphBuilder` - Obligation creation

**Dependencies:**
- `Neo4jClient` - Graph operations

---

### 12. `edge_property_inferencer.py`
**File:** `contexual_intelligence/services/ontology/edge_property_inferencer.py`

**Purpose:** Infers semantic properties for edges based on context.

**Key Functions:**
- Edge property inference
- Semantic analysis
- Relationship enrichment

**Used By:**
- `GraphEnhancementService` - Edge enhancement

**Dependencies:**
- `LLMService` - Semantic analysis

---

### 13. `graph_layers_service.py`
**File:** `contexual_intelligence/services/ontology/graph_layers_service.py`

**Purpose:** Manages graph layers (ClauseTemplate, PolicyRule, etc.).

**Key Functions:**
- Layer management
- Template storage
- Policy rule management

**Used By:**
- `AutonomousGraphBuilder` - Layer operations

**Dependencies:**
- `Neo4jClient` - Graph operations

---

### 14. `policy_engine.py`
**File:** `contexual_intelligence/services/ontology/policy_engine.py`

**Purpose:** Policy enforcement engine for validating extracted data against business rules.

**Key Functions:**
- Policy validation
- Violation detection
- Policy rule evaluation

**Used By:**
- `DraftGenerator` - Policy validation before draft generation
- `AutonomousGraphBuilder` - Policy checking

**Dependencies:**
- `Neo4jClient` - Graph queries

---

### 15. `deterministic_id_service.py`
**File:** `contexual_intelligence/services/ontology/deterministic_id_service.py`

**Purpose:** Generates deterministic IDs for nodes to enable merging and deduplication.

**Key Functions:**
- Deterministic ID generation
- ID hashing
- Duplicate detection

**Used By:**
- `GraphMergeService` - ID generation for merging
- `AutonomousGraphBuilder` - Node ID generation

---

### 16. `missing_node_extractor.py`
**File:** `contexual_intelligence/services/ontology/missing_node_extractor.py`

**Purpose:** Detects and extracts missing nodes that should exist based on context.

**Key Functions:**
- Missing node detection
- Context analysis
- Node inference

**Used By:**
- `AutonomousGraphBuilder` - Missing node extraction

**Dependencies:**
- `Neo4jClient` - Graph queries

---

### 17. `missing_edge_creator.py`
**File:** `contexual_intelligence/services/ontology/missing_edge_creator.py`

**Purpose:** Creates missing edges between nodes based on inferred relationships.

**Key Functions:**
- Missing edge detection
- Relationship inference
- Edge creation

**Used By:**
- `AutonomousGraphBuilder` - Missing edge creation

**Dependencies:**
- `Neo4jClient` - Graph operations

---

### 18. `missingness_detector.py`
**File:** `contexual_intelligence/services/ontology/missingness_detector.py`

**Purpose:** Detects missing information in the graph (completeness checking).

**Key Functions:**
- Completeness analysis
- Missing information detection
- Gap identification

**Used By:**
- `AutonomousGraphBuilder` - Completeness checking

**Dependencies:**
- `Neo4jClient` - Graph queries

---

### 19. `category_validator.py`
**File:** `contexual_intelligence/services/ontology/category_validator.py`

**Purpose:** Validates node categories and classifications.

**Key Functions:**
- Category validation
- Classification checking
- Type verification

**Used By:**
- `AutonomousGraphBuilder` - Category validation

**Dependencies:**
- `Neo4jClient` - Graph queries

---

### 20. `ontology_validator.py`
**File:** `contexual_intelligence/services/ontology/ontology_validator.py`

**Purpose:** Validates the ontology structure and consistency.

**Key Functions:**
- Ontology validation
- Consistency checking
- Schema validation

**Used By:**
- `AutonomousGraphBuilder` - Ontology validation

**Dependencies:**
- `Neo4jClient` - Graph queries

---

### 21. `ontology_metadata_service.py`
**File:** `contexual_intelligence/services/ontology/ontology_metadata_service.py`

**Purpose:** Manages ontology metadata and versioning.

**Key Functions:**
- Metadata management
- Version tracking
- Schema versioning

**Used By:**
- Various ontology services

**Dependencies:**
- `Neo4jClient` - Graph operations

---

### 22. `ontology_template.py`
**File:** `contexual_intelligence/services/ontology/ontology_template.py`

**Purpose:** Manages ontology templates for document-type-specific patterns.

**Key Functions:**
- Template management
- Pattern storage
- Template matching

**Used By:**
- `AutonomousGraphBuilder` - Template-based extraction
- `TemplateExtractor` - Pattern matching

**Dependencies:**
- `Neo4jClient` - Graph operations

---

### 23. `clause_template_creator.py`
**File:** `contexual_intelligence/services/ontology/clause_template_creator.py`

**Purpose:** Creates clause templates from extracted clauses.

**Key Functions:**
- Template creation
- Pattern extraction
- Template storage

**Used By:**
- `AutonomousGraphBuilder` - Template creation

**Dependencies:**
- `Neo4jClient` - Graph operations

---

### 24. `graph_output_generators.py`
**File:** `contexual_intelligence/services/ontology/graph_output_generators.py`

**Purpose:** Generates various output formats from the graph (CSV, JSON, etc.).

**Key Functions:**
- CSV export
- JSON export
- Graph serialization

**Used By:**
- `export_graph_to_csv.py` - CSV export utility
- `test_any_document.py` - Graph export

**Dependencies:**
- `Neo4jClient` - Graph queries

---

### 25. `semantic_relationship_inferencer.py`
**File:** `contexual_intelligence/services/ontology/semantic_relationship_inferencer.py`

**Purpose:** Infers semantic relationships between nodes using LLM.

**Key Functions:**
- Relationship inference
- Semantic analysis
- Edge creation

**Used By:**
- `AutonomousGraphBuilder` - Semantic relationship inference

**Dependencies:**
- `LLMService` - Semantic analysis

---

### 26. `ontology_aware_node_creator.py`
**File:** `contexual_intelligence/services/ontology/ontology_aware_node_creator.py`

**Purpose:** Creates nodes with awareness of ontology schema and constraints.

**Key Functions:**
- Schema-aware node creation
- Constraint validation
- Type checking

**Used By:**
- `AutonomousGraphBuilder` - Node creation

**Dependencies:**
- `Neo4jClient` - Graph operations

---

### 27. `universal_node_mapper.py`
**File:** `contexual_intelligence/services/ontology/universal_node_mapper.py`

**Purpose:** Maps nodes across different ontologies or schemas.

**Key Functions:**
- Node mapping
- Schema translation
- Cross-ontology mapping

**Used By:**
- Various services for schema translation

**Dependencies:**
- `Neo4jClient` - Graph operations

---

## Drafting Services

**Location:** `contexual_intelligence/services/drafting/`

### 1. `draft_generator.py`
**File:** `contexual_intelligence/services/drafting/draft_generator.py`

**Purpose:** Main service for generating draft documents from Decision Atoms and graph data.

**Key Functions:**
- Draft document generation
- Party extraction (3-tier: Atoms → Graph → LLM)
- Dynamic prompt building
- Policy validation
- Post-processing (party name fixes, section numbering)

**Used By:**
- `test_any_document.py` - Draft generation
- `contexual_intelligence/api/main.py` - Draft generation endpoint

**Dependencies:**
- `OntologyService` - Decision Atom queries
- `LLMService` - LLM-powered generation
- `PolicyEngine` - Policy validation
- `ClauseReasoner` - Clause reasoning
- `ProvenanceService` - Decision trace tracking
- `SchemaService` - Schema guidance

---

### 2. `kg_first_drafting_service.py`
**File:** `contexual_intelligence/services/drafting/kg_first_drafting_service.py`

**Purpose:** Knowledge Graph-first drafting workflow (prioritizes graph data over LLM).

**Key Functions:**
- KG-first generation
- Reference section retrieval
- Style matching
- Precedent search

**Used By:**
- `DraftGenerator` - KG-first mode

**Dependencies:**
- `OntologyService` - Graph queries
- `ReferenceDocumentService` - Reference retrieval

---

### 3. `drafting_services.py`
**File:** `contexual_intelligence/services/drafting/drafting_services.py`

**Purpose:** Combined service for KG-first drafting workflow.

**Key Functions:**
- Style-aware generation
- Reference section retrieval
- Policy enforcement
- Section completion tracking

**Used By:**
- `DraftGenerator` - Drafting workflow

**Dependencies:**
- `ReferenceDocumentService` - Reference documents
- `PolicyEngine` - Policy enforcement

---

### 4. `clause_agent.py`
**File:** `contexual_intelligence/services/drafting/clause_agent.py`

**Purpose:** RAG (Retrieval-Augmented Generation) agent for clause generation.

**Key Functions:**
- Clause retrieval
- Context-aware generation
- Reference matching

**Used By:**
- `DraftGenerator` - Clause generation
- `contexual_intelligence/api/main.py` - Clause generation endpoint

**Dependencies:**
- `LLMService` - LLM generation
- `EmbeddingService` - Vector search
- `ReferenceDocumentService` - Reference retrieval

---

### 5. `clause_reasoner.py`
**File:** `contexual_intelligence/services/drafting/clause_reasoner.py`

**Purpose:** Reasons about clauses and their relationships.

**Key Functions:**
- Clause dependency analysis
- Relationship reasoning
- Consistency checking

**Used By:**
- `DraftGenerator` - Clause reasoning

**Dependencies:**
- `LLMService` - Reasoning

---

### 6. `ripple_change_service.py`
**File:** `contexual_intelligence/services/drafting/ripple_change_service.py`

**Purpose:** Analyzes ripple effects of changes in documents.

**Key Functions:**
- Change impact analysis
- Dependency tracking
- Ripple effect detection

**Used By:**
- `contexual_intelligence/api/main.py` - Change analysis endpoint

**Dependencies:**
- `OntologyService` - Graph queries
- `LLMService` - Impact analysis

---

## Generation Services

**Location:** `contexual_intelligence/services/generation/`

### 1. `llm_service.py`
**File:** `contexual_intelligence/services/generation/llm_service.py`

**Purpose:** Unified LLM service supporting multiple providers (OpenAI, Anthropic, Cohere).

**Key Functions:**
- Text generation
- Risk identification
- Recommendation generation
- Clause comparison
- Multi-provider support

**Used By:**
- Almost all services that need LLM capabilities
- `DocumentIngestionService` - Document classification
- `DecisionAtomExtractor` - Entity extraction
- `DraftGenerator` - Draft generation
- `ClauseAgent` - Clause generation
- All extraction services

**Dependencies:**
- OpenAI, Anthropic, Cohere APIs

---

### 2. `embedding_service.py`
**File:** `contexual_intelligence/services/generation/embedding_service.py`

**Purpose:** Text embedding generation service for vector search.

**Key Functions:**
- Text embedding generation
- Vector similarity search
- Multi-provider support (OpenAI, SentenceTransformers)

**Used By:**
- `ClauseAgent` - Vector search for clause retrieval
- `AutonomousGraphBuilder` - Vector search for node matching
- `ReferenceDocumentService` - Reference document search

**Dependencies:**
- OpenAI API or SentenceTransformers

---

## Learning Services

**Location:** `contexual_intelligence/services/learning/`

### 1. `schema_service.py`
**File:** `contexual_intelligence/services/learning/schema_service.py`

**Purpose:** Manages extraction schemas generated from reference SPAs.

**Key Functions:**
- Schema generation from reference SPAs
- Schema validation against hold-out documents
- Schema storage and versioning
- Graph-based learning (learns from actual graph outputs)

**Used By:**
- `setup_few_shot_learning.py` - Schema generation
- `SchemaGuidedExtractor` - Schema loading
- `DraftGenerator` - Schema guidance

**Dependencies:**
- `SPAAnalysisService` - SPA analysis
- `ReferenceDocumentService` - Reference documents
- `LLMService` - Pattern learning
- `Neo4jClient` - Graph fetching

---

### 2. `spa_analysis_service.py`
**File:** `contexual_intelligence/services/learning/spa_analysis_service.py`

**Purpose:** Analyzes SPA documents for structure and patterns.

**Key Functions:**
- SPA structure analysis
- Backward mapping (LOI → SPA content)
- Pattern extraction
- Derivation rule creation

**Used By:**
- `setup_few_shot_learning.py` - SPA analysis
- `SchemaService` - Pattern extraction

**Dependencies:**
- `ReferenceDocumentService` - Reference documents
- `LLMService` - Analysis

---

### 3. `reference_document_service.py`
**File:** `contexual_intelligence/services/learning/reference_document_service.py`

**Purpose:** Manages reference SPA documents for few-shot learning.

**Key Functions:**
- Reference document storage
- Metadata management
- Quality scores
- Expert approval tracking
- Categorization
- Schema linking

**Used By:**
- `setup_few_shot_learning.py` - Document upload
- `SPAAnalysisService` - Reference access
- `SchemaService` - Reference access
- `ClauseAgent` - Reference retrieval
- `DraftGenerator` - Reference retrieval

**Dependencies:**
- `Neo4jClient` - Document storage

---

## Evaluation Services

**Location:** `contexual_intelligence/services/evaluation/`

### 1. `quality_metrics_service.py`
**File:** `contexual_intelligence/services/evaluation/quality_metrics_service.py`

**Purpose:** Collects and calculates quality metrics for extraction and generation.

**Key Functions:**
- Quality metric calculation
- Performance tracking
- Accuracy measurement

**Used By:**
- Evaluation scripts
- A/B testing

**Dependencies:**
- `OntologyService` - Graph queries

---

### 2. `ab_testing_service.py`
**File:** `contexual_intelligence/services/evaluation/ab_testing_service.py`

**Purpose:** Manages A/B tests for comparing different pipeline versions or extraction methods.

**Key Functions:**
- A/B test setup
- Variant management
- Result comparison

**Used By:**
- Evaluation scripts
- Experiment tracking

**Dependencies:**
- `ExperimentTracker` - Experiment tracking

---

### 3. `evaluation_harness.py`
**File:** `contexual_intelligence/services/evaluation/evaluation_harness.py`

**Purpose:** Manages collection and evaluation of metrics against defined success criteria.

**Key Functions:**
- Metric collection
- Success criteria evaluation
- Result aggregation

**Used By:**
- Evaluation scripts

**Dependencies:**
- Various evaluation services

---

### 4. `experiment_tracker.py`
**File:** `contexual_intelligence/services/evaluation/experiment_tracker.py`

**Purpose:** Tracks and stores experiment data and results.

**Key Functions:**
- Experiment tracking
- Result storage
- Metadata management

**Used By:**
- `ABTestingService` - Experiment tracking

**Dependencies:**
- Database or file storage

---

### 5. `kpi_dashboard_service.py`
**File:** `contexual_intelligence/services/evaluation/kpi_dashboard_service.py`

**Purpose:** Provides real-time KPI tracking and visualization capabilities.

**Key Functions:**
- KPI calculation
- Real-time tracking
- Dashboard data generation

**Used By:**
- Dashboard applications

**Dependencies:**
- `OntologyService` - Graph queries

---

### 6. `baseline_metrics_collector.py`
**File:** `contexual_intelligence/services/evaluation/baseline_metrics_collector.py`

**Purpose:** Collects and stores baseline performance metrics of the current system.

**Key Functions:**
- Baseline metric collection
- Performance tracking
- Historical data storage

**Used By:**
- Evaluation scripts

**Dependencies:**
- Database or file storage

---

### 7. `validation_checker.py`
**File:** `contexual_intelligence/services/evaluation/validation_checker.py`

**Purpose:** Validates extracted data for completeness and consistency.

**Key Functions:**
- Completeness checking
- Consistency validation
- Error detection

**Used By:**
- `AutonomousGraphBuilder` - Validation step
- Evaluation scripts

**Dependencies:**
- `OntologyService` - Graph queries

---

## Matter Services

**Location:** `contexual_intelligence/services/matter/`

### 1. `matter_service.py`
**File:** `contexual_intelligence/services/matter/matter_service.py`

**Purpose:** Service for managing matters (legal cases/projects).

**Key Functions:**
- Matter creation
- Matter queries
- Matter metadata management

**Used By:**
- `AutonomousGraphBuilder` - Matter management
- `contexual_intelligence/api/main.py` - Matter endpoints

**Dependencies:**
- `Neo4jClient` - Database operations

---

### 2. `document_service.py`
**File:** `contexual_intelligence/services/matter/document_service.py`

**Purpose:** Service for managing documents within matters.

**Key Functions:**
- Document creation
- Document queries
- Document metadata management

**Used By:**
- `AutonomousGraphBuilder` - Document management
- `contexual_intelligence/api/main.py` - Document endpoints

**Dependencies:**
- `Neo4jClient` - Database operations

---

## Pipeline Services

**Location:** `contexual_intelligence/services/pipeline/`

### 1. `async_pipeline.py`
**File:** `contexual_intelligence/services/pipeline/async_pipeline.py`

**Purpose:** Async pipeline service for executing document processing pipeline with progress tracking.

**Key Functions:**
- Async pipeline execution
- Progress tracking
- Error handling
- Status updates

**Used By:**
- `contexual_intelligence/api/main.py` - Async processing endpoints

**Dependencies:**
- `JobService` - Job management
- `AutonomousGraphBuilder` - Pipeline execution

---

### 2. `job_service.py`
**File:** `contexual_intelligence/services/pipeline/job_service.py`

**Purpose:** Job service for managing async pipeline jobs with status tracking.

**Key Functions:**
- Job creation
- Status tracking
- Result storage

**Used By:**
- `AsyncPipeline` - Job management

**Dependencies:**
- Database or Redis for job storage

---

## Provenance Services

**Location:** `contexual_intelligence/services/provenance/`

### 1. `provenance_service.py`
**File:** `contexual_intelligence/services/provenance/provenance_service.py`

**Purpose:** Service for logging and tracking Decision Traces for draft generation explainability.

**Key Functions:**
- Decision trace logging
- Trace retrieval
- Explainability tracking

**Used By:**
- `DraftGenerator` - Decision trace logging
- `contexual_intelligence/api/main.py` - Trace retrieval endpoint

**Dependencies:**
- `Neo4jClient` - Trace storage

---

## Service Connection Map

### Main Pipeline Flow

```
test_any_document.py
  │
  ├─> DocumentIngestionService
  │     ├─> LLMService (classification)
  │     ├─> OCRPreprocessor (if scanned)
  │     └─> ClauseSegmentationService
  │
  ├─> AutonomousGraphBuilder
  │     ├─> DecisionAtomExtractor
  │     │     └─> LLMService
  │     ├─> SchemaGuidedExtractor (if enabled)
  │     │     ├─> SchemaService
  │     │     ├─> DecisionAtomExtractor
  │     │     └─> ReferenceDocumentService
  │     ├─> EnhancedLOIExtractor
  │     ├─> TemplateExtractor
  │     ├─> ObligationExtractor
  │     ├─> LegalConceptExtractor
  │     ├─> AdvancedNodeExtractor
  │     ├─> SPAModuleExtractor
  │     ├─> CriticalNodeExtractor
  │     ├─> HybridGraphBuilder
  │     ├─> NodePromotionService
  │     ├─> GraphEnhancementService
  │     │     └─> EdgePropertyInferencer
  │     ├─> DraftGraphService
  │     ├─> GraphMergeService
  │     │     └─> DeterministicIDService
  │     ├─> CanonicalNodeExtractor
  │     ├─> PartyNameEnrichmentService
  │     ├─> ObligationSetCreator
  │     ├─> OntologyObligationCreator
  │     ├─> GraphLayersService
  │     ├─> PolicyEngine
  │     ├─> EmbeddingService
  │     └─> Neo4jClient (all graph operations)
  │
  ├─> OntologyService
  │     └─> Neo4jClient
  │
  ├─> DraftGenerator
  │     ├─> OntologyService
  │     ├─> LLMService
  │     ├─> PolicyEngine
  │     ├─> ClauseReasoner
  │     ├─> ProvenanceService
  │     ├─> SchemaService
  │     ├─> KGFirstDraftingService
  │     ├─> DraftingServices
  │     └─> ClauseAgent
  │           ├─> LLMService
  │           ├─> EmbeddingService
  │           └─> ReferenceDocumentService
  │
  └─> export_graph_to_csv
        └─> GraphOutputGenerators
              └─> Neo4jClient
```

### Schema Setup Flow

```
setup_few_shot_learning.py
  │
  ├─> ReferenceDocumentService
  │     └─> Neo4jClient
  │
  ├─> DocumentIngestionService
  │     └─> LLMService
  │
  ├─> SPAAnalysisService
  │     ├─> ReferenceDocumentService
  │     └─> LLMService
  │
  └─> SchemaService
        ├─> SPAAnalysisService
        ├─> ReferenceDocumentService
        ├─> LLMService
        └─> Neo4jClient (graph fetching)
```

### API Flow

```
contexual_intelligence/api/main.py
  │
  ├─> MatterService
  │     └─> Neo4jClient
  │
  ├─> DocumentService
  │     └─> Neo4jClient
  │
  ├─> DocumentIngestionService
  │
  ├─> AutonomousGraphBuilder
  │
  ├─> OntologyService
  │
  ├─> DraftGenerator
  │
  ├─> RippleChangeService
  │
  ├─> ClauseAgent
  │
  └─> ProvenanceService
```

---

## Summary Statistics

- **Total Services:** 78+ Python files
- **Main Entry Points:** 3 (test_any_document.py, setup_few_shot_learning.py, api/main.py)
- **Service Categories:** 10
- **Core Orchestrator:** AutonomousGraphBuilder (coordinates 20+ sub-services)
- **Most Used Service:** LLMService (used by 15+ services)
- **Database Layer:** Neo4jClient (used by 30+ services)

---

**Last Updated:** 2025-01-13
