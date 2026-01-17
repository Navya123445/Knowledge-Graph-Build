"""
Authentication and authorization integration with qlaws-multi-tenant_v2.

This module provides authentication dependencies that integrate with
the qlaws-multi-tenant_v2 system for JWT-based auth and RBAC.
"""

import sys
from pathlib import Path
from typing import Optional, Dict, Any, Set
from uuid import UUID
from fastapi import Depends, HTTPException, Request, status

# Add qlaws-multi-tenant_v2 to path
qlaws_multi_tenant_path = Path(__file__).parent.parent.parent / "qlaws-mulit-tenant_v2"
if str(qlaws_multi_tenant_path) not in sys.path:
    sys.path.insert(0, str(qlaws_multi_tenant_path))

import os
DEV_MODE = os.getenv("DEV_MODE", "true").lower() == "true"

try:
    from app.dependencies.auth_utils import get_current_token_payload
    from app.dependencies.database import get_tenant_db_connection
    from app.core.security import get_bearer_token, decode_token
    from app.core.config import settings as auth_settings
    
    # Use JWT settings from contextual_intelligence config (shared .env)
    from config.settings import JWT_SECRET_KEY, JWT_ALGORITHM
    # Override auth_settings to use shared config
    auth_settings.JWT_SECRET_KEY = JWT_SECRET_KEY
    auth_settings.JWT_ALGORITHM = JWT_ALGORITHM
    
    # SIMPLIFIED APPROACH: In dev mode, create a simple require_permission that always allows
    if DEV_MODE:
        print(f"[AUTH] DEV MODE ENABLED - Using simplified auth (no token required)")
        
        def require_permission(perm: str):
            """Dev mode: Always allow, no auth check - NO dependencies to avoid token extraction"""
            async def _check(request: Request) -> bool:
                print(f"[AUTH] Dev mode - require_permission({perm}) allowing request for {request.method} {request.url.path}")
                return True
            return _check
    else:
        # Production mode: Use real require_permission
        from app.dependencies.permissions import require_permission
    
except ImportError as e:
    # Fallback for development when qlaws-multi-tenant_v2 not available
    print(f"Warning: Could not import qlaws-multi-tenant_v2 modules: {e}")
    print("Using fallback authentication (development mode)")
    
    # Fallback implementations
    async def get_current_token_payload(request: Request) -> dict:
        """Fallback: Return default payload for development"""
        return {
            "sub": "dev-user-id",
            "tid": "default",
            "permissions": ["*"],
            "email": "dev@example.com"
        }
    
    async def get_tenant_db_connection():
        """Fallback: Yield None for development"""
        yield None
    
    def require_permission(perm: str):
        """Fallback: Always allow in development"""
        async def _check():
            return True
        return _check


async def get_authenticated_user(
    request: Request,
    token_payload: Optional[dict] = None
) -> Dict[str, Any]:
    """
    Extract authenticated user and tenant from JWT.
    
    Uses JWT_SECRET_KEY from config.settings (shared with qlaws-multi-tenant_v2 .env).
    
    Development mode: If no token is provided, allows requests using X-Tenant-ID header.
    
    Returns:
        {
            "user_id": UUID,
            "tenant_id": str,
            "permissions": List[str],
            "email": str
        }
    """
    print(f"[AUTH] get_authenticated_user called for {request.method} {request.url.path}")
    print(f"[AUTH] X-Tenant-ID header: {request.headers.get('X-Tenant-ID', 'NOT SET')}")
    
    # Import here to avoid circular imports
    from config.settings import JWT_SECRET_KEY, JWT_ALGORITHM
    import os
    
    # Check DEV_MODE at the start - this is the source of truth
    DEV_MODE = os.getenv("DEV_MODE", "true").lower() == "true"
    
    # Helper function to return dev user
    def _get_dev_user() -> Dict[str, Any]:
        tenant_id = request.headers.get("X-Tenant-ID", "default")
        print(f"[AUTH] Returning dev user with tenant_id: {tenant_id}")
        return {
            "user_id": UUID("00000000-0000-0000-0000-000000000001"),
            "tenant_id": tenant_id,
            "permissions": ["*"],  # All permissions in dev mode
            "email": "dev@example.com",
            "token_payload": {"sub": "dev-user", "tid": tenant_id}
        }
    
    try:
        if token_payload is None:
            # Try to get from request state (set by middleware)
            if hasattr(request.state, "token_payload"):
                token_payload = request.state.token_payload
            else:
                # Check if Authorization header exists FIRST - before any token extraction
                auth_header = request.headers.get("Authorization") or request.headers.get("authorization")
                
                # CRITICAL: In dev mode, if no auth header, return dev user immediately
                # This prevents calling get_bearer_token which would raise an exception
                if not auth_header:
                    if DEV_MODE:
                        print(f"[AUTH] No Authorization header, using dev mode with X-Tenant-ID")
                        return _get_dev_user()
                    else:
                        # Production mode: require Authorization header
                        raise HTTPException(
                            status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Missing Authorization header"
                        )
                
                # Only try to extract token if Authorization header exists
                try:
                    token = get_bearer_token(request)
                    # Use shared JWT secret from config
                    from jose import jwt as jose_jwt
                    token_payload = jose_jwt.decode(
                        token,
                        JWT_SECRET_KEY,
                        algorithms=[JWT_ALGORITHM]
                    )
                except HTTPException as http_error:
                    # If it's an HTTPException and we're in dev mode, fall back to dev user
                    if DEV_MODE:
                        print(f"[AUTH] HTTPException in token extraction, using dev mode: {http_error.detail}")
                        return _get_dev_user()
                    raise
                except Exception as decode_error:
                    # In dev mode, allow requests without valid token
                    if DEV_MODE:
                        print(f"[AUTH] Token decode error, using dev mode: {decode_error}")
                        return _get_dev_user()
                    else:
                        raise HTTPException(
                            status_code=status.HTTP_401_UNAUTHORIZED,
                            detail=f"Invalid token: {str(decode_error)}"
                        )
        
        if not token_payload:
            # In dev mode, allow requests without token
            if DEV_MODE:
                return _get_dev_user()
            else:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or missing authentication token"
                )
        
        user_id_str = token_payload.get("sub")
        tenant_id_str = token_payload.get("tid")
        
        if not user_id_str or not tenant_id_str:
            # In dev mode, use defaults
            if DEV_MODE:
                return _get_dev_user()
            else:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token missing required claims (sub, tid)"
                )
        
        return {
            "user_id": UUID(user_id_str) if isinstance(user_id_str, str) else user_id_str,
            "tenant_id": str(tenant_id_str),
            "permissions": token_payload.get("permissions", []),
            "email": token_payload.get("email", ""),
            "token_payload": token_payload
        }
    except HTTPException:
        # Re-raise HTTPExceptions (they're expected)
        raise
    except Exception as e:
        # In dev mode, allow requests even on unexpected errors
        if DEV_MODE:
            print(f"[AUTH] Unexpected error in authentication, using dev mode: {str(e)}")
            return _get_dev_user()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication error: {str(e)}"
        )


async def get_optional_auth(
    request: Request
) -> Optional[Dict[str, Any]]:
    """
    Get authenticated user if available, otherwise return None.
    Useful for endpoints that work with or without auth.
    """
    try:
        return await get_authenticated_user(request)
    except HTTPException:
        return None

