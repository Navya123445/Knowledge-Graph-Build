"""
Authentication and authorization integration with qlaws-multi-tenant_v2.

This module provides authentication dependencies that integrate with
the qlaws-multi-tenant_v2 system for JWT-based auth and RBAC.
"""

import sys
from pathlib import Path
from typing import Optional, Dict, Any
from uuid import UUID
from fastapi import Depends, HTTPException, Request, status

# Add qlaws-multi-tenant_v2 to path
qlaws_multi_tenant_path = Path(__file__).parent.parent.parent / "qlaws-mulit-tenant_v2"
if str(qlaws_multi_tenant_path) not in sys.path:
    sys.path.insert(0, str(qlaws_multi_tenant_path))

try:
    from app.dependencies.auth_utils import get_current_token_payload
    from app.dependencies.database import get_tenant_db_connection
    from app.dependencies.permissions import require_permission
    from app.core.security import get_bearer_token, decode_token
    from app.core.config import settings as auth_settings
    
    # Use JWT settings from contextual_intelligence config (shared .env)
    from config.settings import JWT_SECRET_KEY, JWT_ALGORITHM
    # Override auth_settings to use shared config
    auth_settings.JWT_SECRET_KEY = JWT_SECRET_KEY
    auth_settings.JWT_ALGORITHM = JWT_ALGORITHM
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
    print(f"🔐 AUTH: get_authenticated_user called for {request.method} {request.url.path}")
    print(f"🔐 AUTH: X-Tenant-ID header: {request.headers.get('X-Tenant-ID', 'NOT SET')}")
    try:
        # Import here to avoid circular imports
        from config.settings import JWT_SECRET_KEY, JWT_ALGORITHM
        import os
        
        # Development mode: Allow requests without token if X-Tenant-ID header is present
        DEV_MODE = os.getenv("DEV_MODE", "true").lower() == "true"
        
        if token_payload is None:
            # Try to get from request state (set by middleware)
            if hasattr(request.state, "token_payload"):
                token_payload = request.state.token_payload
            else:
                # Check if Authorization header exists first (for dev mode)
                auth_header = request.headers.get("Authorization")
                
                # In dev mode, if no auth header, allow request with X-Tenant-ID
                if not auth_header and DEV_MODE:
                    print(f"🔐 AUTH: No Authorization header, using dev mode with X-Tenant-ID")
                    tenant_id = request.headers.get("X-Tenant-ID", "default")
                    print(f"🔐 AUTH: Returning dev user with tenant_id: {tenant_id}")
                    return {
                        "user_id": UUID("00000000-0000-0000-0000-000000000001"),
                        "tenant_id": tenant_id,
                        "permissions": ["*"],  # All permissions in dev mode
                        "email": "dev@example.com",
                        "token_payload": {"sub": "dev-user", "tid": tenant_id}
                    }
                
                # Extract from Authorization header and decode using shared JWT secret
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
                    # If it's an HTTPException about missing header and we're in dev mode
                    if "Missing Authorization" in str(http_error.detail) and DEV_MODE:
                        print(f"🔐 AUTH: Missing Authorization header, using dev mode")
                        tenant_id = request.headers.get("X-Tenant-ID", "default")
                        return {
                            "user_id": UUID("00000000-0000-0000-0000-000000000001"),
                            "tenant_id": tenant_id,
                            "permissions": ["*"],
                            "email": "dev@example.com",
                            "token_payload": {"sub": "dev-user", "tid": tenant_id}
                        }
                    raise
                except Exception as decode_error:
                    # In dev mode, allow requests without valid token
                    if DEV_MODE:
                        print(f"🔐 AUTH: Token decode error, using dev mode: {decode_error}")
                        tenant_id = request.headers.get("X-Tenant-ID", "default")
                        return {
                            "user_id": UUID("00000000-0000-0000-0000-000000000001"),
                            "tenant_id": tenant_id,
                            "permissions": ["*"],  # All permissions in dev mode
                            "email": "dev@example.com",
                            "token_payload": {"sub": "dev-user", "tid": tenant_id}
                        }
                    else:
                        raise HTTPException(
                            status_code=status.HTTP_401_UNAUTHORIZED,
                            detail=f"Invalid token: {str(decode_error)}"
                        )
        
        if not token_payload:
            # In dev mode, allow requests without token
            if DEV_MODE:
                tenant_id = request.headers.get("X-Tenant-ID", "default")
                return {
                    "user_id": UUID("00000000-0000-0000-0000-000000000001"),
                    "tenant_id": tenant_id,
                    "permissions": ["*"],
                    "email": "dev@example.com",
                    "token_payload": {"sub": "dev-user", "tid": tenant_id}
                }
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
                tenant_id = request.headers.get("X-Tenant-ID", "default")
                return {
                    "user_id": UUID("00000000-0000-0000-0000-000000000001"),
                    "tenant_id": tenant_id,
                    "permissions": ["*"],
                    "email": "dev@example.com",
                    "token_payload": {"sub": "dev-user", "tid": tenant_id}
                }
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
        raise
    except Exception as e:
        # In dev mode, allow requests even on errors
        import os
        DEV_MODE = os.getenv("DEV_MODE", "true").lower() == "true"
        if DEV_MODE:
            tenant_id = request.headers.get("X-Tenant-ID", "default")
            return {
                "user_id": UUID("00000000-0000-0000-0000-000000000001"),
                "tenant_id": tenant_id,
                "permissions": ["*"],
                "email": "dev@example.com",
                "token_payload": {"sub": "dev-user", "tid": tenant_id}
            }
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

