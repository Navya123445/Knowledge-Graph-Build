# QLaws Ontology Multi-Tenant - Complete Setup & Usage Guide

Complete step-by-step guide to download, setup, and run the full pipeline: Document Ingestion → Graph Building → Decision Atom Extraction → Draft Generation → Neo4j Visualization

---

## 📋 Table of Contents

1. [Prerequisites](#prerequisites)
2. [Download & Clone](#download--clone)
3. [Complete Setup](#complete-setup)
4. [Pipeline Flow Overview](#pipeline-flow-overview)
5. [Running & Testing](#running--testing)
6. [API Usage](#api-usage)
7. [Neo4j Visualization](#neo4j-visualization)
8. [Project Structure](#project-structure)
9. [Troubleshooting](#troubleshooting)

---

## 📋 Prerequisites

Before starting, ensure you have:

- **Python 3.8+** (Python 3.10+ recommended)
- **Docker Desktop** (for Neo4j and PostgreSQL)
- **OpenAI API Key** (for LLM services)
- **Git** (for cloning the repository)
- **8GB+ RAM** (recommended for smooth operation)
- **10GB+ free disk space**

---

## 📥 Download & Clone

### Option 1: Clone from GitHub (Recommended)

```bash
# Clone the repository
git clone https://github.com/Qlaws-Tech/Ontology_schema_complete.git

# Navigate to the branch
cd Ontology_schema_complete
git checkout ontology_multi_tenant

# Navigate to the workspace
cd ontology_multi_tenant
```

### Option 2: Download ZIP

1. Go to: https://github.com/Qlaws-Tech/Ontology_schema_complete/tree/ontology_multi_tenant
2. Click "Code" → "Download ZIP"
3. Extract the ZIP file
4. Navigate to `Ontology_schema_complete-ontology_multi_tenant/ontology_multi_tenant`

---

## 🚀 Complete Setup

### Step 1: Start Infrastructure Services

#### 1.1 Start Neo4j (Graph Database)

```bash
# Navigate to Neo4j directory
cd qlaws-graph

# Start Neo4j container
docker compose up -d

# Verify it's running
docker ps | grep neo4j
```

**Verify Neo4j is accessible:**
- Browser UI: http://localhost:7474
- Username: `neo4j`
- Password: `legaltech123`
- Bolt URI: `bolt://localhost:7687`

**First-time setup:**
1. Open http://localhost:7474 in your browser
2. Login with username: `neo4j` and password: `legaltech123`
3. You'll be prompted to change the password (optional - you can keep `legaltech123` for development)

#### 1.2 Start PostgreSQL & Redis (Multi-Tenant Services - Optional)

```bash
# Navigate to multi-tenant directory
cd ../qlaws-mulit-tenant_v2

# Start PostgreSQL and Redis containers
docker compose up -d

# Verify services are running
docker ps | grep -E "postgres|redis"
```

**Verify services:**
- PostgreSQL: `localhost:5432`
- Redis: `localhost:6379`
- PgAdmin: http://localhost:5050 (admin@example.com / adminpassword)

**Note:** PostgreSQL and Redis are optional for basic pipeline testing. They're required only for multi-tenant features and API authentication.

---

### Step 2: Setup Python Environment

#### 2.1 Navigate to Main Directory

```bash
# From the root ontology_multi_tenant directory
cd ..
# You should now be in: ontology_multi_tenant/
```

#### 2.2 Create Virtual Environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Linux/Mac
python3 -m venv venv
source venv/bin/activate
```

**Verify activation:**
- Your terminal prompt should show `(venv)` at the beginning

#### 2.3 Install Dependencies

```bash
# Install all required packages
pip install --upgrade pip
pip install -r requirements.txt
```

**Installation time:** ~5-10 minutes depending on your internet speed

**Important:** If you encounter errors:
- On Windows: You may need Visual C++ Build Tools for some packages
- On Linux: Install system dependencies: `sudo apt-get install python3-dev build-essential`

#### 2.4 Install Additional Dependencies (if needed)

```bash
# Install spaCy language model (for advanced NLP)
python -m spacy download en_core_web_lg
```

---

### Step 3: Configure Environment

#### 3.1 Create Environment File

```bash
# Copy the example environment file
cp env.example .env

# Windows (if cp doesn't work)
copy env.example .env
```

#### 3.2 Edit .env File

Open `.env` file in a text editor and configure the following **minimum required variables**:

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
# OPTIONAL: LLM Configuration (defaults shown)
# ============================================================================
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_TEMPERATURE=0.3
LLM_MAX_TOKENS=2000

# ============================================================================
# OPTIONAL: Performance Configuration
# ============================================================================
PARALLEL_EXTRACTION=true
EXTRACTION_MAX_WORKERS=5
FAST_MODE=false
```

**Where to get OpenAI API Key:**
1. Go to https://platform.openai.com/api-keys
2. Sign in or create an account
3. Click "Create new secret key"
4. Copy the key and paste it in `.env` file

---

### Step 4: Verify Setup

#### 4.1 Test Neo4j Connection

```bash
# From the root directory (ontology_multi_tenant/)
python -c "from contexual_intelligence.services.ontology.neo4j_client import Neo4jClient; client = Neo4jClient(); print('✅ Connected!' if client.connect() else '❌ Failed')"
```

**Expected output:** `✅ Connected!`

#### 4.2 Initialize Neo4j Schema (Auto-initialized on first connection)

The schema will be automatically initialized when you first run the pipeline. If you want to initialize it manually:

```bash
python -c "from contexual_intelligence.services.ontology.neo4j_client import Neo4jClient; Neo4jClient().initialize_schema(); print('✅ Schema initialized')"
```

---

## 🔄 Pipeline Flow Overview

The complete pipeline consists of **4 main stages**:

### Stage 1: Document Ingestion
- **Input:** PDF document (LOI, SPA, or any legal document)
- **Process:**
  - PDF parsing (text extraction)
  - OCR processing (for scanned/image-based PDFs)
  - Text cleaning and normalization
  - Document classification (LOI, SPA, etc.)
- **Output:** Structured `Document` object with content and metadata

### Stage 2: Graph Building & Decision Atom Extraction
- **Process:**
  - Clause segmentation (split document into clauses)
  - Decision Atom extraction (LLM-powered extraction of deal facts)
  - Node extraction (Parties, Terms, Concepts, Obligations)
  - Relationship inference (connections between nodes)
  - Graph construction in Neo4j
- **Output:** 
  - Neo4j graph with nodes and relationships
  - Decision Atoms (structured deal facts: amounts, percentages, dates, etc.)

### Stage 3: Draft Generation (Optional)
- **Process:**
  - Query Decision Atoms from graph
  - Generate clauses using ClauseAgent (RAG-based)
  - Apply templates and precedents
  - Generate complete document draft
- **Output:** Generated document (TXT/DOCX format)

### Stage 4: Graph Export (Optional)
- **Process:**
  - Export all nodes and edges to CSV
  - Include Decision Atoms, Clauses, and relationships
- **Output:** CSV file with complete graph data

---

## 🧪 Running & Testing

### Quick Start: Run Complete Pipeline

#### Option 1: Enhanced Pipeline Test (Recommended)

This is the **recommended way** to test the complete pipeline with detailed timing and performance metrics:

```bash
# Make sure you're in the root directory (ontology_multi_tenant/)
# Make sure your virtual environment is activated

# Run the enhanced pipeline test
python test_pipeline_with_otel_enhanced.py "test_docs/Zephyr - SPA.pdf"
```

**What this does:**
1. ✅ Ingests the PDF document
2. ✅ Extracts Decision Atoms
3. ✅ Builds Neo4j graph
4. ✅ Generates draft document
5. ✅ Exports graph to CSV
6. ✅ Shows detailed timing breakdown

**Output files:**
- Generated draft: `contexual_intelligence/output/generated_draft_Zephyr - SPA_[timestamp].txt`
- Graph CSV: `contexual_intelligence/output/ontology_graph_export_[timestamp].csv`
- Log file: `contexual_intelligence/output/test_pipeline_[timestamp].log`

#### Option 2: Basic Pipeline Test

For a simpler test without OpenTelemetry:

```bash
python test_any_document.py "test_docs/Zephyr - SPA.pdf"
```

**Usage:**
```bash
# Basic usage
python test_any_document.py <document_path>

# With custom matter ID
python test_any_document.py "test_docs/Zephyr - SPA.pdf" my_custom_matter_id
```

#### Option 3: Test with Your Own Document

```bash
# Place your PDF in a test_docs/ directory (create if it doesn't exist)
mkdir test_docs
# Copy your PDF to test_docs/
# Then run:
python test_any_document.py "test_docs/YourDocument.pdf"
```

---

### Understanding the Output

After running the pipeline, you'll see:

1. **Console Output:**
   - Document ingestion status
   - Graph building progress
   - Decision Atom extraction summary
   - Performance metrics (timing, memory usage)
   - Final summary with counts

2. **Generated Files:**
   - **Draft Document:** `contexual_intelligence/output/generated_draft_[DocumentName]_[timestamp].txt`
   - **Graph CSV:** `contexual_intelligence/output/ontology_graph_export_[timestamp].csv`
   - **Log File:** `contexual_intelligence/output/test_pipeline_[timestamp].log`

3. **Neo4j Graph:**
   - All data is stored in Neo4j
   - Access via Neo4j Browser: http://localhost:7474

---

## 🔌 API Usage

### Start the API Server

```bash
# From the root directory (ontology_multi_tenant/)
cd contexual_intelligence
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

**API will be available at:**
- **API Base:** http://localhost:8000
- **Interactive Docs:** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/health

### Key API Endpoints

#### 1. Create a Matter
```bash
curl -X POST "http://localhost:8000/matters" \
  -H "Content-Type: application/json" \
  -d '{
    "matter_id": "test_matter_001",
    "name": "Test Matter",
    "tenant_id": "default"
  }'
```

#### 2. Upload and Process Document
```bash
curl -X POST "http://localhost:8000/matters/test_matter_001/documents/upload" \
  -F "file=@test_docs/Zephyr - SPA.pdf" \
  -F "document_type=SPA"
```

#### 3. Get Decision Atoms (Deal Facts)
```bash
curl -X GET "http://localhost:8000/matters/test_matter_001/deal-facts"
```

#### 4. Generate Draft
```bash
curl -X POST "http://localhost:8000/matters/test_matter_001/draft/indemnity" \
  -H "Content-Type: application/json" \
  -d '{
    "target_document_type": "SPA",
    "source_document_id": "doc_123"
  }'
```

#### 5. Export Graph to CSV
```bash
# Use the export script
python export_graph_to_csv.py
```

---

## 📊 Neo4j Visualization

### Access Neo4j Browser

1. Open: http://localhost:7474
2. Login:
   - Username: `neo4j`
   - Password: `legaltech123`
3. Click "Connect"

### Essential Queries

#### View Complete Graph
```cypher
MATCH (n)
OPTIONAL MATCH (n)-[r]-(m)
RETURN n, r, m
LIMIT 100
```

#### View All Decision Atoms
```cypher
MATCH (da:DecisionAtom)
RETURN 
  da.name as Name,
  da.value as Value,
  da.value_type as Type,
  da.confidence_score as Confidence,
  da.clause_id as ClauseID
ORDER BY da.name
LIMIT 50
```

#### View Matter → Document → Clause → DecisionAtom Structure
```cypher
MATCH (m:Matter)-[:MATTER_HAS_DOCUMENT]->(d:Document)
      -[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
      -[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
RETURN m, d, c, da
LIMIT 50
```

#### Count Nodes by Type
```cypher
MATCH (n)
RETURN labels(n)[0] as NodeType, count(*) as Count
ORDER BY Count DESC
```

#### Count Relationships by Type
```cypher
MATCH ()-[r]->()
RETURN type(r) as RelationshipType, count(*) as Count
ORDER BY Count DESC
```

#### View Decision Atoms with Clause Context
```cypher
MATCH (c:Clause)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
RETURN 
  da.name as AtomName,
  da.value as Value,
  c.title as ClauseTitle,
  substring(c.content, 0, 200) as ClausePreview
LIMIT 20
```

---

## 📁 Project Structure

```
ontology_multi_tenant/
├── contexual_intelligence/          # Main application code
│   ├── api/                         # FastAPI REST API
│   │   ├── main.py                  # API endpoints
│   │   ├── auth.py                  # Authentication middleware
│   │   └── middleware.py            # CORS and tenant middleware
│   │
│   ├── config/                      # Configuration
│   │   ├── settings.py              # Environment settings
│   │   ├── schemas.py               # Pydantic models
│   │   ├── ontology_schema.py       # Graph schema definitions
│   │   └── document_type_repository.py
│   │
│   ├── services/                    # Core services
│   │   ├── ingestion/               # Document ingestion
│   │   │   ├── document_ingestion_service.py
│   │   │   └── clause_segmentation.py
│   │   │
│   │   ├── extraction/              # Data extraction
│   │   │   ├── decision_atom_extractor.py
│   │   │   ├── legal_concept_extractor.py
│   │   │   ├── critical_node_extractor.py
│   │   │   └── template_extractor.py
│   │   │
│   │   ├── ontology/                # Graph operations
│   │   │   ├── graph_builder.py     # Main graph builder
│   │   │   ├── neo4j_client.py      # Neo4j connection
│   │   │   ├── ontology_service.py  # Graph queries
│   │   │   └── node_promotion_service.py
│   │   │
│   │   ├── generation/              # LLM services
│   │   │   ├── llm_service.py       # OpenAI/Anthropic wrapper
│   │   │   └── embedding_service.py # Vector embeddings
│   │   │
│   │   ├── drafting/                # Draft generation
│   │   │   ├── draft_generator.py
│   │   │   ├── clause_agent.py      # RAG-based clause generation
│   │   │   └── ripple_change_service.py
│   │   │
│   │   └── pipeline/                # Pipeline orchestration
│   │       ├── async_pipeline.py
│   │       └── job_service.py
│   │
│   ├── output/                      # Generated outputs
│   │   ├── generated_draft_*.txt    # Draft documents
│   │   └── ontology_graph_export_*.csv  # Graph exports
│   │
│   └── opentelemetry_config.py      # Observability setup
│
├── qlaws-graph/                     # Neo4j Docker setup
│   └── docker-compose.yml
│
├── qlaws-mulit-tenant_v2/           # Multi-tenant backend (optional)
│   └── docker-compose.yml
│
├── test_any_document.py             # Main test script
├── test_pipeline_with_otel_enhanced.py  # Enhanced test with metrics
├── export_graph_to_csv.py           # Graph export utility
├── requirements.txt                  # Python dependencies
├── env.example                      # Environment template
├── README.md                        # This file
└── ONTOLOGY_GRAPH_TECHNICAL_SCHEMA.md  # Technical schema documentation
```

---

## 🔍 Troubleshooting

### Common Issues

#### 1. Neo4j Connection Failed

**Symptoms:** `Failed to connect to Neo4j` or connection timeout

**Solutions:**
```bash
# Check if Neo4j container is running
docker ps | grep neo4j

# If not running, start it
cd qlaws-graph
docker compose up -d

# Check Neo4j logs
docker compose logs neo4j

# Restart Neo4j
docker compose restart
```

#### 2. Missing OpenAI API Key

**Symptoms:** `Invalid API key` or `Authentication failed`

**Solutions:**
```bash
# Verify .env file exists
ls -la .env

# Check if API key is set
grep OPENAI_API_KEY .env

# Add/update API key in .env file
# OPENAI_API_KEY=sk-your-actual-key-here
```

#### 3. Port Already in Use

**Symptoms:** `Address already in use` or connection refused

**Solutions:**
```bash
# Check what's using the port
# Windows
netstat -ano | findstr :7474
netstat -ano | findstr :7687

# Linux/Mac
lsof -i :7474
lsof -i :7687

# Stop conflicting service or change port in docker-compose.yml
```

#### 4. Module Not Found Errors

**Symptoms:** `ModuleNotFoundError: No module named 'xxx'`

**Solutions:**
```bash
# Ensure virtual environment is activated
# Windows: venv\Scripts\activate
# Linux/Mac: source venv/bin/activate

# Reinstall dependencies
pip install -r requirements.txt --force-reinstall

# Check Python version
python --version  # Should be 3.8+
```

#### 5. PDF Parsing Errors

**Symptoms:** `Failed to parse PDF` or empty content

**Solutions:**
- Ensure PDF is not corrupted
- For scanned PDFs, OCR will be automatically enabled
- Check if PDF is password-protected (not supported)
- Try a different PDF to verify the issue

#### 6. Out of Memory Errors

**Symptoms:** `MemoryError` or process killed

**Solutions:**
- Reduce `EXTRACTION_MAX_WORKERS` in `.env` (default: 5, try 2-3)
- Enable `FAST_MODE=true` in `.env`
- Process smaller documents
- Close other applications to free memory

#### 7. Slow Performance

**Symptoms:** Pipeline takes >5 minutes

**Solutions:**
```env
# In .env file, enable optimizations:
PARALLEL_EXTRACTION=true
EXTRACTION_MAX_WORKERS=5
FAST_MODE=true  # Skip some optional enhancements
```

---

## 📝 Quick Test Checklist

Before running the pipeline, verify:

- [ ] Docker Desktop is running
- [ ] Neo4j container is running (`docker ps | grep neo4j`)
- [ ] Neo4j Browser accessible (http://localhost:7474)
- [ ] Python virtual environment is activated
- [ ] All dependencies installed (`pip list` shows required packages)
- [ ] `.env` file exists and contains `OPENAI_API_KEY`
- [ ] Neo4j connection test passes
- [ ] Test PDF file exists in `test_docs/` directory

---

## 🎓 Complete Example Workflow

Here's a complete walkthrough from start to finish:

### 1. Initial Setup (One-time)

```bash
# Clone repository
git clone https://github.com/Qlaws-Tech/Ontology_schema_complete.git
cd Ontology_schema_complete
git checkout ontology_multi_tenant
cd ontology_multi_tenant

# Start Neo4j
cd qlaws-graph
docker compose up -d
cd ..

# Setup Python environment
python -m venv venv
# Windows: venv\Scripts\activate
# Linux/Mac: source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp env.example .env
# Edit .env and add your OPENAI_API_KEY
```

### 2. Run Pipeline Test

```bash
# Make sure you're in ontology_multi_tenant/ directory
# Make sure venv is activated

# Run the enhanced pipeline test
python test_pipeline_with_otel_enhanced.py "test_docs/Zephyr - SPA.pdf"
```

### 3. View Results

1. **Check Console Output:**
   - Look for "✅ Pipeline test completed successfully!"
   - Note the timing breakdown
   - Check Decision Atom counts

2. **Check Generated Files:**
   ```bash
   ls -la contexual_intelligence/output/
   ```

3. **View Graph in Neo4j:**
   - Open http://localhost:7474
   - Run visualization queries (see Neo4j Visualization section)

4. **Export Graph:**
   ```bash
   python export_graph_to_csv.py
   ```

---

## 📚 Additional Resources

- **API Documentation:** http://localhost:8000/docs (when API server is running)
- **Neo4j Browser:** http://localhost:7474
- **Technical Schema:** See `ONTOLOGY_GRAPH_TECHNICAL_SCHEMA.md`
- **GitHub Repository:** https://github.com/Qlaws-Tech/Ontology_schema_complete/tree/ontology_multi_tenant

---

## 🆘 Getting Help

If you encounter issues:

1. **Check the logs:**
   - Pipeline logs: `contexual_intelligence/output/test_pipeline_*.log`
   - Neo4j logs: `docker compose logs neo4j` (from qlaws-graph directory)

2. **Verify setup:**
   - Run through the Quick Test Checklist above
   - Ensure all prerequisites are met

3. **Common solutions:**
   - Restart Docker containers
   - Reinstall Python dependencies
   - Check `.env` file configuration
   - Verify OpenAI API key is valid and has credits

---

## ✅ Success Indicators

You'll know everything is working correctly when:

- ✅ Pipeline completes without errors
- ✅ Console shows "Pipeline test completed successfully!"
- ✅ Decision Atoms are extracted (check the count in output)
- ✅ Neo4j graph contains nodes and relationships
- ✅ Generated draft file is created in `output/` directory
- ✅ CSV export file is created
- ✅ You can query the graph in Neo4j Browser

---

**Happy Testing! 🚀**
