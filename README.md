# QLaws Multi-Tenant System - Complete Setup & Testing Guide

## 🎯 Overview

This repository contains three integrated components:

1. **`qlaws-mulit-tenant`** - Multi-tenant authentication & authorization platform (JWT, RBAC, RLS)
2. **`contexual_intelligence`** - AI-powered document processing and draft generation engine
3. **`qlaws-graph`** - Graph database service for knowledge representation

Together, they form a complete multi-tenant legal tech platform for document analysis, deal fact extraction, and automated clause drafting.

---

## 📋 Prerequisites

Recommendation
Create a master .env.example in the root or update the README to clarify:
Start with contexual_intelligence/env.example as the master template
Copy it to both folders
Customize each .env file for its specific needs
Ensure JWT_SECRET_KEY matches between both
The contexual_intelligence/env.example file is the most complete and should be the reference for new users.


### Required Software

- **Docker Desktop** (for PostgreSQL, Redis, Neo4j)
- **Python 3.11+**
- **Git**
- **PostgreSQL 16+** (via Docker)
- **Redis** (via Docker)
- **Neo4j** (via Docker or standalone)

### Required API Keys

- **OpenAI API Key** (or Anthropic/Cohere for LLM)
- **Neo4j credentials** (if not using Docker)

---

## 🚀 Quick Start

### Step 1: Clone Repository

```bash
git clone https://github.com/Qlaws-Tech/Ontology_schema_complete.git
cd Ontology_schema_complete
git checkout ontology_multi_tenant
```

### Step 2: Start Infrastructure (Docker)

```bash
cd qlaws-mulit-tenant
docker-compose up -d
```

This starts:
- **PostgreSQL** (port 5432) - Multi-tenant database
- **Redis** (port 6379) - Cache layer
- **PgAdmin** (port 5050) - Database management UI
- **Redis Commander** (port 8091) - Redis management UI

**Wait 10-15 seconds** for PostgreSQL to fully initialize.

### Step 3: Setup Database Schema

```bash
# Apply database schema (first time only)
Get-Content qlaws_db_schema.sql | docker exec -i postgres_multi_tenant psql -U qlaws_app -d qlaws_db
```

**Note:** If you see "already exists" errors, the schema is already applied.

### Step 4: Configure Environment Variables

#### For `qlaws-mulit-tenant`:

```bash
cd qlaws-mulit-tenant
cp .env.example .env  # If .env.example exists
# Or create .env with:
```

```env
# Database
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=qlaws_db
DATABASE_USER=qlaws_app
DATABASE_PASSWORD=app_password

# JWT
JWT_SECRET_KEY=your-super-secret-key-change-this-in-production
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=30

# Redis
REDIS_URL=redis://localhost:6379/0
```

#### For `contexual_intelligence`:

```bash
cd contexual_intelligence
cp env.example .env
# Edit .env and add:
```

```env
# Copy JWT_SECRET_KEY from qlaws-mulit-tenant/.env (MUST MATCH!)
JWT_SECRET_KEY=your-super-secret-key-change-this-in-production

# Database (shared with qlaws-multi-tenant)
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=qlaws_db
DATABASE_USER=qlaws_app
DATABASE_PASSWORD=app_password

# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=legaltech123

# OpenAI (or other LLM)
OPENAI_API_KEY=your-openai-api-key
LLM_PROVIDER=openai
LLM_MODEL=gpt-4

# Redis (shared)
REDIS_URL=redis://localhost:6379/0
```

**⚠️ CRITICAL:** `JWT_SECRET_KEY` must be **identical** in both `.env` files!

### Step 5: Install Dependencies

#### Install qlaws-multi-tenant dependencies:

```bash
cd qlaws-mulit-tenant
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
```

#### Install contextual_intelligence dependencies:

```bash
cd contexual_intelligence
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
```

### Step 6: Start Neo4j (if not using Docker)

