# Local Setup Guide - Complete Reference

## Prompt A — Environment Variables

### Required Env Vars for Neo4j and LLM

**Location:** All env vars are loaded in `config/settings.py` using `load_dotenv()` (line 5).

### Neo4j Configuration
```bash
NEO4J_URI=bolt://localhost:7687                    # Neo4j connection URI
NEO4J_USER=neo4j                                     # Username (default: neo4j)
NEO4J_PASSWORD=legaltech123                         # Password (matches docker-compose)
NEO4J_API_KEY=                                      # Optional: for cloud Neo4j (format: "username:password")
NEO4J_DATABASE=neo4j                                # Database name (default: neo4j)
NEO4J_MAX_CONNECTION_POOL_SIZE=50                   # Connection pool size (default: 50)
```

**Note:** The client prioritizes `NEO4J_PASSWORD` for local development, then falls back to `NEO4J_API_KEY` if password is not set.

### LLM Configuration
```bash
# Required: At least one LLM provider key
OPENAI_API_KEY=sk-...                               # OpenAI API key (required if using OpenAI)
ANTHROPIC_API_KEY=sk-ant-...                        # Anthropic API key (required if using Anthropic)
COHERE_API_KEY=...                                  # Cohere API key (required if using Cohere)

# LLM Provider Settings
LLM_PROVIDER=openai                                 # Provider: openai, anthropic, or cohere
LLM_MODEL=gpt-4o-mini                               # Model name
LLM_TEMPERATURE=0.3                                 # Temperature (0.0-1.0)
LLM_MAX_TOKENS=2000                                 # Max tokens per response

# Optional: Provider-specific models
ANTHROPIC_MODEL=claude-3-opus-20240229
COHERE_MODEL=command
```

### Complete .env Template

Create `.env` in `contexual_intelligence/` directory:

```bash
# ============================================================================
# Neo4j Configuration
# ============================================================================
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=legaltech123
NEO4J_DATABASE=neo4j
NEO4J_MAX_CONNECTION_POOL_SIZE=50

# ============================================================================
# LLM Configuration
# ============================================================================
OPENAI_API_KEY=sk-your-openai-key-here
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_TEMPERATURE=0.3
LLM_MAX_TOKENS=2000

# Optional: Other LLM providers
# ANTHROPIC_API_KEY=sk-ant-your-key-here
# COHERE_API_KEY=your-cohere-key-here

# ============================================================================
# JWT / Auth (for multi-tenant integration)
# ============================================================================
JWT_SECRET_KEY=CHANGE_ME_SUPER_SECRET
JWT_ALGORITHM=HS256
```

---

## Prompt B — How to Run Server

### Exact Command

**From project root:**
```bash
cd /Users/alishalakha/Projects/QLaws/Ontology_schema_complete/contexual_intelligence
source ../venv/bin/activate
PYTHONPATH=. uvicorn api.main:app --reload --port 8000
```

**Or as one-liner:**
```bash
cd /Users/alishalakha/Projects/QLaws/Ontology_schema_complete/contexual_intelligence && source ../venv/bin/activate && PYTHONPATH=. uvicorn api.main:app --reload --port 8000
```

**Module path:** `api.main:app`  
**Default port:** `8000`  
**Host:** `0.0.0.0` (all interfaces) - can be specified with `--host 0.0.0.0`

**After starting:**
- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

---

## Prompt C — How to Find a Real matter_id

### Cypher Query to List 5 Matter IDs

```cypher
MATCH (m:Matter)
RETURN m.matter_id as matter_id, m.name as name, m.tenant_id as tenant_id
ORDER BY m.matter_id
LIMIT 5
```

### Where to Run It

**Option 1: Neo4j Browser UI**
1. Open `http://localhost:7474` in your browser
2. Login with:
   - Username: `neo4j`
   - Password: `legaltech123`
3. Paste the query above and click "Run"

**Option 2: Python Script**
```python
from services.ontology.neo4j_client import Neo4jClient

client = Neo4jClient()
client.connect()

query = """
MATCH (m:Matter)
RETURN m.matter_id as matter_id, m.name as name, m.tenant_id as tenant_id
ORDER BY m.matter_id
LIMIT 5
"""

results = client.query(query)
for record in results:
    print(f"Matter ID: {record['matter_id']}, Name: {record.get('name', 'N/A')}, Tenant: {record.get('tenant_id', 'N/A')}")

client.close()
```

**Option 3: cypher-shell (if installed)**
```bash
docker exec -it legal_graph_db cypher-shell -u neo4j -p legaltech123
# Then paste the query
```

---

## Prompt D — How to Call Endpoint with Auth

### Authentication System

The API uses `get_authenticated_user` and `require_permission` from `api/auth.py`.

### Development Mode (Fallback)

**If `qlaws-multi-tenant_v2` is not available**, the auth system automatically falls back to development mode:

```python
# From api/auth.py lines 36-44
async def get_current_token_payload(request: Request) -> dict:
    """Fallback: Return default payload for development"""
    return {
        "sub": "dev-user-id",
        "tid": "default",
        "permissions": ["*"],
        "email": "dev@example.com"
    }
```

