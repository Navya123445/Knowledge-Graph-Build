# Pipeline Architecture & Codebase Schema

## Overview
This document provides a comprehensive directory structure and one-line description of every script in the ontology multi-tenant pipeline system.

---

## Root Directory Structure

```
ontology_multi_tenant/
├── contexual_intelligence/          # Main contextual intelligence service
├── qlaws-mulit-tenant_v2/           # Multi-tenant authentication & authorization service
├── qlaws-graph/                     # Legal knowledge graph API service
├── test_docs/                       # Test documents for pipeline testing
├── venv/                            # Python virtual environment
└── [root scripts]                   # Utility and test scripts
```

---

## Root Level Scripts

### Utility & Maintenance Scripts

| File | Description |
|------|-------------|
| `analyze_graph_connectivity.py` | Analyzes Neo4j graph connectivity and identifies disconnected components |
| `clear_neo4j.py` | Clears all nodes and relationships from Neo4j database |
| `export_graph_to_csv.py` | Exports complete ontology graph (nodes, edges, decision atoms) to CSV format |
| `find_neo4j_path.py` | Queries Neo4j to find the data directory path |
| `fix_neo4j_transaction_log.py` | Diagnoses and provides instructions for fixing Neo4j transaction log corruption |
| `repair_neo4j_database.py` | Repairs Neo4j database by checking health and resetting if needed |
| `validate_fixes.py` | Quick validation script to check if database fixes are working |
| `test_any_document.py` | General document pipeline test script for running full pipeline on any document |
| `test_pipeline_with_otel_enhanced.py` | Enhanced pipeline test with OpenTelemetry showing detailed timing breakdown |

### Enhanced Few-Shot Learning Scripts

| File | Description |
|------|-------------|
| `process_reference_spas_batch.py` | Batch processing script for processing multiple reference SPA documents through the complete pipeline to create graphs in Neo4j (40+ documents, ~5.6 min/document, creates 33,741+ nodes and 85,536+ edges) |
| `setup_few_shot_learning.py` | Enhanced few-shot learning setup script with graph-based learning support - generates extraction schemas from reference SPAs, learns relationships from actual graph outputs, and creates enhanced schemas with learned patterns |
| `compare_extraction_methods.py` | Comparison script for comparing schema-guided vs generic extraction methods - exports both graphs to CSV and provides detailed comparison metrics |

### PowerShell Scripts

| File | Description |
|------|-------------|
| `fix_neo4j.ps1` | PowerShell script to fix corrupted Neo4j transaction log (standalone installation) |
| `fix_neo4j_docker.ps1` | PowerShell script to fix Neo4j transaction log in Docker container |
| `optimize_performance.ps1` | Updates .env file with optimized settings for < 3 minute pipeline execution |

### Configuration & Documentation

| File | Description |
|------|-------------|
| `requirements.txt` | Python dependencies for root-level scripts |
| `env.example` | Example environment variables configuration file |
| `README.md` | Main project README documentation |
| `docker-compose.jaeger.yml` | Docker Compose configuration for Jaeger tracing |
| `ONTOLOGY_GRAPH_TECHNICAL_SCHEMA.md` | Technical schema documentation for ontology graph (updated with latest 50+ node types, 60+ edge types, SPA module, and graph layer nodes) |
| `ENHANCED_FEW_SHOT_LEARNING.md` | Comprehensive documentation for enhanced few-shot learning with graph-based learning, batch processing, and relationship extraction patterns |
| `IMPLEMENTATION_STRATEGY.md` | Combined implementation strategy and status document tracking plan and progress for GOAL + Dev Roadmap + Few-Shot Learning |
| `__COMPREHENSIVE ONTOLOGY GRAPH ANALYSIS & IMPROVEM.md` | Comprehensive ontology graph analysis and improvement documentation |

### Data Files

| File | Description |
|------|-------------|
| `Zephyr_Ontology_Phase1(Nodes).csv` | Reference ontology nodes data |
| `Zephyr_Ontology_Phase1(Edges).csv` | Reference ontology edges data |
| `Zephyr_Ontology_Phase1(Dictionary Table).csv` | Reference ontology dictionary table |

