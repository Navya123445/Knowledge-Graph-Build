"""Generate a test JWT token for local development"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

try:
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
    
    print("=" * 60)
    print("Test JWT Token Generated")
    print("=" * 60)
    print(f"\nToken: {token}")
    print(f"\nUse in requests:")
    print(f'  Authorization: Bearer {token}')
    print(f"\nOr with curl:")
    print(f'  curl -H "Authorization: Bearer {token}" http://localhost:8000/...')
    print("=" * 60)
    
except ImportError:
    print("Error: python-jose not installed. Install with: pip install python-jose[cryptography]")
    sys.exit(1)
except Exception as e:
    print(f"Error generating token: {e}")
    sys.exit(1)