**This means:** In development, you can call endpoints **without authentication** and they will work with default dev credentials.

### Production Mode (JWT Token)

**If `qlaws-multi-tenant_v2` is available**, you need a JWT token:

1. **Get a token** from the auth service (or create one manually):
```python
from jose import jwt
from config.settings import JWT_SECRET_KEY, JWT_ALGORITHM

token = jwt.encode(
    {
        "sub": "user-id-here",
        "tid": "tenant-id-here",
        "permissions": ["*"],  # or specific permissions like ["matter.read", "draft.generate"]
        "email": "user@example.com"
    },
    JWT_SECRET_KEY,
    algorithm=JWT_ALGORITHM
)
```

2. **Call endpoint with token:**
```bash
curl -X POST http://localhost:8000/matters/test_001/clauses/draft \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"clause_type": "indemnity"}'
```

### Test Token Script

Create a test token for local development:

```python
# test_token.py
from jose import jwt
from config.settings import JWT_SECRET_KEY, JWT_ALGORITHM

token = jwt.encode(
    {
        "sub": "test-user-123",
        "tid": "default",
        "permissions": ["*"],
        "email": "test@example.com"
    },
    JWT_SECRET_KEY,
    algorithm=JWT_ALGORITHM
)

print(f"Test Token: {token}")
print(f"\nUse in requests:")
print(f'Authorization: Bearer {token}')
```

**Run it:**
```bash
cd contexual_intelligence
source ../venv/bin/activate
python test_token.py
```

### Local User Seeding

There's no built-in user seeding path. The fallback auth (development mode) provides a default user automatically.

---

## Prompt E — If Neo4j Connection Fails

### Where Neo4j Client is Created

**File:** `services/ontology/neo4j_client.py`

**Key methods:**
- `__init__()` (lines 30-52): Loads config from `config.settings`
- `connect()` (lines 54-104): Establishes connection
- `test_connection()` (lines 112-132): Tests connectivity

### How to Log URI/User Without Secrets

**Add logging to `Neo4jClient.connect()` method:**

```python
# In services/ontology/neo4j_client.py, around line 64-88

def connect(self) -> bool:
    try:
        if not self.uri:
            logger.error("Cannot connect: NEO4J_URI not configured")
            return False
        
        # Log connection details (without password)
        logger.info(f"Attempting Neo4j connection:")
        logger.info(f"  URI: {self.uri}")
        logger.info(f"  Database: {self.database}")
        
        # Determine authentication method
        username = None
        password = None
        
        if NEO4J_PASSWORD and NEO4J_PASSWORD != "your-neo4j-api-key":
            username = NEO4J_USER
            password = NEO4J_PASSWORD
            logger.info(f"  Auth method: USER/PASSWORD (user: {username})")
        elif self.api_key and self.api_key != "your-neo4j-api-key" and self.api_key.strip():
            if ":" in self.api_key:
                username, password = self.api_key.split(":", 1)
            else:
                username = "neo4j"
                password = self.api_key
            logger.info(f"  Auth method: API_KEY (user: {username})")
        else:
            logger.error("Cannot connect: Neither NEO4J_API_KEY nor NEO4J_PASSWORD configured properly")
            return False
        
        # ... rest of connection code
```

### Quick Debug Script

Create `debug_neo4j_connection.py`:

```python
"""Debug Neo4j connection without printing secrets"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config.settings import (
    NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, 
    NEO4J_API_KEY, NEO4J_DATABASE
)
from services.ontology.neo4j_client import Neo4jClient
import logging

logging.basicConfig(level=logging.INFO)

print("=" * 60)
print("Neo4j Connection Debug")
print("=" * 60)
print(f"URI: {NEO4J_URI}")
print(f"Database: {NEO4J_DATABASE}")
print(f"User: {NEO4J_USER}")
print(f"Password set: {'Yes' if NEO4J_PASSWORD and NEO4J_PASSWORD != 'your-neo4j-api-key' else 'No'}")
print(f"API Key set: {'Yes' if NEO4J_API_KEY and NEO4J_API_KEY.strip() else 'No'}")
print("=" * 60)

client = Neo4jClient()
result = client.test_connection()

if result:
    print("✅ Connection successful!")
else:
    print("❌ Connection failed - check logs above")
    print("\nTroubleshooting:")
    print("1. Is Neo4j running? Check: docker ps | grep legal_graph_db")
    print("2. Are credentials correct? Check .env file")
    print("3. Is port 7687 accessible? Check: telnet localhost 7687")

client.close()
```

**Run it:**
```bash
cd contexual_intelligence
source ../venv/bin/activate
python debug_neo4j_connection.py
```

---

## Summary Checklist

- [ ] Create `.env` file with Neo4j and LLM credentials
- [ ] Start Neo4j: `cd qlaws-graph && docker compose up -d`
- [ ] Verify Neo4j connection: Run debug script or test in Python
- [ ] Start FastAPI server: `cd contexual_intelligence && PYTHONPATH=. uvicorn api.main:app --reload --port 8000`
- [ ] Get a matter_id: Run Cypher query in Neo4j Browser or Python
- [ ] Test endpoint: Use dev fallback auth (no token needed) or generate test JWT token