---

## contexual_intelligence/ - Main Service

### API Layer (`contexual_intelligence/api/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for API module |
| `main.py` | FastAPI application with REST endpoints for matter management, document upload, decision atom retrieval, draft generation |
| `auth.py` | Authentication and authorization integration with qlaws-multi-tenant_v2 for JWT-based auth and RBAC |
| `middleware.py` | API middleware for authentication and request processing |

### Configuration (`contexual_intelligence/config/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for config module |
| `settings.py` | Centralized configuration settings loaded from environment variables (.env) |
| `schemas.py` | Pydantic data models for type safety, validation, and serialization throughout the system |
| `ontology_schema.py` | Ontology schema definitions for legal knowledge graph (node types, edge types, Decision Atom types, SPA module nodes, graph layer nodes) |
| `document_type_repository.py` | Centralized repository for document type mappings, templates, draft types, and category profiles (includes SAFE/Convertible Note support, enhanced detection logic, and improved prompt templates) |
| `base_ontology_template.json` | Base ontology template JSON configuration |
| `success_criteria.json` | Success criteria configuration for evaluation framework (baseline metrics, 6-month targets, 12-month targets, KPI definitions) |
| `extraction_schemas/` | Directory for storing learned extraction schemas (JSON format, versioned, e.g., `loi_extraction_schema_v1.0.json`) |
| `reference_documents/` | Directory for storing reference SPA documents for few-shot learning (managed by reference_document_service) |

### Services (`contexual_intelligence/services/`)

#### Core Services

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for services module |

#### Ingestion Services (`services/ingestion/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for ingestion module |
| `document_ingestion_service.py` | Document ingestion service for PDF parsing, classification, text extraction, and OCR processing |
| `clause_segmentation.py` | Service for segmenting documents into clauses |
| `ocr_preprocessor.py` | OCR preprocessing service for document text extraction |
| `tracing_utils.py` | Utility functions for OpenTelemetry tracing and instrumentation |

#### Extraction Services (`services/extraction/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for extraction module |
| `decision_atom_extractor.py` | LLM-powered Decision Atom extractor with dynamic party/entity extraction (supports SAFE/Convertible Note terms, enhanced validation, quality scoring) |
| `enhanced_loi_extractor.py` | Enhanced extractor specifically for Letter of Intent (LOI) documents |
| `enhanced_spa_parser.py` | Enhanced parser for Share Purchase Agreement (SPA) documents |
| `obligation_extractor.py` | Extracts legal obligations from documents |
| `legal_concept_extractor.py` | Extracts legal concepts from document text |
| `template_extractor.py` | Extracts templates and patterns from documents (with dynamic pattern loading) |
| `advanced_node_extractor.py` | Advanced node extraction service for complex entity extraction |
| `critical_node_extractor.py` | Extracts critical nodes from documents |
| `schema_guided_extractor.py` | Schema-guided extractor using learned extraction schemas from reference SPAs with graph-based learning (40-60% improvement target, learns from actual graph outputs) |
| `spa_module_extractor.py` | Extracts SPA module-specific nodes (Consideration, RepresentationsWarranties, Covenants, IndemnityLimitations, etc.) |

