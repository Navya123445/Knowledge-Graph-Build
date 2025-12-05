# QLaws Ontology Multi-Tenant - Quick Start Guide

Complete step-by-step guide to run the full pipeline: Document Ingestion → Graph Building → Draft Generation → Neo4j Visualization

---

## 📋 Prerequisites

- **Python 3.8+**
- **Docker Desktop** (for Neo4j and PostgreSQL)
- **OpenAI API Key** (for LLM services)
- **Git** (optional)

---

## 🚀 Step 1: Start Infrastructure Services

### 1.1 Start Neo4j (Graph Database)

```bash
cd qlaws-graph
docker-compose up -d
```

**Verify Neo4j is running:**
- Browser UI: http://localhost:7474
- Username: `neo4j`
- Password: `legaltech123`
- Bolt URI: `bolt://localhost:7687`

### 1.2 Start PostgreSQL & Redis (Multi-Tenant Services)

```bash
cd qlaws-mulit-tenant
docker-compose up -d
```

**Verify services:**
- PostgreSQL: `localhost:5432`
- Redis: `localhost:6379`
- PgAdmin: http://localhost:5050 (admin@example.com / adminpassword)

---

## 🔧 Step 2: Setup Python Environment

### 2.1 Navigate to Main Directory

```bash
cd contexual_intelligence
```

### 2.2 Create Virtual Environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Linux/Mac
python3 -m venv venv
source venv/bin/activate
```

### 2.3 Install Dependencies

```bash
pip install -r requirements.txt
```

### 2.4 Configure Environment

```bash
# Copy example env file
cp env.example .env

# Edit .env file - Set these minimum required variables:
# OPENAI_API_KEY=your-openai-api-key-here
# NEO4J_URI=bolt://localhost:7687
# NEO4J_USER=neo4j
# NEO4J_PASSWORD=legaltech123
```

**Required `.env` variables:**
```env
OPENAI_API_KEY=sk-your-key-here
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=legaltech123
NEO4J_DATABASE=neo4j
```

---

## ✅ Step 3: Verify Connections

### 3.1 Test Neo4j Connection

```bash
python test_neo4j_connection.py
```

**Expected output:** `✅ Successfully connected to Neo4j`

### 3.2 Initialize Neo4j Schema

The schema will be auto-initialized on first connection, or run:

```python
python -c "from services.ontology.neo4j_client import Neo4jClient; Neo4jClient().initialize_schema()"
```

---

## 🎯 Step 4: Run Complete Pipeline Demo

### 4.1 Full Pipeline Test (Recommended)

This test runs the complete workflow: Ingestion → Extraction → Graph → Draft Generation

**Option A: End-to-End Test (Basic - Ingestion → Graph)**
```bash
python test_end_to_end.py
```

**Option B: Full Pipeline with Draft Generation**
```bash
python test_draft_generation.py
```

**Option C: Complete Zephyr System Test (Most Comprehensive)**
```bash
python test_zephyr_full_system.py
```

**Option D: Full Integration Test**
```bash
python test_full_integration.py
```

**What this does:**
1. ✅ Ingests LOI document
2. ✅ Extracts Decision Atoms
3. ✅ Builds Neo4j graph
4. ✅ Generates clauses using ClauseAgent
5. ✅ Generates SPA indemnity draft
6. ✅ Creates output document (DOCX/PDF)

**Output:**
- Generated document: `zephyr_spa_draft_YYYYMMDD_HHMMSS.docx`
- Test report: `loi_full_pipeline_test_report_YYYYMMDD_HHMMSS.json`
- Log file: `loi_full_pipeline_test_YYYYMMDD_HHMMSS.log`

### 4.2 Alternative: API-Based Demo

**Start the API server:**

```bash
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

**API will be available at:**
- API: http://localhost:8000
- API Docs: http://localhost:8000/docs
- Health: http://localhost:8000/health

**Then use the API endpoints:**
1. Upload document: `POST /matters/{matter_id}/documents/upload`
2. Generate draft: `POST /matters/{matter_id}/draft/indemnity`
3. Get Decision Atoms: `GET /matters/{matter_id}/deal-facts`

---

## 📊 Step 5: Visualize Neo4j Graph

### 5.1 Access Neo4j Browser

1. Open: http://localhost:7474
2. Login:
   - Username: `neo4j`
   - Password: `legaltech123`
3. Click "Connect"

### 5.2 Useful Visualization Queries

#### View All Matters
```cypher
MATCH (m:Matter)
RETURN m
LIMIT 10
```