```bash
# Option 1: Using Docker
docker run -d \
  --name neo4j \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/legaltech123 \
  neo4j:latest

# Option 2: Download from https://neo4j.com/download/
# Start Neo4j Desktop or Community Edition
```

---

## 🏃 Running the System

### Terminal 1: Start QLaws Multi-Tenant API

```bash
cd qlaws-mulit-tenant
venv\Scripts\activate  # Activate virtual environment
uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

**API available at:** http://localhost:8001
**API Docs:** http://localhost:8001/docs

### Terminal 2: Start Contextual Intelligence API

```bash
cd contexual_intelligence
venv\Scripts\activate  # Activate virtual environment
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

**API available at:** http://localhost:8000
**API Docs:** http://localhost:8000/docs

---

## 🧪 End-to-End Testing

### Complete User Flow Test

#### Step 1: Create a Tenant (Firm)

```bash
curl -X POST http://localhost:8001/api/v1/tenants \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Acme Law Firm",
    "domain": "acme.example.com",
    "plan": "startup",
    "admin_email": "admin@acme.com",
    "admin_password": "SecurePass123!",
    "admin_name": "John Admin"
  }'
```

**Response:**
```json
{
  "tenant_id": "550e8400-e29b-41d4-a716-446655440000",
  "admin_email": "admin@acme.com",
  "admin_user_id": "660e8400-e29b-41d4-a716-446655440001",
  "message": "Tenant onboarded successfully"
}
```

**💾 Save the `tenant_id` for next steps!**

#### Step 2: Login to Get JWT Token

```bash
curl -X POST http://localhost:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "admin@acme.com",
    "password": "SecurePass123!",
    "tenant_id": "550e8400-e29b-41d4-a716-446655440000"
  }'
```

**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 900
}
```

**💾 Save the `access_token` - you'll need it for all subsequent API calls!**

#### Step 3: Create a Matter

```bash
curl -X POST http://localhost:8000/matters \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN_HERE" \
  -d '{
    "matter_id": "zephyr_acquisition_2024",
    "name": "Zephyr Technologies Acquisition",
    "client_id": "client_zephyr"
  }'