#### Ontology Services (`services/ontology/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for ontology module |
| `graph_builder.py` | Autonomous graph builder that creates Matter Graph from documents (with Draft Graph integration and batch processing support) |
| `ontology_service.py` | High-level service for querying the Matter Graph (Decision Atoms, documents, matter context, MVP read models: get_deal_summary, get_indemnity_terms, get_conditions_precedent, get_definitions_index, get_missingness_and_flags) |
| `neo4j_client.py` | Neo4j database client wrapper for graph operations (includes graph fetching for batch processing) |
| `hybrid_graph_builder.py` | Hybrid graph building service combining multiple extraction strategies (includes graph refinement) |
| `graph_enhancement_service.py` | Service for enhancing and refining the knowledge graph (includes party relationship enhancement) |
| `graph_layers_service.py` | Combined service for managing three-layer graph architecture (Clause Graph and Policy Graph) |
| `graph_merge_service.py` | Service for merging Draft Graph into persistent Matter Graph with validation, versioning, and provenance tracking |
| `draft_graph_service.py` | Service for managing temporary Draft Graph (staging area before Matter Graph commit with confidence scoring and evidence tracking) |
| `deterministic_id_service.py` | Service for generating stable, deterministic IDs for graph nodes (hash-based identifiers) |
| `obligation_creator.py` | Combined service for creating ontology-level obligation nodes and obligation sets |
| `category_validator.py` | Validates extracted data against category-specific constraints and schema requirements (NDA, MSA/SaaS/DPA, SPA/M&A profiles) |
| `missingness_detector.py` | Detects missing critical information based on category profiles and schema requirements (creates "Open Items" nodes) |
| `party_name_enrichment_service.py` | Service for enriching party names with normalization, aliases, and relationship enhancement |
| `node_promotion_service.py` | Service for promoting nodes to higher ontology layers |
| `ontology_aware_node_creator.py` | Creates ontology-aware nodes with proper metadata |
| `canonical_node_extractor.py` | Extracts canonical node representations |
| `universal_node_mapper.py` | Maps nodes to universal ontology schema |
| `edge_property_inferencer.py` | Infers properties for graph edges |
| `semantic_relationship_inferencer.py` | Infers semantic relationships between nodes |
| `ontology_metadata_service.py` | Service for managing ontology metadata and dictionary tables |
| `ontology_validator.py` | Validates ontology graph structure and compliance |
| `ontology_template.py` | Manages ontology templates for different document types |
| `policy_engine.py` | Policy engine for evaluating business rules and constraints |

#### Drafting Services (`services/drafting/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for drafting module |
| `draft_generator.py` | Enhanced draft generator with LLM-driven party extraction, dynamic clause generation, production-ready error handling, automatic post-processing (party name fixes, section numbering, calculation corrections), multi-tier fallback system, and robust validation (KG-first, LLM-last architecture) |
| `drafting_services.py` | Combined service for KG-first drafting workflow (style-aware generation using reference SPAs, reference section retrieval for style matching, policy enforcement before generation, 40-50% reduction in manual edits target, 90%+ section completion target) |
| `clause_agent.py` | Clause agent for RAG (Retrieval-Augmented Generation) workflow |
| `clause_reasoner.py` | Service for reasoning about clauses and their relationships |
| `ripple_change_service.py` | Service for analyzing ripple effects of changes in documents |

#### Generation Services (`services/generation/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for generation module |
| `llm_service.py` | Unified LLM service supporting multiple providers (OpenAI, Anthropic, Cohere) |
| `embedding_service.py` | Text embedding generation service for vector search |

#### Learning Services (`services/learning/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for learning module |
| `reference_document_service.py` | Combined service for managing reference SPA documents (storage, metadata management, quality scores, expert approval, categorization, schema linking) |
| `schema_service.py` | Combined service for extraction schema management with enhanced graph-based learning (generation from reference graphs, validation against hold-out documents, storage, versioning, learns relationships from actual graph outputs, learns extraction patterns from evidence text) |
| `spa_analysis_service.py` | Combined service for SPA analysis and backward mapping (LOI → SPA content mapping, structure analysis, pattern extraction, derivation rules) |

#### Evaluation Services (`services/evaluation/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for evaluation module |
| `evaluation_harness.py` | Manages collection and evaluation of metrics against defined success criteria |
| `baseline_metrics_collector.py` | Collects and stores baseline performance metrics of the current system |
| `ab_testing_service.py` | Manages A/B tests for comparing different pipeline versions or extraction methods |
| `experiment_tracker.py` | Tracks and stores experiment data and results |
| `kpi_dashboard_service.py` | Provides real-time KPI tracking and visualization capabilities |
| `validation_checker.py` | Combined service for validating extracted data (completeness and consistency checking) |

#### Matter Services (`services/matter/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for matter module |
| `matter_service.py` | Service for managing matters (legal cases/projects) |
| `document_service.py` | Service for managing documents within matters |

