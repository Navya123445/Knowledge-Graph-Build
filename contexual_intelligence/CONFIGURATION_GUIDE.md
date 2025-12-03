# Configuration Guide - Shared Environment Variables

## Overview

The `contexual_intelligence` system now shares environment variables with `qlaws-multi-tenant` for seamless integration.

## Quick Setup

### Option 1: Use Same .env File (Recommended)

If both services run in the same environment, you can use the same `.env` file:

```bash
# From contextual_intelligence directory
cp ../qlaws-mulit-tenant/.env .env
```

### Option 2: Copy Required Variables

Copy these variables from `qlaws-multi-tenant/.env` to `contexual_intelligence/.env`:

```bash
# Database (shared with qlaws-multi-tenant)
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=qlaws
DATABASE_USER=postgres
DATABASE_PASSWORD=postgres

# JWT / Auth (MUST match exactly)
JWT_SECRET_KEY=your-secret-key-from-qlaws-multi-tenant
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=30

# Redis (shared)
REDIS_URL=redis://localhost:6379/0

# Existing contextual_intelligence variables (keep these)
OPENAI_API_KEY=your-openai-key
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=legaltech123
# ... (all other existing variables)
```

## Critical Variables

These **MUST** match between both services:

1. **`JWT_SECRET_KEY`** - Used to sign/verify JWT tokens
2. **`JWT_ALGORITHM`** - JWT algorithm (default: HS256)
3. **`DATABASE_*`** - PostgreSQL connection (if using shared database)

## Variable Mapping

The `config/settings.py` automatically maps qlaws-multi-tenant variables:

| qlaws-multi-tenant | contextual_intelligence | Notes |
|-------------------|------------------------|-------|
| `DATABASE_HOST` | `POSTGRES_HOST` | Auto-mapped |
| `DATABASE_PORT` | `POSTGRES_PORT` | Auto-mapped |
| `DATABASE_NAME` | `POSTGRES_DB` | Auto-mapped |
| `DATABASE_USER` | `POSTGRES_USER` | Auto-mapped |
| `DATABASE_PASSWORD` | `POSTGRES_PASSWORD` | Auto-mapped |
| `JWT_SECRET_KEY` | `JWT_SECRET_KEY` | Direct use |
| `REDIS_URL` | `REDIS_URL` | Direct use |

## Verification

After setting up, verify the configuration:

```python
from config.settings import JWT_SECRET_KEY, POSTGRES_HOST, POSTGRES_DB
print(f"JWT Secret: {JWT_SECRET_KEY[:10]}...")
print(f"Database: {POSTGRES_HOST}:{POSTGRES_DB}")
```

## Testing

1. Start qlaws-multi-tenant service
2. Login to get JWT token: `POST /api/v1/auth/login`
3. Use token in contextual_intelligence API: `Authorization: Bearer <token>`

Both services will use the same JWT secret for token validation.