#### View Matter with Documents and Clauses
```cypher
MATCH (m:Matter {matter_id: "your_matter_id"})
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
RETURN m, d, c
```

#### View Decision Atoms for a Matter
```cypher
MATCH (m:Matter {matter_id: "your_matter_id"})
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN m, d, c, a
```

#### View Complete Graph Structure
```cypher
MATCH (m:Matter)
OPTIONAL MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
OPTIONAL MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN m, d, c, a
LIMIT 50
```

#### Count Nodes by Type
```cypher
MATCH (n)
RETURN labels(n)[0] as NodeType, count(n) as Count
ORDER BY Count DESC
```

#### View Precedent Clauses
```cypher
MATCH (c:Clause)
WHERE c.clause_type IN ["indemnification", "indemnity", "limitations"]
RETURN c.clause_id, c.clause_type, c.title, c.content[0..200] as preview
LIMIT 10
```

#### View Decision Atoms with Values
```cypher
MATCH (a:DecisionAtom)
RETURN a.name, a.value, a.value_type, a.matter_id
ORDER BY a.name
LIMIT 20
```

---

## 🧪 Step 6: Test Individual Components

### 6.1 Test Document Ingestion

```bash
python test_ingestion.py
```

### 6.2 Test Draft Generation

```bash
python test_draft_generation.py
```

### 6.3 Test Clause Agent

```bash
python demo_clause_agent.py
```

### 6.4 Test Ripple Changes

```bash
# Via API
curl -X POST "http://localhost:8000/matters/{matter_id}/decision_atoms/update" \
  -H "Content-Type: application/json" \
  -d '{"atom_id": "atom_123", "new_value": 12.0, "auto_regenerate": true}'
```

---

## 📁 Project Structure

```
ontology_multi_tenant/
├── contexual_intelligence/    # Main pipeline & API
│   ├── api/                   # FastAPI endpoints
│   ├── services/              # Core services
│   │   ├── drafting/          # ClauseAgent, DraftGenerator, RippleChangeService
│   │   ├── extraction/        # Decision Atom extraction
│   │   ├── ontology/           # Neo4j graph operations
│   │   └── ingestion/          # Document ingestion
│   └── test_*.py              # Test scripts
│
├── qlaws-graph/               # Neo4j Docker setup
│   └── docker-compose.yml     # Neo4j container
│
└── qlaws-mulit-tenant/        # Multi-tenant backend
    └── docker-compose.yml     # PostgreSQL & Redis
```

---

## 🔍 Troubleshooting

### Neo4j Connection Failed
```bash
# Check if Neo4j is running
docker ps | grep neo4j

# Restart Neo4j
cd qlaws-graph
docker-compose restart
```

### Missing OpenAI API Key
```bash
# Add to .env file
echo "OPENAI_API_KEY=sk-your-key" >> .env
```

### Port Already in Use
```bash
# Change port in docker-compose.yml or stop conflicting service
# Neo4j: 7474, 7687
# PostgreSQL: 5432
# Redis: 6379
# API: 8000
```

### Schema Not Initialized
```python
from services.ontology.neo4j_client import Neo4jClient
client = Neo4jClient()
client.initialize_schema()
```

---

## 📝 Quick Test Checklist

- [ ] Neo4j running (http://localhost:7474)
- [ ] PostgreSQL running (docker ps shows postgres_multi_tenant)
- [ ] Python environment activated
- [ ] `.env` file configured with API keys
- [ ] Neo4j connection test passes
- [ ] Full pipeline test completes successfully
- [ ] Can query graph in Neo4j Browser

---

## 🎓 Example Workflow

1. **Start services:** Docker containers running
2. **Run pipeline:** `python test_loi_full_pipeline_with_clause_agent.py`
3. **Check output:** Generated DOCX file in project root
4. **View graph:** Open Neo4j Browser → Run visualization queries
5. **Test API:** Use http://localhost:8000/docs for interactive testing

---

## 📚 Additional Resources

- **API Documentation:** http://localhost:8000/docs (when API is running)
- **Neo4j Browser:** http://localhost:7474
- **Configuration Guide:** `contexual_intelligence/CONFIGURATION_GUIDE.md`
- **Gap Analysis:** `contexual_intelligence/GAP_ANALYSIS.md`
- **Ripple Changes:** `contexual_intelligence/RIPPLE_CHANGE_IMPLEMENTATION.md`

---

**Need Help?** Check the logs in the test output files or Neo4j logs in `qlaws-graph/logs/`