#### Pipeline Services (`services/pipeline/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for pipeline module |
| `async_pipeline.py` | Async pipeline service for executing document processing pipeline with progress tracking |
| `job_service.py` | Job service for managing async pipeline jobs with status tracking |

#### Provenance Services (`services/provenance/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for provenance module |
| `provenance_service.py` | Service for logging and tracking Decision Traces for draft generation explainability |

### Utility Scripts (`contexual_intelligence/`)

| File | Description |
|------|-------------|
| `clause_agent_demo.py` | Demo script for ClauseAgent RAG workflow demonstration |
| `debug_neo4j_connection.py` | Debug script for testing Neo4j connection without printing secrets |
| `list_matter_ids.py` | Utility script to list matter IDs from Neo4j |
| `test_token.py` | Script to generate test JWT token for local development |
| `opentelemetry_config.py` | OpenTelemetry configuration for observability across the pipeline |

### Tests (`contexual_intelligence/tests/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for tests module |
| `test_matter_service.py` | Unit tests for matter service |
| `test_ontology_service.py` | Unit tests for ontology service |

### Output (`contexual_intelligence/output/`)

| Directory/File | Description |
|----------------|-------------|
| `*.txt` | Generated draft documents |
| `*.csv` | Exported ontology graph data |
| `*.log` | Pipeline execution logs |
| `*/` | Directory exports with Nodes.csv and Edges.csv |
| `batch_processing_results_[timestamp].json` | Batch processing results with detailed statistics (nodes, edges, processing time per document) |
| `reference_spa_document_ids.txt` | List of document IDs for schema generation (created by batch processing) |
| `ontology_graph_export_*.csv` | Graph exports per document (created during batch processing) |
| `generated_draft_*.txt` | Draft generations per document (created during batch processing) |

### Documentation (`contexual_intelligence/`)

| File | Description |
|------|-------------|
| `LOCAL_SETUP_GUIDE.md` | Local setup and development guide |
| `product_plan.pdf` | Product planning document |
| `TAD.pdf` | Technical Architecture Document |

---

## qlaws-mulit-tenant_v2/ - Multi-Tenant Service

### Application Core (`app/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for app module |
| `main.py` | FastAPI application entry point with lifespan management and router registration |

### Core Module (`app/core/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for core module |
| `config.py` | Application configuration settings |
| `database.py` | Database connection and pool management |
| `cache.py` | Redis cache connection and management |
| `security.py` | Security utilities for JWT, encryption, and authentication |
| `auth_strategy.py` | Authentication strategy implementations |
| `encryption.py` | Encryption utilities for sensitive data |
| `email.py` | Email service configuration |
| `exceptions.py` | Custom exception classes |
| `limiter.py` | Rate limiting configuration |

### Dependencies (`app/dependencies/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for dependencies module |
| `auth_utils.py` | Authentication utility functions and dependencies |
| `database.py` | Database dependency injection |
| `db.py` | Database connection dependencies |
| `permissions.py` | Permission checking dependencies |
| `rls.py` | Row-Level Security (RLS) middleware and dependencies |

### Modules (`app/modules/`)

#### API Keys Module (`modules/api_keys/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for API key management endpoints |
| `service.py` | Business logic for API key operations |
| `repository.py` | Data access layer for API keys |
| `schemas.py` | Pydantic schemas for API key data models |

#### Audit Module (`modules/audit/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for audit logging endpoints |
| `service.py` | Business logic for audit operations |
| `repository.py` | Data access layer for audit logs |
| `schemas.py` | Pydantic schemas for audit data models |

#### Auth Module (`modules/auth/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for authentication endpoints |
| `service.py` | Business logic for authentication operations |
| `repository.py` | Data access layer for user authentication |
| `schemas.py` | Pydantic schemas for authentication data models |
| `jwt_utils.py` | JWT token generation and validation utilities |
| `utils.py` | Authentication utility functions |
| `constants.py` | Authentication-related constants |
| `dependencies.py` | Authentication dependencies |
| `exceptions.py` | Authentication-specific exceptions |
| `password_reset_service.py` | Password reset service |
| `password_reset_repository.py` | Password reset data access |
| `session_service.py` | Session management service |
| `session_repository.py` | Session data access |
| `token_blacklist.py` | JWT token blacklist management |