```

**Response:**
```json
{
  "matter_id": "zephyr_acquisition_2024",
  "name": "Zephyr Technologies Acquisition",
  "client_id": "client_zephyr",
  "status": "active",
  "tenant_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

#### Step 4: Upload a Document (LOI/SPA)

```bash
curl -X POST http://localhost:8000/matters/zephyr_acquisition_2024/documents \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN_HERE" \
  -F "file=@/path/to/your/loi.pdf"
```

**Response:**
```json
{
  "document_id": "doc_abc123",
  "title": "loi.pdf",
  "document_type": "LOI",
  "matter_id": "zephyr_acquisition_2024",
  "message": "Document ingested successfully. Extracted 25 Decision Atoms."
}
```

**What happens:**
- Document is parsed and text extracted
- Document type is classified (LOI/SPA)
- Graph is built in Neo4j:
  - Document node created
  - Clauses extracted and segmented
  - Decision Atoms (Deal Facts) extracted:
    - `cap_percent`: 10.0
    - `basket_type`: "deductible"
    - `survival_period_general`: 18
    - `escrow_percent`: 15.0
    - `governing_law`: "Delaware"
    - etc.

#### Step 5: View Deal Facts (Decision Atoms)

```bash
curl -X GET http://localhost:8000/matters/zephyr_acquisition_2024/deal_facts \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN_HERE"
```

**Response:**
```json
{
  "matter_id": "zephyr_acquisition_2024",
  "decision_atoms": [
    {
      "atom_id": "atom_001",
      "name": "cap_percent",
      "value": 10.0,
      "value_type": "float",
      "source_type": "LOI",
      "confidence": 0.95,
      "clause_id": "clause_123"
    },
    {
      "atom_id": "atom_002",
      "name": "basket_type",
      "value": "deductible",
      "value_type": "string",
      "source_type": "LOI",
      "confidence": 0.90
    }
    // ... more atoms
  ],
  "count": 25
}
```

#### Step 6: Generate Indemnity Draft

```bash
curl -X POST http://localhost:8000/matters/zephyr_acquisition_2024/draft/indemnity \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN_HERE" \
  -d '{
    "source_document_id": "doc_abc123"
  }'
```

**Response:**
```json
{
  "draft_text": "INDEMNIFICATION\n\n1.1 Subject to the terms and conditions...",
  "decision_atoms_used": [
    {"name": "cap_percent", "value": 10.0},
    {"name": "basket_type", "value": "deductible"}
  ],
  "metadata": {
    "generated_at": "2025-12-03T22:50:00Z",
    "generated_by": "user_id",
    "tenant_id": "550e8400-e29b-41d4-a716-446655440000",
    "policies_evaluated": 5,
    "precedents_used": 3,
    "policy_violations": []
  }
}
```

**What happens:**
- Retrieves Decision Atoms from the matter
- Evaluates against tenant-specific policies
- Finds precedent clauses from similar deals
- Generates indemnity section using LLM
- Logs complete provenance for explainability

#### Step 7: View Decision Trace (Explainability)

```bash
curl -X GET http://localhost:8000/clauses/clause_456/trace \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN_HERE"
```

**Response:**
```json
{
  "trace_id": "trace_789",
  "clause_id": "clause_456",
  "matter_id": "zephyr_acquisition_2024",
  "decision_atoms_used": [
    {"name": "cap_percent", "value": 10.0, "source": "LOI §3.2"}
  ],
  "policies_evaluated": [
    {"policy_id": "policy_001", "rule": "cap_percent <= 15%", "result": "compliant"}
  ],
  "precedents_referenced": [
    {"matter_id": "prior_deal_001", "similarity": 0.85}
  ],
  "generated_at": "2025-12-03T22:50:00Z",
  "generated_by": "user_id"
}
```

---

## 📝 Complete Test Script

Save this as `test_complete_flow.sh` (or `test_complete_flow.ps1` for PowerShell):

```bash
#!/bin/bash

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo "=========================================="
echo "QLaws Multi-Tenant End-to-End Test"
echo "=========================================="

# Step 1: Create Tenant
echo -e "\n${GREEN}Step 1: Creating tenant...${NC}"
TENANT_RESPONSE=$(curl -s -X POST http://localhost:8001/api/v1/tenants \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Test Firm",
    "domain": "test.example.com",
    "plan": "startup",
    "admin_email": "admin@test.com",
    "admin_password": "TestPass123!",
    "admin_name": "Test Admin"
  }')

TENANT_ID=$(echo $TENANT_RESPONSE | jq -r '.tenant_id')
if [ "$TENANT_ID" == "null" ] || [ -z "$TENANT_ID" ]; then
  echo -e "${RED}✗ Tenant creation failed${NC}"
  echo $TENANT_RESPONSE
  exit 1
fi
echo -e "${GREEN}✓ Tenant created: $TENANT_ID${NC}"

# Step 2: Login
echo -e "\n${GREEN}Step 2: Logging in...${NC}"
LOGIN_RESPONSE=$(curl -s -X POST http://localhost:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d "{
    \"email\": \"admin@test.com\",
    \"password\": \"TestPass123!\",
    \"tenant_id\": \"$TENANT_ID\"
  }")

TOKEN=$(echo $LOGIN_RESPONSE | jq -r '.access_token')
if [ "$TOKEN" == "null" ] || [ -z "$TOKEN" ]; then
  echo -e "${RED}✗ Login failed${NC}"
  echo $LOGIN_RESPONSE
  exit 1
fi
echo -e "${GREEN}✓ Login successful${NC}"
echo "Token: ${TOKEN:0:50}..."

# Step 3: Create Matter
echo -e "\n${GREEN}Step 3: Creating matter...${NC}"
MATTER_RESPONSE=$(curl -s -X POST http://localhost:8000/matters \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "matter_id": "test_matter_001",
    "name": "Test Matter"
  }')

MATTER_ID=$(echo $MATTER_RESPONSE | jq -r '.matter_id')
if [ "$MATTER_ID" == "null" ] || [ -z "$MATTER_ID" ]; then
  echo -e "${RED}✗ Matter creation failed${NC}"
  echo $MATTER_RESPONSE
  exit 1
fi
echo -e "${GREEN}✓ Matter created: $MATTER_ID${NC}"

# Step 4: Upload Document (if file exists)
if [ -f "contexual_intelligence/test_docs/LOI - Zephyr.pdf" ]; then
  echo -e "\n${GREEN}Step 4: Uploading document...${NC}"
  DOC_RESPONSE=$(curl -s -X POST http://localhost:8000/matters/$MATTER_ID/documents \
    -H "Authorization: Bearer $TOKEN" \
    -F "file=@contexual_intelligence/test_docs/LOI - Zephyr.pdf")
  
  DOC_ID=$(echo $DOC_RESPONSE | jq -r '.document_id')
  if [ "$DOC_ID" != "null" ] && [ ! -z "$DOC_ID" ]; then
    echo -e "${GREEN}✓ Document uploaded: $DOC_ID${NC}"
    
    # Step 5: Get Deal Facts
    echo -e "\n${GREEN}Step 5: Getting deal facts...${NC}"
    sleep 3  # Wait for processing
    DEAL_FACTS=$(curl -s -X GET http://localhost:8000/matters/$MATTER_ID/deal_facts \
      -H "Authorization: Bearer $TOKEN")
    
    ATOM_COUNT=$(echo $DEAL_FACTS | jq '.decision_atoms | length')
    echo -e "${GREEN}✓ Found $ATOM_COUNT Decision Atoms${NC}"
    
    # Step 6: Generate Draft
    echo -e "\n${GREEN}Step 6: Generating draft...${NC}"
    DRAFT_RESPONSE=$(curl -s -X POST http://localhost:8000/matters/$MATTER_ID/draft/indemnity \
      -H "Authorization: Bearer $TOKEN" \
      -H "Content-Type: application/json" \
      -d "{\"source_document_id\": \"$DOC_ID\"}")
    
    DRAFT_TEXT=$(echo $DRAFT_RESPONSE | jq -r '.draft_text')
    if [ "$DRAFT_TEXT" != "null" ] && [ ! -z "$DRAFT_TEXT" ]; then
      echo -e "${GREEN}✓ Draft generated (${#DRAFT_TEXT} characters)${NC}"
    else
      echo -e "${RED}✗ Draft generation failed${NC}"
    fi
  else
    echo -e "${RED}✗ Document upload failed${NC}"
  fi
else
  echo -e "\n${RED}⚠ Test document not found, skipping upload${NC}"
fi

echo -e "\n${GREEN}=========================================="
echo "Test Complete!"
echo "==========================================${NC}"
```

---

## 🔍 Verification & Health Checks

### Check Infrastructure

```bash
# Check Docker services
docker ps

# Check PostgreSQL
docker exec -it postgres_multi_tenant psql -U qlaws_app -d qlaws_db -c "SELECT version();"

# Check Redis
docker exec -it redis-cache redis-cli ping

# Check Neo4j
curl http://localhost:7474
```

### Check API Health

```bash
# QLaws Multi-Tenant
curl http://localhost:8001/health

# Contextual Intelligence
curl http://localhost:8000/health
```

### Check API Documentation

- **QLaws Multi-Tenant:** http://localhost:8001/docs
- **Contextual Intelligence:** http://localhost:8000/docs

---

## 🛠️ Troubleshooting

### Database Connection Failed

```bash
# Check if PostgreSQL is running
docker ps | grep postgres

# Check logs
docker logs postgres_multi_tenant

# Restart if needed
docker-compose restart postgres
```

### Redis Connection Failed

```bash
# Check if Redis is running
docker ps | grep redis

# Restart if needed
docker-compose restart redis-cache
```

### JWT Token Invalid

- Ensure `JWT_SECRET_KEY` is **identical** in both `.env` files
- Check token hasn't expired (default: 15 minutes)
- Use refresh token to get new access token:

```bash
curl -X POST http://localhost:8001/api/v1/auth/refresh?refresh_token=YOUR_REFRESH_TOKEN
```

### Neo4j Connection Failed

```bash
# Check if Neo4j is running
docker ps | grep neo4j

# Or check standalone Neo4j
curl http://localhost:7474

# Update connection string in .env if needed
```

### Port Already in Use

```bash
# Windows: Check what's using the port
netstat -ano | findstr :8001
netstat -ano | findstr :8000

# Kill process if needed (replace PID)
taskkill /PID <process_id> /F

# Linux/Mac: Check what's using the port
lsof -i :8001
lsof -i :8000
```

### Permission Denied Errors

- Ensure user has required permissions in their role
- Check tenant_id matches between JWT and request
- Verify matter belongs to user's tenant

---

## 📊 Access Points

| Service | URL | Description |
|---------|-----|-------------|
| **QLaws Multi-Tenant API** | http://localhost:8001 | Authentication & Authorization |
| **QLaws Multi-Tenant Docs** | http://localhost:8001/docs | Swagger UI |
| **Contextual Intelligence API** | http://localhost:8000 | Document Processing & Drafting |
| **Contextual Intelligence Docs** | http://localhost:8000/docs | Swagger UI |
| **PgAdmin** | http://localhost:5050 | Database Management |
| **Redis Commander** | http://localhost:8091 | Cache Management |
| **Neo4j Browser** | http://localhost:7474 | Graph Database Browser |

---

## 🔐 Security Notes

1. **JWT Secret:** Change `JWT_SECRET_KEY` in production (use strong random string)
2. **Database Passwords:** Use strong passwords in production
3. **API Keys:** Never commit `.env` files to git
4. **HTTPS:** Use HTTPS in production
5. **CORS:** Tighten CORS settings in production
6. **Rate Limiting:** Already configured in qlaws-multi-tenant

---

## 📚 Additional Documentation

- **Integration Summary:** `contexual_intelligence/INTEGRATION_SUMMARY.md`
- **Configuration Guide:** `contexual_intelligence/CONFIGURATION_GUIDE.md`
- **QLaws Multi-Tenant README:** `qlaws-mulit-tenant/README.md`
- **Test Results:** `qlaws-mulit-tenant/TEST_COMPLETE.md`

---

## 🎯 Next Steps

1. **Customize Policies:** Add tenant-specific policies in PostgreSQL
2. **Add More Users:** Create additional users via `/api/v1/users` endpoint
3. **Configure Roles:** Set up custom roles with specific permissions
4. **Upload More Documents:** Test with various LOI/SPA documents
5. **Review Decision Traces:** Explore explainability features

---

## ✅ Success Criteria

Your system is working correctly if:

- ✅ All Docker services are running
- ✅ Health checks return `200 OK`
- ✅ Tenant creation succeeds
- ✅ Login returns JWT token
- ✅ Matter creation succeeds
- ✅ Document upload extracts Decision Atoms
- ✅ Draft generation produces output
- ✅ Decision trace shows provenance

---

## 🆘 Support

For issues or questions:
1. Check logs: `docker logs <container_name>`
2. Review API documentation: http://localhost:8001/docs and http://localhost:8000/docs
3. Check integration documentation in `contexual_intelligence/INTEGRATION_SUMMARY.md`

---

