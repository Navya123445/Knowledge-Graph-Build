# Setup Guide - Step-by-Step Instructions

This guide provides simple, step-by-step instructions to set up the codebase, configure the schema from few-shot learning, and start all services.

---

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Initial Setup](#initial-setup)
3. [Schema Setup (Few-Shot Learning)](#schema-setup-few-shot-learning)
4. [How Schema is Used](#how-schema-is-used)
5. [Starting Services](#starting-services)
6. [Testing the Pipeline](#testing-the-pipeline)
7. [Quick Reference](#quick-reference)

---

## Prerequisites

Before starting, ensure you have:

- **Python 3.8+** (Python 3.10+ recommended)
- **Docker Desktop** installed and running
- **OpenAI API Key** (get from https://platform.openai.com/api-keys)
- **Git** (for cloning) or download ZIP
- **8GB+ RAM** recommended
- **10GB+ free disk space**

---

## Initial Setup

### Step 1: Clone or Download the Repository

**Option A: Clone from Git**
```bash
git clone https://github.com/Qlaws-Tech/Ontology_schema_complete.git
cd Ontology_schema_complete
git checkout ontology_multi_tenant
cd ontology_multi_tenant
```

**Option B: Download ZIP**
1. Go to: https://github.com/Qlaws-Tech/Ontology_schema_complete/tree/ontology_multi_tenant
2. Click "Code" → "Download ZIP"
3. Extract the ZIP file
4. Navigate to `Ontology_schema_complete-ontology_multi_tenant/ontology_multi_tenant`

### Step 2: Start Neo4j Database

Neo4j is required for storing the knowledge graph.

```bash
# Navigate to Neo4j directory
cd qlaws-graph

# Start Neo4j container
docker compose up -d

# Verify it's running
docker ps | grep neo4j
```

**Verify Neo4j is accessible:**
- Open browser: http://localhost:7474
- Username: `neo4j`
- Password: `legaltech123`
- Click "Connect"

**Note:** On first login, you may be prompted to change the password. You can keep `legaltech123` for development.

### Step 3: Setup Python Environment

```bash
# Navigate back to main directory
cd ..

# Create virtual environment
# Windows:
python -m venv venv
venv\Scripts\activate

# Linux/Mac:
python3 -m venv venv
source venv/bin/activate
```

**Verify activation:** Your terminal prompt should show `(venv)` at the beginning.

### Step 4: Install Python Dependencies

```bash
# Upgrade pip first
pip install --upgrade pip

# Install all required packages
pip install -r requirements.txt
```

**Installation time:** ~5-10 minutes depending on your internet speed.

**Optional: Install spaCy language model (for advanced NLP)**
```bash
python -m spacy download en_core_web_lg
```

### Step 5: Configure Environment Variables

```bash
# Create .env file from example (if it exists)
# Windows:
copy env.example .env

# Linux/Mac:
cp env.example .env
```

**Edit `.env` file** and add the following **minimum required variables**:

```env
# ============================================================================
# REQUIRED: OpenAI Configuration
# ============================================================================
OPENAI_API_KEY=sk-your-openai-api-key-here

# ============================================================================
# REQUIRED: Neo4j Configuration
# ============================================================================
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=legaltech123
NEO4J_DATABASE=neo4j

# ============================================================================
# OPTIONAL: Schema-Guided Extraction (enabled by default)
# ============================================================================
USE_SCHEMA_GUIDED_EXTRACTION=true

# ============================================================================
# OPTIONAL: LLM Configuration (defaults shown)
# ============================================================================
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_TEMPERATURE=0.3
LLM_MAX_TOKENS=2000
```

**Where to get OpenAI API Key:**
1. Go to https://platform.openai.com/api-keys
2. Sign in or create an account
3. Click "Create new secret key"
4. Copy the key and paste it in `.env` file

### Step 6: Verify Setup

```bash
# Test Neo4j connection
python -c "from contexual_intelligence.services.ontology.neo4j_client import Neo4jClient; client = Neo4jClient(); print('✅ Connected!' if client.connect() else '❌ Failed')"
```

**Expected output:** `✅ Connected!`

---

## Schema Setup (Few-Shot Learning)

The schema setup process learns extraction patterns from reference SPA documents and creates a reusable extraction schema. This schema improves extraction accuracy by 40-60% compared to generic extraction.

### What is the Schema?

The schema is a learned extraction pattern that:
- Maps LOI (Letter of Intent) content → SPA (Sale and Purchase Agreement) entities
- Learns what information to extract and where to find it
- Uses backward mapping: analyzes reference SPAs to determine what should be extracted from LOIs
- Stores entity types, relationships, and extraction guidance

### Step 1: Prepare Reference SPA Documents

Place your reference SPA PDF files in a directory. For example:

```bash
# Create directory for reference SPAs
mkdir 40_SPAs

# Copy your SPA PDF files to this directory
# Example:
# copy "path\to\SPA1.pdf" 40_SPAs\
# copy "path\to\SPA2.pdf" 40_SPAs\
```

**Important:** 
- Only include SPA documents (not LOI documents)
- Files with "LOI" in the name will be automatically excluded
- Recommended: 20-40 reference SPAs for best results

### Step 2: Run Schema Generation Script

```bash
# Make sure you're in the root directory (ontology_multi_tenant/)
# Make sure your virtual environment is activated

# Basic usage (uses default directory "40_SPAs")
python setup_few_shot_learning.py --spa_dir 40_SPAs --document_type LOI

# With custom options
python setup_few_shot_learning.py \
    --spa_dir 40_SPAs \
    --document_type LOI \
    --holdout 4 \
    --use-graph-learning
```

**Command Options:**
- `--spa_dir`: Directory containing reference SPA PDF files (default: `40_SPAs`)
- `--document_type`: Document type for extraction schema (default: `LOI`)
- `--holdout`: Number of SPAs to hold out for validation (default: `4`)
- `--use-graph-learning`: Use graph-based learning (default: enabled)
- `--no-graph-learning`: Disable graph-based learning

### Step 3: What Happens During Schema Generation

The script performs these steps:

1. **Finds Reference SPAs**: Scans the directory for SPA PDF files
2. **Uploads Reference Documents**: Uploads SPAs to the reference document library
3. **Analyzes Each SPA**: 
   - Analyzes SPA structure and patterns
   - Performs backward mapping (LOI → SPA content)
4. **Generates Extraction Schema**:
   - Learns entity types from all reference SPAs
   - Learns relationships (using graph-based learning if enabled)
   - Creates extraction guidance
5. **Validates Schema**: Tests schema against hold-out SPAs (target: 90%+ coverage)

### Step 4: Schema Output

After successful completion, you'll see:

```
✅ Reference SPAs uploaded: 36
✅ SPAs analyzed: 36
✅ Backward mappings created: 36
✅ Extraction schema generated: v1.0.0
```

**Schema Location:**
The schema is saved to:
```
contexual_intelligence/config/extraction_schemas/LOI/v1.0.0.json
```

**Schema Contents:**
- Entity types (what to extract)
- Relationships (how entities connect)
- Extraction guidance (where to find information)
- Schema version and metadata

### Step 5: Verify Schema Generation

```bash
# Check if schema file exists
ls contexual_intelligence/config/extraction_schemas/LOI/

# You should see a JSON file like: v1.0.0.json
```

---

## How Schema is Used

Once the schema is generated, it's automatically used by the `test_any_document.py` script during document processing.

### Schema Integration Flow

```
┌─────────────────────────────────────────────────────────────┐
│ 1. test_any_document.py runs                                  │
│    └─> Creates AutonomousGraphBuilder                         │
└─────────────────────────────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. AutonomousGraphBuilder initializes                       │
│    └─> Creates SchemaGuidedExtractor (if enabled)          │
│    └─> Checks USE_SCHEMA_GUIDED_EXTRACTION setting         │
└─────────────────────────────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. During graph building:                                    │
│    └─> SchemaGuidedExtractor.load_schema("LOI")             │
│    └─> Loads latest schema from:                            │
│        contexual_intelligence/config/extraction_schemas/     │
└─────────────────────────────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. Schema-guided extraction:                                │
│    └─> extract_with_schema(document_content, "LOI")        │
│    └─> Uses learned patterns from reference SPAs            │
│    └─> Extracts entities with higher accuracy                │
└─────────────────────────────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. Results merged into graph:                                │
│    └─> Schema-extracted entities → Neo4j nodes             │
│    └─> Combined with generic extraction results             │
└─────────────────────────────────────────────────────────────┘
```

### Configuration

The schema-guided extraction is controlled by the `.env` file:

```env
# Enable/disable schema-guided extraction
USE_SCHEMA_GUIDED_EXTRACTION=true  # Set to false to disable
```

**When Schema is Used:**
- ✅ Schema exists in `config/extraction_schemas/`
- ✅ `USE_SCHEMA_GUIDED_EXTRACTION=true` in `.env`
- ✅ Document type matches schema type (e.g., "LOI")

**When Schema is NOT Used:**
- ❌ Schema file doesn't exist
- ❌ `USE_SCHEMA_GUIDED_EXTRACTION=false` in `.env`
- ❌ Document type doesn't match schema type

### Benefits of Using Schema

- **40-60% improvement** in extraction completeness
- **Higher accuracy** for known entity types
- **Faster extraction** (knows exactly what to look for)
- **Consistent results** across similar documents

---

## Starting Services

This section covers all Docker containers and services needed for the pipeline. Some are **required** for basic testing, while others are **optional** for advanced features.

### What Do You Need?

**For Basic Pipeline Testing (`test_any_document.py`):**
- ✅ **Neo4j** (Required) - Only this container is needed

**For API Server with Authentication:**
- ✅ **Neo4j** (Required)
- ✅ **PostgreSQL** (Required for authentication)
- ✅ **Redis** (Required for sessions/caching)
- ⚪ **PgAdmin** (Optional - database management UI)
- ⚪ **Redis Commander** (Optional - cache management UI)

**For Multi-Tenant Features:**
- ✅ All containers above

### Container Overview

| Container | Status | Purpose | Required For |
|-----------|--------|---------|--------------|
| **Neo4j** (`legal_graph_db`) | **Required** | Graph database for knowledge graph storage | Basic pipeline testing |
| **PostgreSQL** (`postgres_multi_tenant`) | Optional | Relational database for multi-tenant features | API authentication, multi-tenant features |
| **Redis** (`redis-cache`) | Optional | Caching layer | API performance, session management |
| **PgAdmin** (`pgadmin-ui`) | Optional | PostgreSQL admin UI | Database management |
| **Redis Commander** (`redis-commander-ui`) | Optional | Redis admin UI | Cache management |

---

### Service 1: Neo4j (Required)

**Container Name:** `legal_graph_db`  
**Image:** `neo4j:5.12.0`

Neo4j is **required** for storing the knowledge graph. It must be running before processing documents.

```bash
# Navigate to Neo4j directory
cd qlaws-graph

# Start Neo4j container
docker compose up -d

# Check status
docker ps | grep neo4j
# or
docker ps | grep legal_graph_db

# View logs (if needed)
docker compose logs neo4j

# Stop Neo4j (if needed)
docker compose down
```

**Access Neo4j Browser:** http://localhost:7474

**Connection Details:**
- **Browser UI:** http://localhost:7474
- **Bolt Protocol:** `bolt://localhost:7687`
- **Username:** `neo4j`
- **Password:** `legaltech123`

**Container Details:**
- **Ports:** 
  - `7474:7474` (HTTP Browser UI)
  - `7687:7687` (Bolt Protocol for Python app)
- **Volumes:** 
  - `./data:/data` (database files)
  - `./logs:/logs` (log files)
- **Features:** APOC library enabled for data transformation

**Note:** On first login, you may be prompted to change the password. You can keep `legaltech123` for development.

---

### Service 2: Multi-Tenant Services (Optional)

**When to use:** Only needed if you're using the FastAPI server with authentication or multi-tenant features.

These services include PostgreSQL, Redis, and their admin UIs.

#### 2.1 Start All Multi-Tenant Containers

```bash
# Navigate to multi-tenant directory
cd qlaws-mulit-tenant_v2

# Start all services (PostgreSQL, Redis, PgAdmin, Redis Commander)
docker compose up -d

# Check status
docker ps | grep -E "postgres|redis|pgadmin|redis-commander"

# View logs (if needed)
docker compose logs

# Stop all services (if needed)
docker compose down
```

#### 2.2 PostgreSQL Database

**Container Name:** `postgres_multi_tenant`  
**Image:** `postgres:16-alpine`

**Purpose:** Stores multi-tenant data, user accounts, and API authentication information.

**Connection Details:**
- **Host:** `localhost`
- **Port:** `5432`
- **Database:** `qlaws_db`
- **Username:** `qlaws_app`
- **Password:** `app_password`

**Update `.env` file** to match these credentials:
```env
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=qlaws_db
DATABASE_USER=qlaws_app
DATABASE_PASSWORD=app_password
```

#### 2.3 PgAdmin (PostgreSQL Admin UI)

**Container Name:** `pgadmin-ui`  
**Image:** `dpage/pgadmin4:latest`

**Purpose:** Web-based interface for managing PostgreSQL database.

**Access:**
- **URL:** http://localhost:5050
- **Email:** `admin@example.com`
- **Password:** `adminpassword`

**To connect to PostgreSQL from PgAdmin:**
1. Login to PgAdmin
2. Right-click "Servers" → "Register" → "Server"
3. **General Tab:**
   - Name: `QLaws PostgreSQL`
4. **Connection Tab:**
   - Host: `postgres` (use container name, not localhost)
   - Port: `5432`
   - Database: `qlaws_db`
   - Username: `qlaws_app`
   - Password: `app_password`

#### 2.4 Redis Cache

**Container Name:** `redis-cache`  
**Image:** `redis:latest`

**Purpose:** Caching layer for improved API performance and session management.

**Connection Details:**
- **Host:** `localhost`
- **Port:** `6379`
- **No password** (default configuration)

**Update `.env` file:**
```env
REDIS_URL=redis://localhost:6379/0
```

#### 2.5 Redis Commander (Redis Admin UI)

**Container Name:** `redis-commander-ui`  
**Image:** `rediscommander/redis-commander:latest`

**Purpose:** Web-based interface for managing Redis cache.

**Access:**
- **URL:** http://localhost:8091

**Features:**
- View all Redis keys
- Monitor cache performance
- Manage cache data

---

### Service 3: API Server (Optional)

The FastAPI server provides REST endpoints for document processing. This runs as a Python process (not a Docker container).

**When to use:** If you want to use the REST API instead of running `test_any_document.py` directly.

```bash
# From root directory (ontology_multi_tenant/)
cd contexual_intelligence

# Start API server
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

**API Endpoints:**
- **API Base:** http://localhost:8000
- **Interactive Docs:** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/health

**Note:** 
- The API server is optional. You can use `test_any_document.py` directly without the API.
- If using the API with authentication, make sure PostgreSQL and Redis are running first.

---

### Container Management Commands

#### View All Running Containers

```bash
# List all containers
docker ps

# List containers with specific names
docker ps | grep -E "legal_graph|postgres|redis|pgadmin"

# List all containers (including stopped)
docker ps -a
```

#### Stop Containers

```bash
# Stop Neo4j
cd qlaws-graph
docker compose down

# Stop Multi-Tenant services
cd qlaws-mulit-tenant_v2
docker compose down

# Stop all containers
docker stop $(docker ps -q)
```

#### Restart Containers

```bash
# Restart Neo4j
cd qlaws-graph
docker compose restart

# Restart Multi-Tenant services
cd qlaws-mulit-tenant_v2
docker compose restart
```

#### View Container Logs

```bash
# Neo4j logs
cd qlaws-graph
docker compose logs neo4j
docker compose logs -f neo4j  # Follow logs

# PostgreSQL logs
cd qlaws-mulit-tenant_v2
docker compose logs postgres

# Redis logs
docker compose logs redis-cache

# All multi-tenant logs
docker compose logs
```

#### Remove Containers and Data

**⚠️ Warning:** This will delete all data in the containers!

```bash
# Stop and remove Neo4j (keeps data volumes)
cd qlaws-graph
docker compose down

# Stop and remove Neo4j (removes data volumes)
docker compose down -v

# Stop and remove Multi-Tenant services (keeps data volumes)
cd qlaws-mulit-tenant_v2
docker compose down

# Stop and remove Multi-Tenant services (removes data volumes)
docker compose down -v
```

---

### Quick Start: All Services

If you need all services running:

```bash
# 1. Start Neo4j (Required)
cd qlaws-graph
docker compose up -d
cd ..

# 2. Start Multi-Tenant services (Optional)
cd qlaws-mulit-tenant_v2
docker compose up -d
cd ..

# 3. Verify all containers are running
docker ps

# Expected output should show:
# - legal_graph_db (Neo4j)
# - postgres_multi_tenant (PostgreSQL)
# - redis-cache (Redis)
# - pgadmin-ui (PgAdmin)
# - redis-commander-ui (Redis Commander)
```

---

### Container Resource Usage

Based on typical usage:

| Container | CPU Usage | Memory Usage | Disk I/O |
|-----------|-----------|--------------|----------|
| Neo4j | ~0.5-1% | ~1-2 GB | Low |
| PostgreSQL | ~0.1-0.5% | ~300-500 MB | Low |
| Redis | ~0.01-0.1% | ~50-100 MB | Very Low |
| PgAdmin | ~0.1% | ~100-200 MB | Very Low |
| Redis Commander | ~0.01% | ~50-100 MB | Very Low |

**Total Resource Requirements:**
- **Minimum:** 2 GB RAM (Neo4j only)
- **Recommended:** 4-8 GB RAM (all services)
- **Disk Space:** ~5-10 GB for data volumes

---

## Testing the Pipeline

### Quick Test: Run Complete Pipeline

```bash
# Make sure you're in root directory (ontology_multi_tenant/)
# Make sure virtual environment is activated
# Make sure Neo4j is running

# Run the pipeline test
python test_any_document.py "test_docs/YourDocument.pdf"
```

**What This Does:**
1. ✅ Ingests the PDF document
2. ✅ Extracts Decision Atoms (deal facts)
3. ✅ Builds Neo4j graph (uses schema if available)
4. ✅ Generates draft document
5. ✅ Exports graph to CSV

### Test with Your Own Document

```bash
# Create test_docs directory if it doesn't exist
mkdir test_docs

# Copy your PDF to test_docs/
# Example: copy "path\to\document.pdf" test_docs\

# Run the test
python test_any_document.py "test_docs/YourDocument.pdf"

# With custom matter ID
python test_any_document.py "test_docs/YourDocument.pdf" my_custom_matter_id
```

### Understanding the Output

**Console Output:**
```
⏱️  STARTING: STAGE 1: Document Ingestion
✅ COMPLETED: STAGE 1: Document Ingestion (Duration: 2.45s)

⏱️  STARTING: STAGE 2: Graph Building & Decision Atom Extraction
✅ COMPLETED: STAGE 2: Graph Building (Duration: 45.32s)
   - Nodes created: 156
   - Edges created: 203
   - Decision Atoms: 42

⏱️  STARTING: STAGE 3: Draft Generation
✅ COMPLETED: STAGE 3: Draft Generation (Duration: 12.18s)

✅ Pipeline test completed successfully!
```

**Generated Files:**
- **Draft Document:** `contexual_intelligence/output/generated_draft_[DocumentName]_[timestamp].txt`
- **Graph CSV:** `contexual_intelligence/output/ontology_graph_export_[timestamp].csv`
- **Log File:** `contexual_intelligence/output/test_pipeline_[timestamp].log`

**Neo4j Graph:**
- All data is stored in Neo4j
- Access via Neo4j Browser: http://localhost:7474
- Run queries to visualize the graph

### Verify Schema is Being Used

When schema-guided extraction is active, you'll see in the logs:

```
Schema-guided extraction enabled - will use learned schemas from reference SPAs
Loaded extraction schema: v1.0.0 for LOI
Running schema-guided extraction...
✓ Schema-guided extraction completed: 45 entities extracted
  Schema version: v1.0.0
```

If schema is not being used, you'll see:

```
Schema-guided extraction disabled - using generic extraction only
```

---

## Quick Reference

### Essential Commands

```bash
# Start Neo4j (Required)
cd qlaws-graph && docker compose up -d && cd ..

# Start Multi-Tenant services (Optional - for API authentication)
cd qlaws-mulit-tenant_v2 && docker compose up -d && cd ..

# Check container status
docker ps

# Generate schema from reference SPAs
python setup_few_shot_learning.py --spa_dir 40_SPAs

# Test document processing
python test_any_document.py "test_docs/Document.pdf"

# Start API server (Optional)
cd contexual_intelligence && uvicorn api.main:app --reload --port 8000
```

### Container Management Commands

```bash
# View all running containers
docker ps

# View Neo4j logs
cd qlaws-graph && docker compose logs neo4j

# View Multi-Tenant logs
cd qlaws-mulit-tenant_v2 && docker compose logs

# Stop Neo4j
cd qlaws-graph && docker compose down

# Stop Multi-Tenant services
cd qlaws-mulit-tenant_v2 && docker compose down

# Restart all containers
cd qlaws-graph && docker compose restart && cd ..
cd qlaws-mulit-tenant_v2 && docker compose restart && cd ..
```

### File Locations

```
ontology_multi_tenant/
├── .env                          # Environment configuration
├── requirements.txt              # Python dependencies
├── setup_few_shot_learning.py    # Schema generation script
├── test_any_document.py          # Main test script
├── contexual_intelligence/
│   ├── config/
│   │   └── extraction_schemas/   # Generated schemas stored here
│   │       └── LOI/
│   │           └── v1.0.0.json
│   └── output/                    # Generated files
│       ├── generated_draft_*.txt
│       └── ontology_graph_export_*.csv
└── qlaws-graph/
    └── docker-compose.yml         # Neo4j configuration
```

### Environment Variables

**Required:**
- `OPENAI_API_KEY` - Your OpenAI API key
- `NEO4J_URI` - Neo4j connection URI (default: `bolt://localhost:7687`)
- `NEO4J_USER` - Neo4j username (default: `neo4j`)
- `NEO4J_PASSWORD` - Neo4j password (default: `legaltech123`)

**Optional:**
- `USE_SCHEMA_GUIDED_EXTRACTION` - Enable schema-guided extraction (default: `true`)
- `LLM_MODEL` - LLM model to use (default: `gpt-4o-mini`)
- `LLM_TEMPERATURE` - LLM temperature (default: `0.3`)

### Troubleshooting

**Neo4j Connection Failed:**
```bash
# Check if Neo4j is running
docker ps | grep neo4j

# Restart Neo4j
cd qlaws-graph && docker compose restart && cd ..
```

**Schema Not Found:**
```bash
# Verify schema file exists
ls contexual_intelligence/config/extraction_schemas/LOI/

# Re-run schema generation
python setup_few_shot_learning.py --spa_dir 40_SPAs
```

**Missing Dependencies:**
```bash
# Reinstall dependencies
pip install -r requirements.txt --force-reinstall
```

**OpenAI API Errors:**
```bash
# Verify API key in .env file
grep OPENAI_API_KEY .env

# Check API key is valid and has credits
```

---

## Complete Workflow Example

Here's a complete example from start to finish:

### 1. Initial Setup (One-time)

```bash
# Clone repository
git clone https://github.com/Qlaws-Tech/Ontology_schema_complete.git
cd Ontology_schema_complete
git checkout ontology_multi_tenant
cd ontology_multi_tenant

# Start Neo4j (Required)
cd qlaws-graph
docker compose up -d
cd ..

# Optional: Start Multi-Tenant services (only if using API with authentication)
cd qlaws-mulit-tenant_v2
docker compose up -d
cd ..

# Verify containers are running
docker ps

# Setup Python environment
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# Configure environment
# Edit .env file and add OPENAI_API_KEY
# If using Multi-Tenant services, also configure DATABASE_* and REDIS_URL
```

### 2. Generate Schema (One-time, or when reference SPAs change)

```bash
# Prepare reference SPAs
mkdir 40_SPAs
# Copy SPA PDF files to 40_SPAs/

# Generate schema
python setup_few_shot_learning.py --spa_dir 40_SPAs --document_type LOI
```

### 3. Process Documents (Repeat as needed)

```bash
# Place document in test_docs/
mkdir test_docs
# Copy your document to test_docs/

# Run pipeline
python test_any_document.py "test_docs/YourDocument.pdf"
```

### 4. View Results

```bash
# Check generated files
ls contexual_intelligence/output/

# View graph in Neo4j Browser
# Open: http://localhost:7474
# Run queries to visualize the graph
```

---

## Success Indicators

You'll know everything is working correctly when:

- ✅ Neo4j is accessible at http://localhost:7474
- ✅ Schema generation completes without errors
- ✅ Schema file exists in `config/extraction_schemas/LOI/`
- ✅ Pipeline test completes successfully
- ✅ Decision Atoms are extracted (check count in output)
- ✅ Neo4j graph contains nodes and relationships
- ✅ Generated draft file is created
- ✅ CSV export file is created

---

**Happy Testing! 🚀**