##### MFA Submodule (`modules/auth/mfa/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for Multi-Factor Authentication endpoints |
| `service.py` | Business logic for MFA operations |
| `repository.py` | Data access layer for MFA |
| `schemas.py` | Pydantic schemas for MFA data models |

#### Groups Module (`modules/groups/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for group management endpoints |
| `service.py` | Business logic for group operations |
| `repository.py` | Data access layer for groups |
| `schemas.py` | Pydantic schemas for group data models |

#### Invitations Module (`modules/invitations/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for invitation endpoints |
| `service.py` | Business logic for invitation operations (Service.py) |
| `repository.py` | Data access layer for invitations |
| `schemas.py` | Pydantic schemas for invitation data models |

#### Roles Module (`modules/roles/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for role management endpoints |
| `service.py` | Business logic for role operations |
| `repository.py` | Data access layer for roles |
| `schemas.py` | Pydantic schemas for role data models |

#### SCIM Module (`modules/scim/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for SCIM (System for Cross-domain Identity Management) endpoints |
| `service.py` | Business logic for SCIM operations |
| `repository.py` | Data access layer for SCIM |
| `schemas.py` | Pydantic schemas for SCIM data models |

#### SSO Module (`modules/sso/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for Single Sign-On (SSO) endpoints |
| `service.py` | Business logic for SSO operations |
| `repository.py` | Data access layer for SSO |
| `schemas.py` | Pydantic schemas for SSO data models |

#### System Module (`modules/system/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for system management endpoints |
| `service.py` | Business logic for system operations |
| `repository.py` | Data access layer for system data |
| `schemas.py` | Pydantic schemas for system data models |

#### Tenants Module (`modules/tenants/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for tenant management endpoints |
| `service.py` | Business logic for tenant operations |
| `repository.py` | Data access layer for tenants |
| `schemas.py` | Pydantic schemas for tenant data models |

#### Users Module (`modules/users/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization |
| `router.py` | FastAPI router for user management endpoints |
| `service.py` | Business logic for user operations |
| `repository.py` | Data access layer for users |
| `schemas.py` | Pydantic schemas for user data models |

### Shared Utilities (`app/shared/`)

| File | Description |
|------|-------------|
| `exceptions.py` | Shared exception classes across modules |
| `utils.py` | Shared utility functions |

### Configuration Files

| File | Description |
|------|-------------|
| `config_dev.py` | Development environment configuration |
| `config_prod.py` | Production environment configuration |
| `requirements.txt` | Python dependencies for multi-tenant service |
| `pytest.ini` | Pytest configuration |
| `yoyo.ini` | Database migration configuration (Yoyo) |

### Database Files

| File | Description |
|------|-------------|
| `qlaws_db_schema.sql` | Main database schema SQL |
| `authz_db_schema.sql` | Authorization database schema SQL |
| `seed.sql` | Database seed data SQL |
| `insert_query.sql` | Sample insert queries |
| `seed_db.py` | Python script to seed database |

### Migration Files (`migrations/`)

| File | Description |
|------|-------------|
| `20251121_01_ibRNV-initial-schema.py` | Initial database schema migration |

### Tests (`tests/`)

| Directory | Description |
|-----------|-------------|
| `*.py` | Test files for various modules (22 test files total) |

### Docker & Deployment

| File | Description |
|------|-------------|
| `Dockerfile` | Docker image definition for multi-tenant service |
| `docker-compose.yml` | Docker Compose configuration |
| `entrypoint.sh` | Container entrypoint script |

### Utility Scripts

| File | Description |
|------|-------------|
| `check_connections.py` | Script to check PostgreSQL and Redis connections |

### Documentation

| File | Description |
|------|-------------|
| `README.md` | Multi-tenant service README |
| `README_PROD.md` | Production deployment README |

---

## qlaws-graph/ - Legal Knowledge Graph API

### Application (`app/`)

