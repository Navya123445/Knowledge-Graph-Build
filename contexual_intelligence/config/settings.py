import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file in root folder
# Get the root folder (parent of contexual_intelligence)
root_dir = Path(__file__).parent.parent.parent
env_file = root_dir / ".env"
if env_file.exists():
    load_dotenv(env_file, override=True)
else:
    # Fallback: try current directory
    load_dotenv()

# ============================================================================
# OAuth Scopes
# ============================================================================
GMAIL_SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
OUTLOOK_SCOPES = ['https://graph.microsoft.com/.default']

# ============================================================================
# API Keys and Credentials from .env
# ============================================================================
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
PINECONE_API_KEY = os.getenv('PINECONE_API_KEY')

# ============================================================================
# Outlook Configuration
# ============================================================================
OUTLOOK_CLIENT_ID = os.getenv('OUTLOOK_CLIENT_ID')
OUTLOOK_TENANT_ID = os.getenv('OUTLOOK_TENANT_ID')

# ============================================================================
# Gmail Configuration
# ============================================================================
GMAIL_CREDENTIALS_PATH = os.getenv('GMAIL_CREDENTIALS_PATH', 'credentials/credentials_gmail.json')

# ============================================================================
# Weaviate Configuration
# ============================================================================
WEAVIATE_URL = os.getenv('WEAVIATE_URL', 'http://localhost:8080')
WEAVIATE_API_KEY = os.getenv('WEAVIATE_API_KEY', '')  # Optional if anonymous access enabled
WEAVIATE_TIMEOUT = int(os.getenv('WEAVIATE_TIMEOUT', '30'))

# ============================================================================
# Neo4j Configuration
# ============================================================================
NEO4J_URI = os.getenv('NEO4J_URI', 'bolt://localhost:7687')
NEO4J_API_KEY = os.getenv('NEO4J_API_KEY', '')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD', 'legaltech123')
NEO4J_DATABASE = os.getenv('NEO4J_DATABASE', 'neo4j')
NEO4J_MAX_CONNECTION_POOL_SIZE = int(os.getenv('NEO4J_MAX_CONNECTION_POOL_SIZE', '50'))

# ============================================================================
# Postgres Configuration (Shared with qlaws-multi-tenant_v2)
# ============================================================================
# These should match qlaws-multi-tenant_v2 DATABASE_* variables
POSTGRES_HOST = os.getenv('DATABASE_HOST', os.getenv('POSTGRES_HOST', 'localhost'))
POSTGRES_PORT = int(os.getenv('DATABASE_PORT', os.getenv('POSTGRES_PORT', '5432')))
POSTGRES_DB = os.getenv('DATABASE_NAME', os.getenv('POSTGRES_DB', 'qlaws'))
POSTGRES_USER = os.getenv('DATABASE_USER', os.getenv('POSTGRES_USER', 'postgres'))
POSTGRES_PASSWORD = os.getenv('DATABASE_PASSWORD', os.getenv('POSTGRES_PASSWORD', 'postgres'))
POSTGRES_SSL_MODE = os.getenv('POSTGRES_SSL_MODE', 'prefer')

# ============================================================================
# LLM Provider Configuration
# ============================================================================
LLM_PROVIDER = os.getenv('LLM_PROVIDER', 'openai')  # openai, anthropic, cohere
LLM_MODEL = os.getenv('LLM_MODEL', 'gpt-4o-mini')
LLM_TEMPERATURE = float(os.getenv('LLM_TEMPERATURE', '0.3'))
LLM_MAX_TOKENS = int(os.getenv('LLM_MAX_TOKENS', '2000'))

# Anthropic Configuration
ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY', '')
ANTHROPIC_MODEL = os.getenv('ANTHROPIC_MODEL', 'claude-3-opus-20240229')

# Cohere Configuration (optional)
COHERE_API_KEY = os.getenv('COHERE_API_KEY', '')
COHERE_MODEL = os.getenv('COHERE_MODEL', 'command')

# ============================================================================
# Embedding Configuration
# ============================================================================
EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL', 'text-embedding-ada-002')
EMBEDDING_PROVIDER = os.getenv('EMBEDDING_PROVIDER', 'openai')  # openai, sentence-transformers
EMBEDDING_DIMENSION = int(os.getenv('EMBEDDING_DIMENSION', '1536'))  # OpenAI ada-002 dimension

# SentenceTransformers Configuration (if using)
SENTENCE_TRANSFORMERS_MODEL = os.getenv('SENTENCE_TRANSFORMERS_MODEL', 'all-MiniLM-L6-v2')

# ============================================================================
# Metadata Extraction Configuration
# ============================================================================
SPACY_MODEL = os.getenv('SPACY_MODEL', 'en_core_web_lg')
ENABLE_NER = os.getenv('ENABLE_NER', 'true').lower() == 'true'
ENABLE_CLAUSE_EXTRACTION = os.getenv('ENABLE_CLAUSE_EXTRACTION', 'true').lower() == 'true'
ENABLE_ENTITY_RECOGNITION = os.getenv('ENABLE_ENTITY_RECOGNITION', 'true').lower() == 'true'

