"""
API Middleware

Authentication and request processing middleware.
"""

from fastapi import Request, HTTPException, Header
from typing import Optional
import logging
import os

logger = logging.getLogger(__name__)


async def verify_api_key(
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key")
) -> bool:
    """
    Verify API key from request header.
    
    For prototype: Simple check against environment variable.
    In production: Use proper JWT or OAuth.
    """
    api_key = os.getenv("API_KEY", "dev-key-123")
    
    if not x_api_key:
        # Allow requests without API key for prototype development
        logger.warning("Request without API key (allowed in prototype)")
        return True
    
    if x_api_key == api_key:
        return True
    
    raise HTTPException(status_code=401, detail="Invalid API key")


def extract_tenant_id(request: Request) -> str:
    """Extract tenant ID from request headers or default to 'default'"""
    tenant_id = request.headers.get("X-Tenant-ID", "default")
    return tenant_id

