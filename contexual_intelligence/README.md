# QLaws Contextual Intelligence

A FastAPI application for legal document processing and contextual intelligence.

## Quick Start

### Prerequisites

- Python 3.8+
- Neo4j database (local or cloud)
- OpenAI API key

### Setup

1. **Clone the repository:**
   ```bash
   git clone <repository-url>
   cd contexual_intelligence
   ```

2. **Create virtual environment:**
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # Linux/Mac:
   source venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment:**
   ```bash
   cp env.example .env
   # Edit .env with your API keys and database credentials
   ```

5. **Start Neo4j (if using local Docker):**
   ```bash
   # Navigate to qlaws-graph directory
   cd ../qlaws-graph
   docker-compose up -d
   ```

6. **Run the API server:**
   ```bash
   cd contexual_intelligence
   uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
   ```

7. **Access the API:**
   - API: http://localhost:8000
   - API Docs: http://localhost:8000/docs
   - Health Check: http://localhost:8000/health

## Required Environment Variables

Minimum required in `.env`:
- `OPENAI_API_KEY` - Your OpenAI API key
- `NEO4J_URI` - Neo4j connection URI (e.g., `bolt://localhost:7687`)
- `NEO4J_USER` - Neo4j username (default: `neo4j`)
- `NEO4J_PASSWORD` - Neo4j password

See `env.example` for all available configuration options.

## Testing

Test the connection:
```bash
python test_neo4j_connection.py
```

Run test suite:
```bash
python test_decision_atoms.py
```