# ============================================================================
# Document Chunking Configuration
# ============================================================================
CHUNK_SIZE = int(os.getenv('CHUNK_SIZE', '4000'))  # Tokens per chunk (optimized for long documents)
CHUNK_OVERLAP = int(os.getenv('CHUNK_OVERLAP', '800'))  # Overlap tokens between chunks (20% overlap)
CHUNK_STRATEGY = os.getenv('CHUNK_STRATEGY', 'token')  # token, sentence, paragraph

# ============================================================================
# RAG Configuration
# ============================================================================
RAG_TOP_K = int(os.getenv('RAG_TOP_K', '10'))  # Number of results to retrieve
RAG_HYBRID_ALPHA = float(os.getenv('RAG_HYBRID_ALPHA', '0.7'))  # 0.7 = 70% vector, 30% keyword
RAG_MIN_SCORE = float(os.getenv('RAG_MIN_SCORE', '0.5'))  # Minimum similarity score

# ============================================================================
# ContextSheet Configuration
# ============================================================================
CONTEXTSHEET_MAX_FACTS = int(os.getenv('CONTEXTSHEET_MAX_FACTS', '20'))
CONTEXTSHEET_MAX_RECOMMENDATIONS = int(os.getenv('CONTEXTSHEET_MAX_RECOMMENDATIONS', '10'))
CONTEXTSHEET_MAX_DATES = int(os.getenv('CONTEXTSHEET_MAX_DATES', '10'))

# ============================================================================
# DMS Integration Configuration (Optional)
# ============================================================================
# iManage Configuration
IMANAGE_URL = os.getenv('IMANAGE_URL', '')
IMANAGE_USERNAME = os.getenv('IMANAGE_USERNAME', '')
IMANAGE_PASSWORD = os.getenv('IMANAGE_PASSWORD', '')
IMANAGE_ENABLED = os.getenv('IMANAGE_ENABLED', 'false').lower() == 'true'

# NetDocuments Configuration
NETDOCS_API_KEY = os.getenv('NETDOCS_API_KEY', '')
NETDOCS_URL = os.getenv('NETDOCS_URL', '')
NETDOCS_ENABLED = os.getenv('NETDOCS_ENABLED', 'false').lower() == 'true'

# ============================================================================
# QLaws Multi-Tenant Integration Configuration
# ============================================================================
# JWT / Auth (must match qlaws-multi-tenant_v2 JWT_SECRET_KEY)
JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', 'CHANGE_ME_SUPER_SECRET')
JWT_ALGORITHM = os.getenv('JWT_ALGORITHM', 'HS256')
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv('ACCESS_TOKEN_EXPIRE_MINUTES', '15'))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv('REFRESH_TOKEN_EXPIRE_DAYS', '30'))

# Redis / Cache (shared with qlaws-multi-tenant_v2)
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')

# QLaws Multi-Tenant API URL (if running as separate service)
QLAWS_AUTH_URL = os.getenv('QLAWS_AUTH_URL', 'http://localhost:8001')

# ============================================================================
# Application Configuration
# ============================================================================
APP_ENV = os.getenv('APP_ENV', os.getenv('ENVIRONMENT', 'development'))  # development, staging, production
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
DEBUG = os.getenv('DEBUG', os.getenv('ENVIRONMENT', 'development') == 'development').lower() == 'true' if isinstance(os.getenv('DEBUG'), str) else os.getenv('DEBUG', False)

# ============================================================================
# Performance Configuration
# ============================================================================
BATCH_SIZE = int(os.getenv('BATCH_SIZE', '100'))  # Batch size for embeddings
MAX_WORKERS = int(os.getenv('MAX_WORKERS', '4'))  # Number of worker threads
REQUEST_TIMEOUT = int(os.getenv('REQUEST_TIMEOUT', '60'))  # Request timeout in seconds

# Performance Optimization Settings
PARALLEL_EXTRACTION = os.getenv('PARALLEL_EXTRACTION', 'true').lower() == 'true'  # Enable parallel Decision Atom extraction
EXTRACTION_MAX_WORKERS = int(os.getenv('EXTRACTION_MAX_WORKERS', '15'))  # Number of parallel workers for extraction (increased for performance)
ENABLE_HYBRID_ENHANCEMENT = os.getenv('ENABLE_HYBRID_ENHANCEMENT', 'false').lower() == 'true'  # Enable hybrid graph enhancement (disabled by default for speed)
FAST_MODE = os.getenv('FAST_MODE', 'false').lower() == 'true'  # Fast mode: skip hybrid enhancement and canonical extraction (disabled by default to ensure canonical nodes)
USE_SCHEMA_GUIDED_EXTRACTION = os.getenv('USE_SCHEMA_GUIDED_EXTRACTION', 'true').lower() == 'true'  # Enable schema-guided extraction using learned schemas from reference SPAs

