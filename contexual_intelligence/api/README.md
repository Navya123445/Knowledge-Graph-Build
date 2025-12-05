# QLaws API Documentation

FastAPI REST API for QLaws Contextual Intelligence system.

## Quick Start

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Run the API Server

```bash
# From project root
python api/main.py

# Or using uvicorn directly
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

The API will be available at: `http://localhost:8000`

### API Documentation

Once the server is running, visit:
- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`

## Endpoints

### Health Check

```http
GET /health
```

Returns API health status.

### Matter Management

#### Create Matter

```http
POST /matters
Content-Type: application/json

{
  "matter_id": "matter_001",
  "tenant_id": "default",
  "name": "Acme Corp Acquisition",
  "client_id": "client_001"
}
```

#### Get Matter

```http
GET /matters/{matter_id}
```

### Document Management

#### Upload Document

```http
POST /matters/{matter_id}/documents
Content-Type: multipart/form-data

file: [PDF file]
```

This endpoint:
1. Ingests the document (extracts text, classifies)
2. Builds the graph (extracts clauses, Decision Atoms)
3. Returns document information

#### List Documents

```http
GET /matters/{matter_id}/documents
```

### Deal Facts (Decision Atoms)

#### Get Deal Facts

```http
GET /matters/{matter_id}/deal_facts
```

Returns all Decision Atoms for a matter.

#### Update Decision Atom

```http
PATCH /decision_atoms/{atom_id}
Content-Type: application/json

{
  "value": 15.0,
  "value_type": "float"
}
```

### Draft Generation

#### Generate Indemnity Draft

```http
POST /matters/{matter_id}/draft/indemnity
Content-Type: application/json

{
  "source_document_id": "doc_123"
}
```

Returns:
- `draft_text`: Generated SPA indemnity section
- `decision_atoms_used`: List of Decision Atoms used
- `metadata`: Includes policy violations, precedents, trace_id

### Decision Trace

#### Get Clause Trace

```http
GET /clauses/{clause_id}/trace
```

Returns complete Decision Trace for a clause.

#### Get Matter Traces

```http
GET /matters/{matter_id}/traces
```

Returns all Decision Traces for a matter.

### Policy Evaluation

#### Evaluate Policies

```http
POST /policies/evaluate
Content-Type: application/json

[
  {
    "atom_id": "atom_001",
    "name": "cap_percent",
    "value": 20.0,
    "value_type": "float",
    "source_type": "LOI",
    "confidence": 0.95
  }
]
```

## Authentication

For prototype, API key authentication is optional. In production, use proper JWT/OAuth.

### Headers

- `X-API-Key`: API key (optional for prototype)
- `X-Tenant-ID`: Tenant identifier (defaults to "default")

## Testing

Run the test script:

```bash
# Start API server first
python api/main.py

# In another terminal
python test_api_endpoints.py
```

## Example Usage

### Complete Workflow

```python
import requests

BASE_URL = "http://localhost:8000"

# 1. Create matter
matter = requests.post(f"{BASE_URL}/matters", json={
    "matter_id": "test_001",
    "name": "Test Matter",
    "tenant_id": "default"
}).json()

# 2. Upload LOI
with open("test_docs/2.FCSTONE GROUP, INC.,.pdf", "rb") as f:
    doc = requests.post(
        f"{BASE_URL}/matters/test_001/documents",
        files={"file": f}
    ).json()

# 3. Get deal facts
deal_facts = requests.get(f"{BASE_URL}/matters/test_001/deal_facts").json()

# 4. Generate draft
draft = requests.post(
    f"{BASE_URL}/matters/test_001/draft/indemnity",
    json={"source_document_id": doc["document_id"]}
).json()

# 5. Get trace
trace = requests.get(f"{BASE_URL}/clauses/{clause_id}/trace").json()
```

## Error Handling

The API returns standard HTTP status codes:

- `200`: Success
- `400`: Bad Request (invalid input)
- `401`: Unauthorized (invalid API key)
- `404`: Not Found (resource doesn't exist)
- `500`: Internal Server Error

Error responses include:
```json
{
  "error": "Error type",
  "detail": "Detailed error message"
}
```