| File | Description |
|------|-------------|
| `__init__.py` | Package initialization for app module |
| `main.py` | FastAPI application entry point for Legal Knowledge Graph API |
| `routes.py` | API route definitions for documents, clauses, and graph queries |
| `models.py` | Pydantic models for Document, Clause, and Term schemas |
| `database.py` | Neo4j database client and operations (LegalGraphDB class) |
| `config.py` | Configuration settings for Neo4j connection |

### Data Directory (`data/`)

| Directory | Description |
|-----------|-------------|
| `databases/` | Neo4j database files |
| `dbms/` | Database management system files |
| `transactions/` | Transaction log files |
| `server_id` | Neo4j server identifier |

### Logs (`logs/`)

| File | Description |
|------|-------------|
| `debug.log` | Debug logging output |
| `http.log` | HTTP request logging |
| `neo4j.log` | Neo4j-specific logging |
| `query.log` | Query execution logging |
| `security.log` | Security event logging |

### Configuration Files

| File | Description |
|------|-------------|
| `requirements.txt` | Python dependencies for graph API |
| `Dockerfile` | Docker image definition for graph API |
| `docker-compose.yml` | Docker Compose configuration for Neo4j and API |
| `README_ME.txt` | Graph API documentation |

---

## test_docs/ - Test Documents

Contains various test PDF documents for pipeline testing:
- Immigration documents (Form I-862, Habeas petitions, etc.)
- M&A documents (LOI, SPA, Term Sheets)
- Legal case documents (Rosa Martinez, María Isabel Ramos-Lopez)
- Various corporate documents (INTEGRATED BRANDS, FCSTONE GROUP, etc.)

---

## Pipeline Flow Overview

### Standard Pipeline Flow

### 1. Document Ingestion
- **Entry Point**: `contexual_intelligence/api/main.py` (POST `/documents/upload`)
- **Service**: `contexual_intelligence/services/ingestion/document_ingestion_service.py`
- **Process**: PDF parsing → Text extraction → OCR (if needed) → Document classification → Category identification → Schema loading (if available)

### 2. Clause Segmentation
- **Service**: `contexual_intelligence/services/ingestion/clause_segmentation.py`
- **Process**: Segments document text into individual clauses

### 3. Decision Atom Extraction
- **Service**: `contexual_intelligence/services/extraction/decision_atom_extractor.py`
- **Process**: LLM-powered extraction of decision atoms (deal facts) from clauses
- **Enhanced**: Schema-guided extraction when learned schemas are available (40-60% improvement)
- **Production Features**: Enhanced validation, quality scoring, SAFE/Convertible Note term extraction, error handling

### 4. Graph Building (with Draft Graph)
- **Service**: `contexual_intelligence/services/ontology/graph_builder.py`
- **Process**: 
  - Extracts nodes and relationships (schema-guided if available)
  - Writes to Draft Graph first (staging area)
  - Normalizes entities (party names, currencies, dates, thresholds)
  - Validates against ontology constraints and schema requirements
  - Commits to Matter Graph with versioning and provenance tracking

### 5. Graph Enhancement
- **Services**: Various ontology services (enhancement, refinement, relationship inference, party name enrichment)
- **Process**: Enhances graph with additional relationships, properties, metadata, and party relationship enhancement

### 6. Draft Generation (KG-First)
- **Service**: `contexual_intelligence/services/drafting/draft_generator.py` + `drafting_services.py`
- **Process**: 
  - Planning: Select clause types, query Decision Atoms, load schema
  - Selection: Select clause templates from Clause Graph, reference SPA sections
  - Fill: Fetch Decision Atoms via read models, retrieve style references
  - Generate: Style-aware generation with reference SPAs (40-50% reduction in manual edits)
  - Post-Processing: Automatic fixes for party names, section numbering, calculation errors, generic placeholders
  - Verify: Post-generation checks, policy compliance, style consistency
- **Production Features**:
  - Multi-tier party extraction (Decision Atoms → Graph → LLM fallback)
  - Automatic document type detection (SAFE/Convertible Note vs SPA)
  - Robust error handling with graceful degradation
  - Retry logic for LLM generation (3 attempts)
  - Quality validation and metrics tracking