# Extraction Quality Thresholds
MIN_TARGET_COMPANY_CONFIDENCE = float(os.getenv('MIN_TARGET_COMPANY_CONFIDENCE', '0.90'))  # Minimum confidence for target_company
MIN_ENTITY_NAME_QUALITY_SCORE = float(os.getenv('MIN_ENTITY_NAME_QUALITY_SCORE', '0.3'))  # Minimum quality score for entity names
REQUIRE_COMPANY_INDICATOR = os.getenv('REQUIRE_COMPANY_INDICATOR', 'true').lower() == 'true'  # Require "Inc", "LLC", etc. for target_company

# ============================================================================
# OCR Enhancement Configuration
# ============================================================================
ENABLE_OCR_CORRECTION = os.getenv('ENABLE_OCR_CORRECTION', 'true').lower() == 'true'  # Enable OCR error correction
ENABLE_LLM_OCR_CORRECTION = os.getenv('ENABLE_LLM_OCR_CORRECTION', 'true').lower() == 'true'  # Enable LLM-based OCR correction for complex garbled text
OCR_QUALITY_THRESHOLD = float(os.getenv('OCR_QUALITY_THRESHOLD', '0.3'))  # Threshold for detecting poor OCR quality (0.0-1.0, lower = more strict)
LLM_OCR_CORRECTION_MAX_CHUNK_SIZE = int(os.getenv('LLM_OCR_CORRECTION_MAX_CHUNK_SIZE', '2000'))  # Max characters per LLM correction chunk
LLM_OCR_CORRECTION_BATCH_SIZE = int(os.getenv('LLM_OCR_CORRECTION_BATCH_SIZE', '5'))  # Number of garbled phrases to correct per LLM call

# OCR Engine Configuration (EasyOCR - Free, Offline)
ENABLE_OCR_EXTRACTION = os.getenv('ENABLE_OCR_EXTRACTION', 'true').lower() == 'true'  # Enable OCR extraction for image-based PDFs
AUTO_DETECT_PDF_TYPE = os.getenv('AUTO_DETECT_PDF_TYPE', 'true').lower() == 'true'  # Automatically detect if PDF is image-based
OCR_DPI = int(os.getenv('OCR_DPI', '300'))  # DPI for OCR image processing (higher = better quality, slower)
OCR_LANGUAGES = os.getenv('OCR_LANGUAGES', 'en').split(',')  # EasyOCR languages (comma-separated: en,fr,es, etc.)
OCR_GPU = os.getenv('OCR_GPU', 'false').lower() == 'true'  # Use GPU for EasyOCR (faster, requires CUDA)

# ============================================================================
# Validation Functions
# ============================================================================
def validate_config():
    """Validate that required configuration is present"""
    errors = []
    
    if not OPENAI_API_KEY:
        errors.append("OPENAI_API_KEY is required")
    
    if WEAVIATE_URL and not WEAVIATE_URL.startswith(('http://', 'https://')):
        errors.append("WEAVIATE_URL must start with http:// or https://")
    
    if NEO4J_URI and not NEO4J_URI.startswith(('neo4j://', 'neo4j+s://', 'bolt://', 'bolt+s://')):
        errors.append("NEO4J_URI must start with neo4j://, neo4j+s://, bolt://, or bolt+s://")
    
    # Neo4j auth: either API_KEY or USER/PASSWORD required
    if NEO4J_URI and not NEO4J_API_KEY and not NEO4J_PASSWORD:
        errors.append("Either NEO4J_API_KEY or NEO4J_PASSWORD is required when NEO4J_URI is set")
    
    if LLM_PROVIDER not in ['openai', 'anthropic', 'cohere']:
        errors.append(f"LLM_PROVIDER must be one of: openai, anthropic, cohere")
    
    if LLM_PROVIDER == 'anthropic' and not ANTHROPIC_API_KEY:
        errors.append("ANTHROPIC_API_KEY is required when using Anthropic")
    
    if EMBEDDING_PROVIDER not in ['openai', 'sentence-transformers']:
        errors.append(f"EMBEDDING_PROVIDER must be one of: openai, sentence-transformers")
    
    if CHUNK_SIZE <= 0:
        errors.append("CHUNK_SIZE must be greater than 0")
    
    if CHUNK_OVERLAP < 0:
        errors.append("CHUNK_OVERLAP must be non-negative")
    
    if CHUNK_OVERLAP >= CHUNK_SIZE:
        errors.append("CHUNK_OVERLAP must be less than CHUNK_SIZE")
    
    if errors:
        raise ValueError("Configuration errors:\n" + "\n".join(f"  - {e}" for e in errors))
    
    return True