### 7. Provenance Tracking
- **Service**: `contexual_intelligence/services/provenance/provenance_service.py`
- **Process**: Tracks Decision Traces for explainability

### Batch Processing Flow (Enhanced Few-Shot Learning)

### 1. Batch Processing Reference SPAs
- **Script**: `process_reference_spas_batch.py`
- **Process**: 
  - Processes 40+ reference SPA documents through complete pipeline
  - Creates graphs in Neo4j (33,741+ nodes, 85,536+ edges)
  - Tracks document IDs for schema generation
  - Generates batch processing results JSON

### 2. Schema Generation with Graph Learning
- **Script**: `setup_few_shot_learning.py`
- **Process**:
  - Fetches graphs from Neo4j for reference SPAs
  - Learns relationships from actual graph outputs
  - Learns extraction patterns from evidence text
  - Generates enhanced schema with learned patterns
  - Validates schema against hold-out documents

### 3. Comparison & Validation
- **Script**: `compare_extraction_methods.py`
- **Process**: 
  - Compares schema-guided vs generic extraction
  - Exports both graphs to CSV
  - Provides detailed comparison metrics

---

## Key Technologies

- **FastAPI**: Web framework for REST APIs
- **Neo4j**: Graph database for knowledge graph
- **PostgreSQL**: Relational database for multi-tenant data
- **Redis**: Caching layer
- **OpenTelemetry**: Observability and tracing
- **LLM Services**: OpenAI, Anthropic, Cohere for text generation
- **PyMuPDF/fitz**: PDF parsing
- **Pydantic**: Data validation and serialization

---

## Service Ports

- **Contextual Intelligence API**: Port 8000 (default)
- **Multi-Tenant Auth Service**: Port 8002 (default)
- **Legal Graph API**: Port 8001 (default)
- **Neo4j**: Port 7687 (bolt), 7474 (HTTP)
- **PostgreSQL**: Port 5432 (default)
- **Redis**: Port 6379 (default)
- **Jaeger**: Port 4317 (OTLP), 16686 (UI)

---

## Environment Variables

Key environment variables are defined in `.env` file (see `env.example`):
- Database connections (Neo4j, PostgreSQL, Redis)
- API keys (OpenAI, Anthropic, Cohere)
- JWT secrets
- Feature flags (FAST_MODE, ENABLE_HYBRID_ENHANCEMENT, etc.)

---

---

## Recent Consolidation Updates

The codebase has been consolidated to reduce file count while maintaining functionality:

### Merged Services

1. **Learning Services** (7 → 3 files):
   - `reference_document_repository.py` → merged into `reference_document_service.py`
   - `schema_generator.py` + `schema_validator.py` + `schema_repository.py` → merged into `schema_service.py`
   - `spa_analyzer.py` + `backward_mapper.py` → merged into `spa_analysis_service.py`

2. **Evaluation Services** (2 → 1 file):
   - `completeness_checker.py` + `consistency_checker.py` → merged into `validation_checker.py`

3. **Drafting Services** (3 → 1 file):
   - `style_aware_generator.py` + `reference_section_retriever.py` + `policy_enforcement_service.py` → merged into `drafting_services.py`

4. **Ontology Services** (2 → 1 file):
   - `clause_graph_service.py` + `policy_graph_service.py` → merged into `graph_layers_service.py`

### Removed Files

The following files have been removed (functionality merged into consolidated services):
- `clause_repository.py` (merged into `ontology_service.py`)
- `graph_refiner.py` (merged into `hybrid_graph_builder.py`)
- `obligation_set_creator.py` + `ontology_obligation_creator.py` (merged into `obligation_creator.py`)
- `party_relationship_enhancer.py` (merged into `graph_enhancement_service.py`)
- Various demo/debug/test scripts removed

## Latest Enhancements (2025-01-13)

### Production-Ready Pipeline Improvements

1. **Robust Error Handling**:
   - All critical operations wrapped in try-except blocks with graceful degradation
   - Detailed error logging for debugging while maintaining user-friendly messages
   - System continues processing even if individual components fail
   - Retry logic for LLM generation (up to 3 attempts) and database queries

2. **Automatic Post-Processing Pipeline**:
   - **Party Name Fixes**: Replaces generic names ("The Company", "Founders") with actual extracted names
   - **Section Numbering**: Automatically detects and fixes duplicate section numbers
   - **Calculation Corrections**: Fixes basket amounts and de minimis values from percentages
   - **Generic Placeholder Replacement**: Replaces placeholders with actual extracted values

3. **Enhanced Party Extraction**:
   - **3-Tier Fallback System**: Decision Atoms → Graph Database → LLM Extraction
   - **Role Mapping**: Automatically maps `company_name` to both "company" and "target" roles
   - **Quality Validation**: Enhanced entity name validation with confidence scoring
   - **Multi-Source Merging**: Intelligently combines parties from multiple sources

4. **Document Type Detection**:
   - **SAFE/Convertible Note Detection**: Detects from Decision Atoms (3+ indicators) or document title
   - **Template Selection**: Automatically selects appropriate template (SAFE vs SPA)
   - **Dynamic Configuration**: Uses document-specific configuration based on detected type

5. **Calculation Logic Improvements**:
   - **Basket Amount Calculation**: Automatically calculates from `basket_amount_tipping_percent` × purchase_price
   - **De Minimis Conversion**: Converts percentages to absolute amounts
   - **Currency Formatting**: Proper formatting with European number format (comma as decimal separator)

6. **Validation and Quality Checks**:
   - **Entity Name Validation**: Enhanced validation accepting company names with special characters
   - **Party Extraction Metrics**: Tracks extraction success rates and quality
   - **Data Quality Scoring**: Scores entity quality before use
   - **Confidence Thresholds**: Enforces minimum confidence for critical extractions

7. **Neo4j Query Fixes**:
   - Fixed syntax error in party extraction query: `[:DOCUMENT_HAS_PARTY|PARTY_TO_MATTER*1..2]`
   - Improved error handling for graph queries with fallback options

### Enhanced Few-Shot Learning (2025-01-06)

1. **Graph-Based Learning**:
   - Schema service enhanced with graph fetching from Neo4j
   - Learns relationships from actual graph outputs (not hardcoded rules)
   - Learns extraction patterns from evidence text using LLM
   - Reduces hardcoded relationships from ~30 to 5 essential ones

2. **Batch Processing Infrastructure**:
   - `process_reference_spas_batch.py`: Processes 40+ reference SPAs efficiently
   - Average processing time: ~5.6 minutes per document
   - Creates 33,741+ nodes and 85,536+ edges in Neo4j
   - Generates comprehensive batch processing results

3. **Enhanced Schema Generation**:
   - `setup_few_shot_learning.py`: Updated with graph learning support
   - Fetches graphs from Neo4j for reference SPAs
   - Generates schemas with learned patterns and evidence examples
   - Validates against hold-out documents (90%+ coverage target)

4. **Comparison & Validation**:
   - `compare_extraction_methods.py`: Compares schema-guided vs generic extraction
   - Exports both graphs to CSV for analysis
   - Provides detailed metrics and comparison reports

### Schema Enhancements

- **50+ Node Types**: Added SPA module nodes, Clause Graph nodes, Policy Graph nodes, Evidence, Risk, Threshold, PartyRole, Right, ApprovalConsent, DisclosureItem
- **60+ Edge Types**: Added Decision Atom relationships, Policy relationships, enhanced participation relationships, and more
- **Three-Layer Architecture**: Matter Graph (instance), Clause Graph (library), Policy Graph (firm)

### Performance Metrics

- **Batch Processing**: 100% success rate (40/40 documents), ~5.6 min/document average
- **Graph Quality**: Average 843.5 nodes and 2,138.4 edges per document
- **Edge-to-Node Ratio**: ~2.5:1 (healthy graph density)
- **Production Readiness**: All critical issues fixed, robust error handling, automatic quality assurance

---

*Last Updated: 2025-01-13*  
*Status: Production-Ready + Enhanced Few-Shot Learning Complete*

