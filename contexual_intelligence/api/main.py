"""
FastAPI Application for QLaws Contextual Intelligence

REST API endpoints for:
- Matter management
- Document upload and ingestion
- Decision Atom retrieval (Deal Facts)
- Draft generation
- Decision Trace retrieval
"""

from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, Header, Request, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from typing import List, Optional, Dict, Any
from pydantic import BaseModel
import logging
import os
import tempfile
import sys
from pathlib import Path
from datetime import datetime

# Add contexual_intelligence directory to path so imports work when running from parent directory
# This allows both "python -m uvicorn contexual_intelligence.api.main:app" 
# and "cd contexual_intelligence && python -m uvicorn api.main:app" to work
_contexual_intelligence_dir = Path(__file__).parent.parent  # Points to contexual_intelligence/
if str(_contexual_intelligence_dir) not in sys.path:
    sys.path.insert(0, str(_contexual_intelligence_dir))

# Add project root to path to import test_any_document pipeline
_project_root = Path(__file__).parent.parent.parent  # Points to ontology_multi_tenant/
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

# Setup basic logger for import error handling
import logging
_temp_logger = logging.getLogger(__name__)

# Import complete pipeline function from test_any_document.py
try:
    from test_any_document import test_document_pipeline
    PIPELINE_AVAILABLE = True
except ImportError as e:
    _temp_logger.warning(f"Could not import test_document_pipeline from test_any_document.py: {e}")
    PIPELINE_AVAILABLE = False
    test_document_pipeline = None

# Import services (still needed for other endpoints)
from services.matter.matter_service import MatterService
from services.matter.document_service import DocumentService
from services.ontology.ontology_service import OntologyService
from services.ontology.graph_builder import AutonomousGraphBuilder
from services.ontology.neo4j_client import Neo4jClient
from services.ingestion.document_ingestion_service import DocumentIngestionService
from services.drafting.draft_generator import DraftGenerator
from services.drafting.ripple_change_service import RippleChangeService
from services.drafting.clause_agent import ClauseAgent
from services.provenance.provenance_service import ProvenanceService
from config.schemas import DecisionAtom
from config.ontology_schema import MatterNode, DocumentNode

# Import authentication from qlaws-multi-tenant_v2 integration
from api.auth import get_authenticated_user, get_optional_auth, require_permission

# Optional OpenTelemetry setup (if not using opentelemetry-instrument wrapper)
# Uncomment to enable programmatic OpenTelemetry initialization
# from opentelemetry_config import setup_opentelemetry
# setup_opentelemetry()

logger = logging.getLogger(__name__)

# Add qlaws-multi-tenant_v2 to path for middleware
qlaws_multi_tenant_path = Path(__file__).parent.parent.parent / "qlaws-mulit-tenant_v2"
if str(qlaws_multi_tenant_path) not in sys.path:
    sys.path.insert(0, str(qlaws_multi_tenant_path))

# Try to import tenant context middleware
try:
    from app.dependencies.rls import tenant_context_middleware
    TENANT_MIDDLEWARE_AVAILABLE = True
except ImportError:
    logger.warning("qlaws-multi-tenant_v2 tenant middleware not available, using fallback")
    TENANT_MIDDLEWARE_AVAILABLE = False
    
    async def tenant_context_middleware(request: Request, call_next):
        """Fallback middleware that extracts tenant from headers"""
        tenant_id = request.headers.get("X-Tenant-ID")
        if tenant_id:
            request.state.tenant_id = tenant_id
        response = await call_next(request)
        return response

# Initialize FastAPI app
app = FastAPI(
    title="QLaws Contextual Intelligence API",
    description="API for LOI → SPA Indemnity Drafting with Contextual Intelligence",
    version="1.0.0"
)

# CORS middleware for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify actual origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request logging middleware (add before tenant middleware)
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all incoming requests for debugging"""
    print(f"📥 REQUEST: {request.method} {request.url.path}")
    logger.info(f"REQUEST: {request.method} {request.url.path}")
    if request.url.path.startswith("/matters") and request.method in ["POST", "GET"]:
        print(f"   Query: {dict(request.query_params)}")
        print(f"   Headers: X-Tenant-ID={request.headers.get('X-Tenant-ID', 'NOT SET')}")
        # Log request body for POST requests
        if request.method == "POST":
            try:
                body = await request.body()
                if body:
                    import json
                    try:
                        body_json = json.loads(body.decode('utf-8'))
                        print(f"   Body: {body_json}")
                    except:
                        print(f"   Body (raw): {body.decode('utf-8', errors='ignore')[:200]}")
                else:
                    print(f"   Body: (empty)")
            except Exception as e:
                print(f"   Body: (could not read: {e})")
    response = await call_next(request)
    print(f"📤 RESPONSE: {response.status_code} for {request.method} {request.url.path}")
    logger.info(f"RESPONSE: {response.status_code} for {request.method} {request.url.path}")
    return response

# Tenant context middleware (from qlaws-multi-tenant_v2)
# This extracts tenant_id from JWT or X-Tenant-ID header
app.middleware("http")(tenant_context_middleware)

# Initialize services
matter_service = MatterService()
document_service = DocumentService()
ontology_service = OntologyService()
graph_builder = AutonomousGraphBuilder()
ingestion_service = DocumentIngestionService()
draft_generator = DraftGenerator()
ripple_change_service = RippleChangeService()
provenance_service = ProvenanceService()


# ============================================================================
# Request/Response Models
# ============================================================================

class CreateMatterRequest(BaseModel):
    matter_id: str
    tenant_id: str = "default"
    name: str
    client_id: Optional[str] = None


class UploadDocumentResponse(BaseModel):
    document_id: str
    title: str
    document_type: str
    matter_id: Optional[str] = None
    message: str
    status: str = "complete"  # complete, processing


class DocumentStatusResponse(BaseModel):
    document_id: str
    status: str  # uploading, ingesting, extracting, graph_building, complete, error
    progress: float  # 0.0 to 1.0
    message: str
    decision_atoms_count: Optional[int] = None


class GenerateDraftRequest(BaseModel):
    source_document_id: Optional[str] = None


class GenerateDraftResponse(BaseModel):
    draft_text: str
    decision_atoms_used: List[Dict[str, Any]]
    metadata: Dict[str, Any]


class GenerateClauseRequest(BaseModel):
    clause_type: str = "indemnity_cap"  # Default to indemnity clause type


class GenerateClauseResponse(BaseModel):
    draft_text: str
    prompt: str
    metadata: Dict[str, Any]
    llm_success: bool  # True if LLM generation succeeded, False if fallback used


class UpdateDecisionAtomRequest(BaseModel):
    value: Any
    auto_regenerate: bool = True


class UpdateDecisionAtomResponse(BaseModel):
    updated_atom: Dict[str, Any]
    affected_clauses: List[Dict[str, Any]]
    regenerated_clauses: List[Dict[str, Any]]
    consistency_check: Dict[str, Any]
    metadata: Dict[str, Any]


class CascadeUpdateRequest(BaseModel):
    atom_id: str
    new_value: Any
    auto_regenerate: bool = True


class ImpactAnalysisRequest(BaseModel):
    atom_name: str
    new_value: Any


class ImpactAnalysisResponse(BaseModel):
    atom_name: str
    old_value: Any
    new_value: Any
    affected_clauses_count: int
    affected_clause_ids: List[str]
    would_have_inconsistencies: bool
    inconsistencies: List[Dict[str, Any]]
    preview: bool


# ============================================================================
# Authentication (Integrated with qlaws-multi-tenant_v2)
# ============================================================================
# Authentication is now handled by get_authenticated_user from api.auth
# which integrates with qlaws-multi-tenant_v2 JWT system


# ============================================================================
# Error Handlers
# ============================================================================

@app.exception_handler(404)
async def not_found_handler(request, exc):
    return JSONResponse(
        status_code=404,
        content={"error": "Resource not found", "detail": str(exc)}
    )


@app.exception_handler(400)
async def bad_request_handler(request, exc):
    return JSONResponse(
        status_code=400,
        content={"error": "Bad request", "detail": str(exc)}
    )


@app.exception_handler(500)
async def internal_error_handler(request, exc):
    print(f"❌ ERROR 500: {exc}")
    print(f"❌ ERROR 500: Request was {request.method} {request.url.path}")
    logger.error(f"Internal server error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": "An unexpected error occurred"}
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle 422 validation errors with detailed logging"""
    print(f"❌ VALIDATION ERROR 422: Request was {request.method} {request.url.path}")
    print(f"❌ Validation errors: {exc.errors()}")
    logger.error(f"Validation error for {request.method} {request.url.path}: {exc.errors()}")
    return JSONResponse(
        status_code=422,
        content={"error": "Validation error", "detail": exc.errors()}
    )

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    print(f"❌ HTTP EXCEPTION {exc.status_code}: {exc.detail}")
    print(f"❌ HTTP EXCEPTION: Request was {request.method} {request.url.path}")
    logger.error(f"HTTP Exception {exc.status_code}: {exc.detail} for {request.method} {request.url.path}")
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail}
    )

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    print(f"❌ GENERAL EXCEPTION: {type(exc).__name__}: {str(exc)}")
    print(f"❌ GENERAL EXCEPTION: Request was {request.method} {request.url.path}")
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": str(exc)}
    )


# ============================================================================
# Health Check
# ============================================================================

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    print("🔵 HEALTH CHECK CALLED")
    logger.info("HEALTH CHECK CALLED")
    return {"status": "healthy", "service": "qlaws-api"}

@app.get("/test")
async def test_endpoint():
    """Test endpoint to verify backend is reachable"""
    print("🔵 TEST ENDPOINT CALLED")
    logger.info("TEST ENDPOINT CALLED")
    return {"message": "Backend is reachable!", "timestamp": str(datetime.now())}

@app.post("/test-upload")
async def test_upload_endpoint(
    file: UploadFile = File(...),
    matter_id: Optional[str] = None
):
    """
    Test upload endpoint without authentication to verify file upload and processing works.
    
    This endpoint uses the complete document processing pipeline from test_any_document.py:
    1. Document Ingestion (PDF parsing, classification)
    2. Graph Building (clause extraction, Decision Atom extraction)
    3. Draft Generation (if Decision Atoms found)
    4. Graph Export to CSV
    
    The pipeline processes everything in one go and returns complete results.
    
    Args:
        file: Uploaded PDF file
        matter_id: Optional matter ID. If not provided, auto-generated from filename.
    
    Returns:
        Dictionary with complete pipeline results including document info, graph summary,
        Decision Atoms, draft (if generated), and processing timings
    """
    print("=" * 80)
    print("🔵 TEST UPLOAD ENDPOINT CALLED")
    print(f"   File: {file.filename}")
    print(f"   Size: {file.size if hasattr(file, 'size') else 'unknown'}")
    print(f"   Content Type: {file.content_type}")
    print(f"   Matter ID: {matter_id or 'auto-generated'}")
    logger.info("=" * 80)
    logger.info(f"TEST UPLOAD CALLED - File: {file.filename}, Matter ID: {matter_id or 'auto-generated'}")
    
    if not PIPELINE_AVAILABLE:
        raise HTTPException(
            status_code=500,
            detail="Pipeline function not available. Could not import test_document_pipeline from test_any_document.py"
        )
    
    try:
        test_tenant_id = "default"
        
        logger.info(f"=== TEST DOCUMENT UPLOAD STARTED ===")
        logger.info(f"File: {file.filename}, Size: {file.size if hasattr(file, 'size') else 'unknown'} bytes")
        logger.info(f"Matter ID: {matter_id or 'auto-generated'}, Tenant: {test_tenant_id}")
        
        # Step 1: Save uploaded file temporarily
        logger.info(f"Saving uploaded file to temporary location")
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
            content = await file.read()
            tmp_file.write(content)
            tmp_file_path = tmp_file.name
        logger.info(f"File saved to: {tmp_file_path} ({len(content)} bytes)")
        print(f"   ✅ File saved: {len(content)} bytes")
        
        try:
            # Step 2: Run complete pipeline using test_document_pipeline function
            logger.info(f"Running complete document processing pipeline...")
            print(f"   🔄 Running pipeline (ingestion → graph building → draft generation)...")
            
            # Run the complete pipeline - this handles everything in one go
            pipeline_results = test_document_pipeline(
                document_path=tmp_file_path,
                matter_id=matter_id,
                tenant_id=test_tenant_id,
                progress_tracker=None  # Could add progress tracking later
            )
            
            # Extract results from pipeline output
            success = pipeline_results.get("success", False)
            stages = pipeline_results.get("stages", {})
            timings = pipeline_results.get("timings", {})
            
            # Get document info from ingestion stage
            ingestion_stage = stages.get("ingestion", {})
            document_id = ingestion_stage.get("document_id", "unknown")
            document_title = ingestion_stage.get("title", file.filename)
            document_type = ingestion_stage.get("document_type", "unknown")
            
            # Get graph building results
            graph_stage = stages.get("graph_building", {})
            decision_atoms_count = graph_stage.get("decision_atoms_created", 0)
            nodes_created = graph_stage.get("nodes_created", 0)
            edges_created = graph_stage.get("edges_created", 0)
            clauses_created = graph_stage.get("clauses_created", 0)
            decision_atoms = graph_stage.get("decision_atoms", [])
            
            # Get draft generation results (if available)
            draft_stage = stages.get("draft_generation", {})
            draft_generated = draft_stage.get("status") == "success"
            draft_file = draft_stage.get("draft_file")
            
            # Get CSV export results (if available)
            csv_stage = stages.get("csv_export", {})
            csv_file = csv_stage.get("csv_file")
            
            # Determine final matter_id (might have been auto-generated)
            final_matter_id = pipeline_results.get("matter_id", matter_id or "test-matter")
            
            logger.info(f"=== PIPELINE COMPLETE ===")
            logger.info(f"Success: {success}")
            logger.info(f"Document: {document_title} ({document_type})")
            logger.info(f"Decision Atoms: {decision_atoms_count}")
            logger.info(f"Nodes: {nodes_created}, Edges: {edges_created}, Clauses: {clauses_created}")
            
            if not success:
                error_msg = pipeline_results.get("error", "Unknown error")
                logger.error(f"Pipeline failed: {error_msg}")
                raise HTTPException(
                    status_code=500,
                    detail=f"Pipeline processing failed: {error_msg}"
                )
            
            # Build response
            response = {
                "message": "Document processed successfully through complete pipeline!",
                "status": "complete",
                "success": success,
                "document": {
                    "document_id": document_id,
                    "title": document_title,
                    "document_type": document_type,
                    "matter_id": final_matter_id
                },
                "processing_results": {
                    "decision_atoms_extracted": decision_atoms_count,
                    "nodes_created": nodes_created,
                    "edges_created": edges_created,
                    "clauses_created": clauses_created,
                    "decision_atoms": decision_atoms[:20] if decision_atoms else []  # Include first 20 atoms
                },
                "draft": {
                    "generated": draft_generated,
                    "file": draft_file
                } if draft_generated else None,
                "csv_export": {
                    "file": csv_file
                } if csv_file else None,
                "timings": {
                    "ingestion": timings.get("ingestion", 0),
                    "graph_building": timings.get("graph_building", 0),
                    "draft_generation": timings.get("draft_generation", 0),
                    "csv_export": timings.get("csv_export", 0),
                    "total": timings.get("total", 0)
                },
                "file_info": {
                    "filename": file.filename,
                    "size": len(content),
                    "content_type": file.content_type
                },
                "next_steps": [
                    f"Document is now in the knowledge graph (matter: {final_matter_id})",
                    f"View Decision Atoms at: /matters/{final_matter_id}/deal_facts",
                    f"View knowledge graph at: /matters/{final_matter_id}/knowledge_graph",
                    f"List documents at: /matters/{final_matter_id}/documents"
                ]
            }
            
            print(f"   ✅ Pipeline complete: {decision_atoms_count} Decision Atoms, {nodes_created} nodes")
            return response
            
        finally:
            # Clean up temporary file
            if os.path.exists(tmp_file_path):
                logger.info(f"Cleaning up temporary file: {tmp_file_path}")
                os.unlink(tmp_file_path)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in test upload: {e}", exc_info=True)
        print(f"   ❌ Error: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Error processing document: {str(e)}"
        )


# ============================================================================
# Matter Management Endpoints
# ============================================================================

@app.post("/matters", response_model=Dict[str, Any],
    dependencies=[Depends(require_permission("matter.create"))])
async def create_matter(
    request: CreateMatterRequest = Body(..., embed=False),
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Create a new matter.
    
    Requires: matter.create permission
    
    Request body:
    - matter_id: Unique matter identifier
    - name: Matter name
    - client_id: Optional client identifier
    """
    try:
        # Use authenticated tenant_id from JWT
        tenant_id = str(user_context["tenant_id"])
        
        matter_node = matter_service.create_matter(
            matter_id=request.matter_id,
            tenant_id=tenant_id,
            name=request.name,
            client_id=request.client_id,
            created_by=str(user_context["user_id"])  # Track creator
        )
        
        if not matter_node:
            raise HTTPException(status_code=400, detail="Failed to create matter")
        
        return {
            "matter_id": matter_node.matter_id,
            "name": matter_node.name,
            "client_id": matter_node.client_id,
            "status": matter_node.status,
            "tenant_id": matter_node.tenant_id
        }
        
    except Exception as e:
        logger.error(f"Error creating matter: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error creating matter: {str(e)}")


@app.get("/matters/{matter_id}",
    dependencies=[Depends(require_permission("matter.read"))])
async def get_matter(
    matter_id: str,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Get matter details.
    
    Requires: matter.read permission
    Enforces tenant isolation - users can only access matters from their tenant.
    """
    try:
        tenant_id = str(user_context["tenant_id"])
        matter = matter_service.get_matter(matter_id, tenant_id=tenant_id)
        
        if not matter:
            raise HTTPException(status_code=404, detail=f"Matter {matter_id} not found")
        
        # Verify tenant isolation
        if matter.tenant_id != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: Matter belongs to different tenant"
            )
        
        return {
            "matter_id": matter.matter_id,
            "name": matter.name,
            "client_id": matter.client_id,
            "status": matter.status,
            "tenant_id": matter.tenant_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting matter: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting matter: {str(e)}")


# ============================================================================
# Document Management Endpoints
# ============================================================================

@app.post("/matters/{matter_id}/documents", response_model=UploadDocumentResponse,
    dependencies=[Depends(require_permission("document.upload"))])
async def upload_document(
    matter_id: str,
    file: UploadFile = File(...),
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Upload and ingest a document (LOI, SPA, etc.).
    
    Requires: document.upload permission
    
    This endpoint:
    1. Saves the uploaded file
    2. Ingests the document (extracts text, classifies)
    3. Builds the graph (extracts clauses, Decision Atoms)
    4. Returns document information
    """
    # Log immediately when endpoint is called
    print("=" * 80)
    print(f"🔵 UPLOAD ENDPOINT CALLED - {matter_id}")
    print(f"   File: {file.filename}, Size: {file.size if hasattr(file, 'size') else 'unknown'}")
    print(f"   Content Type: {file.content_type}")
    logger.info("=" * 80)
    logger.info(f"UPLOAD ENDPOINT CALLED - Matter ID: {matter_id}, File: {file.filename}")
    
    try:
        tenant_id = str(user_context["tenant_id"])
        
        logger.info(f"=== DOCUMENT UPLOAD STARTED ===")
        logger.info(f"File: {file.filename}, Size: {file.size} bytes, Matter ID: {matter_id}, Tenant: {tenant_id}")
        
        # Verify matter belongs to user's tenant
        logger.info(f"Verifying matter {matter_id} belongs to tenant {tenant_id}")
        matter = matter_service.get_matter(matter_id, tenant_id=tenant_id)
        if not matter or matter.tenant_id != tenant_id:
            logger.error(f"Matter {matter_id} not found or access denied")
            raise HTTPException(
                status_code=403,
                detail="Access denied: Matter not found or belongs to different tenant"
            )
        logger.info(f"Matter verified: {matter.name}")
        
        # Save uploaded file temporarily
        logger.info(f"Step 1/4: Saving uploaded file to temporary location")
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
            content = await file.read()
            tmp_file.write(content)
            tmp_file_path = tmp_file.name
        logger.info(f"File saved to: {tmp_file_path} ({len(content)} bytes)")
        
        try:
            # Ingest document
            logger.info(f"Step 2/4: Starting document ingestion (PDF parsing, classification)")
            logger.info(f"Ingesting document: {file.filename} for matter {matter_id}")
            document = ingestion_service.ingest_document(
                file_path=tmp_file_path,
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            logger.info(f"Document ingestion complete: ID={document.id}, Type={document.metadata.get('classified_type', 'unknown')}, Title={document.title}")
            
            # Build graph from document (extracts Decision Atoms)
            logger.info(f"Step 3/4: Building knowledge graph (extracting clauses and Decision Atoms)")
            logger.info(f"Building graph from document: {document.id}")
            graph_summary = graph_builder.build_graph_from_document(
                document=document,
                matter_id=matter_id
            )
            logger.info(f"Graph building complete: {graph_summary.get('decision_atoms_created', 0)} Decision Atoms created")
            
            logger.info(f"Step 4/4: Document processing complete")
            logger.info(f"=== DOCUMENT UPLOAD SUCCESS ===")
            
            return UploadDocumentResponse(
                document_id=document.id,
                title=document.title,
                document_type=document.metadata.get("classified_type", "other"),
                matter_id=matter_id,
                message=f"Document ingested successfully. Extracted {graph_summary['decision_atoms_created']} Decision Atoms."
            )
            
        finally:
            # Clean up temporary file
            if os.path.exists(tmp_file_path):
                logger.info(f"Cleaning up temporary file: {tmp_file_path}")
                os.unlink(tmp_file_path)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading document: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error uploading document: {str(e)}")


@app.get("/matters/{matter_id}/documents/{document_id}/status",
    response_model=DocumentStatusResponse,
    dependencies=[Depends(require_permission("document.read"))])
async def get_document_status(
    matter_id: str,
    document_id: str,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Get the processing status of a document.
    
    Status values:
    - uploading: File is being uploaded
    - ingesting: Document is being parsed and classified
    - extracting: Extracting clauses and content
    - graph_building: Building knowledge graph and Decision Atoms
    - complete: Processing complete
    - error: Processing failed
    """
    try:
        tenant_id = str(user_context["tenant_id"])
        
        # Get document
        documents = document_service.list_documents(matter_id, tenant_id=tenant_id)
        document = next((d for d in documents if d.id == document_id), None)
        
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        # For now, if document exists, it's complete (we'll enhance this later with actual status tracking)
        # Check if document has Decision Atoms to determine if graph building is done
        decision_atoms = ontology_service.get_matter_deal_facts(matter_id, tenant_id=tenant_id)
        
        return DocumentStatusResponse(
            document_id=document_id,
            status="complete",
            progress=1.0,
            message="Document processing complete",
            decision_atoms_count=len(decision_atoms)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting document status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting document status: {str(e)}")


@app.get("/matters/{matter_id}/documents",
    dependencies=[Depends(require_permission("document.read"))])
async def list_documents(
    matter_id: str,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    List all documents for a matter.
    
    Requires: document.read permission
    """
    try:
        tenant_id = str(user_context["tenant_id"])
        
        # Verify matter belongs to user's tenant
        matter = matter_service.get_matter(matter_id, tenant_id=tenant_id)
        if not matter or matter.tenant_id != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: Matter not found or belongs to different tenant"
            )
        
        documents = document_service.list_documents(
            tenant_id=tenant_id,
            matter_id=matter_id
        )
        
        return {
            "matter_id": matter_id,
            "documents": [
                {
                    "document_id": doc.document_id,
                    "title": doc.title,
                    "document_type": doc.document_type,
                    "created_at": doc.created_at
                }
                for doc in documents
            ]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing documents: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error listing documents: {str(e)}")


# ============================================================================
# Deal Facts (Decision Atoms) Endpoints
# ============================================================================

@app.get("/matters/{matter_id}/deal_facts",
    dependencies=[Depends(require_permission("matter.read"))])
async def get_deal_facts(
    matter_id: str,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Get all Decision Atoms (Deal Facts) for a matter.
    
    Requires: matter.read permission
    
    Returns list of Decision Atoms that can be displayed in the Deal Facts panel.
    """
    try:
        tenant_id = str(user_context["tenant_id"])
        
        # Verify matter belongs to user's tenant
        matter = matter_service.get_matter(matter_id, tenant_id=tenant_id)
        if not matter or matter.tenant_id != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: Matter not found or belongs to different tenant"
            )
        
        decision_atoms = ontology_service.get_matter_deal_facts(matter_id, tenant_id=tenant_id)
        
        return {
            "matter_id": matter_id,
            "decision_atoms": [
                {
                    "atom_id": atom.atom_id,
                    "name": atom.name,
                    "value": atom.value,
                    "value_type": atom.value_type,
                    "source_type": atom.source_type,
                    "confidence": atom.confidence_score,
                    "clause_id": atom.clause_id,
                    "created_at": atom.created_at.isoformat()
                }
                for atom in decision_atoms
            ],
            "count": len(decision_atoms)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting deal facts: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting deal facts: {str(e)}")


@app.patch("/decision_atoms/{atom_id}", response_model=UpdateDecisionAtomResponse,
    dependencies=[Depends(require_permission("decision_atom.update"))])
async def update_decision_atom(
    atom_id: str,
    request: UpdateDecisionAtomRequest,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Update a Decision Atom with automatic ripple change handling.
    
    This endpoint:
    1. Updates the Decision Atom in the graph
    2. Detects affected clauses
    3. Automatically regenerates affected clauses (if auto_regenerate=True)
    4. Checks for cross-clause consistency
    
    Requires: decision_atom.update permission
    """
    try:
        tenant_id = str(user_context["tenant_id"])
        user_id = str(user_context["user_id"])
        
        # Get matter_id from the Decision Atom
        # First, find which matter this atom belongs to
        query = """
        MATCH (a:DecisionAtom {atom_id: $atom_id, tenant_id: $tenant_id})
        RETURN a.matter_id as matter_id
        LIMIT 1
        """
        
        from services.ontology.neo4j_client import Neo4jClient
        neo4j_client = Neo4jClient()
        results = neo4j_client.query(query, {"atom_id": atom_id, "tenant_id": tenant_id})
        
        if not results:
            raise HTTPException(
                status_code=404,
                detail=f"Decision Atom {atom_id} not found"
            )
        
        matter_id = results[0].get("matter_id")
        if not matter_id:
            raise HTTPException(
                status_code=400,
                detail=f"Decision Atom {atom_id} is not associated with a matter"
            )
        
        # Verify matter belongs to user's tenant
        matter = matter_service.get_matter(matter_id, tenant_id=tenant_id)
        if not matter or matter.tenant_id != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: Matter not found or belongs to different tenant"
            )
        
        logger.info(f"Updating Decision Atom {atom_id} with value {request.value} (auto_regenerate={request.auto_regenerate})")
        
        # Use RippleChangeService to handle the update with cascade
        result = ripple_change_service.update_decision_atom_with_cascade(
            matter_id=matter_id,
            atom_id=atom_id,
            new_value=request.value,
            tenant_id=tenant_id,
            user_id=user_id,
            auto_regenerate=request.auto_regenerate
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating Decision Atom: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error updating Decision Atom: {str(e)}")


@app.post("/matters/{matter_id}/decision_atoms/update", response_model=UpdateDecisionAtomResponse,
    dependencies=[Depends(require_permission("decision_atom.update"))])
async def cascade_update_decision_atom(
    matter_id: str,
    request: CascadeUpdateRequest,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Update a Decision Atom with cascade regeneration (Product Plan Section D).
    
    This is the main endpoint for ripple change workflow:
    POST /matters/{id}/decision_atoms/update (with cascade)
    
    This endpoint:
    1. Updates the Decision Atom
    2. Detects all affected clauses
    3. Automatically regenerates affected clauses
    4. Updates the graph with new clause versions
    5. Checks for cross-clause consistency
    
    Requires: decision_atom.update permission
    """
    try:
        tenant_id = str(user_context["tenant_id"])
        user_id = str(user_context["user_id"])
        
        # Verify matter belongs to user's tenant
        matter = matter_service.get_matter(matter_id, tenant_id=tenant_id)
        if not matter or matter.tenant_id != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: Matter not found or belongs to different tenant"
            )
        
        logger.info(f"Cascade update: Decision Atom {request.atom_id} = {request.new_value} for matter {matter_id}")
        
        # Use RippleChangeService to handle the cascade update
        result = ripple_change_service.update_decision_atom_with_cascade(
            matter_id=matter_id,
            atom_id=request.atom_id,
            new_value=request.new_value,
            tenant_id=tenant_id,
            user_id=user_id,
            auto_regenerate=request.auto_regenerate
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in cascade update: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error in cascade update: {str(e)}")


@app.post("/matters/{matter_id}/decision_atoms/analyze-impact", response_model=ImpactAnalysisResponse,
    dependencies=[Depends(require_permission("decision_atom.read"))])
async def analyze_decision_atom_impact(
    matter_id: str,
    request: ImpactAnalysisRequest,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Analyze the impact of changing a Decision Atom without actually updating it.
    
    Useful for previewing what would happen before making the change.
    Shows which clauses would be affected and potential inconsistencies.
    
    Requires: decision_atom.read permission
    """
    try:
        tenant_id = str(user_context["tenant_id"])
        
        # Verify matter belongs to user's tenant
        matter = matter_service.get_matter(matter_id, tenant_id=tenant_id)
        if not matter or matter.tenant_id != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: Matter not found or belongs to different tenant"
            )
        
        logger.info(f"Analyzing impact of changing {request.atom_name} to {request.new_value}")
        
        # Use RippleChangeService to analyze impact
        result = ripple_change_service.get_impact_analysis(
            matter_id=matter_id,
            atom_name=request.atom_name,
            new_value=request.new_value,
            tenant_id=tenant_id
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in impact analysis: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error in impact analysis: {str(e)}")


# ============================================================================
# Draft Generation Endpoints
# ============================================================================

@app.post("/matters/{matter_id}/draft/indemnity", response_model=GenerateDraftResponse,
    dependencies=[Depends(require_permission("draft.generate"))])
async def generate_indemnity_draft(
    matter_id: str,
    request: GenerateDraftRequest,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Generate SPA indemnity section draft from LOI Decision Atoms.
    
    Requires: draft.generate permission
    
    This endpoint:
    1. Gets Decision Atoms from source document or matter
    2. Checks policies
    3. Finds precedents
    4. Generates draft
    5. Logs provenance with user context
    """
    try:
        tenant_id = str(user_context["tenant_id"])
        user_id = str(user_context["user_id"])
        
        # Verify matter belongs to user's tenant
        matter = matter_service.get_matter(matter_id, tenant_id=tenant_id)
        if not matter or matter.tenant_id != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: Matter not found or belongs to different tenant"
            )
        
        logger.info(f"Generating indemnity draft for matter: {matter_id} by user: {user_id}")
        
        result = draft_generator.generate_indemnity_draft(
            matter_id=matter_id,
            source_document_id=request.source_document_id,
            tenant_id=tenant_id,
            user_id=user_id  # For provenance tracking
        )
        
        return GenerateDraftResponse(
            draft_text=result["draft_text"],
            decision_atoms_used=result["decision_atoms_used"],
            metadata=result["metadata"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating draft: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error generating draft: {str(e)}")


@app.post("/matters/{matter_id}/clauses/draft", response_model=GenerateClauseResponse,
    dependencies=[Depends(require_permission("draft.generate"))])
async def generate_clause_draft(
    matter_id: str,
    request: GenerateClauseRequest,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Generate a single clause using RAG-style prompt building.
    
    This endpoint uses ClauseAgent to:
    1. Retrieve decision atoms (deal facts) from Neo4j for the matter
    2. Retrieve precedent clauses of the specified type
    3. Build a RAG prompt combining both
    4. Generate the clause using LLM (or return prompt + placeholder if LLM fails)
    
    Requires: draft.generate permission
    
    Returns:
    - draft_text: Generated clause text (or placeholder if LLM quota exceeded)
    - prompt: The RAG prompt that was built
    - metadata: Processing metadata (decision atoms, precedents, etc.)
    - llm_success: True if LLM generation succeeded, False if fallback was used
    """
    try:
        tenant_id = str(user_context["tenant_id"])
        user_id = str(user_context["user_id"])
        
        # Verify matter belongs to user's tenant
        matter = matter_service.get_matter(matter_id, tenant_id=tenant_id)
        if not matter or matter.tenant_id != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: Matter not found or belongs to different tenant"
            )
        
        logger.info(f"Generating {request.clause_type} clause for matter: {matter_id} by user: {user_id}")
        
        # Initialize ClauseAgent with OntologyService (respects tenant isolation via Neo4jClient)
        clause_agent = ClauseAgent(ontology_service=ontology_service)
        
        # Step 1: Process clause (get decision atoms, precedents, build prompt)
        prompt, metadata = clause_agent.process_clause(
            matter_id=matter_id,
            clause_type=request.clause_type
        )
        
        # Step 2: Try to generate clause using LLM
        llm_success = False
        draft_text = ""
        error_message = None
        
        try:
            draft_text = clause_agent.generate_clause(prompt, max_tokens=2000)
            llm_success = True
            logger.info(f"✅ Successfully generated clause using LLM ({len(draft_text)} characters)")
        except Exception as llm_error:
            # Handle LLM errors gracefully (quota exceeded, API errors, etc.)
            error_message = str(llm_error)
            error_type = type(llm_error).__name__
            
            logger.warning(
                f"LLM generation failed (type: {error_type}, error: {error_message}). "
                f"Returning prompt + placeholder draft."
            )
            
            # Check if it's a quota/rate limit error
            is_quota_error = (
                "quota" in error_message.lower() or
                "rate limit" in error_message.lower() or
                "rate_limit" in error_message.lower() or
                "insufficient_quota" in error_message.lower()
            )
            
            # Create placeholder draft
            clause_type_display = request.clause_type.replace('_', ' ').title()
            placeholder = f"""# {clause_type_display} Clause (Placeholder)

**Note**: LLM generation was unavailable (Error: {error_type}). 
Please use the prompt and metadata provided to generate this clause manually or retry when LLM service is available.

## Placeholder Clause Structure

Based on the decision atoms and precedents retrieved:

1. **Key Terms**: {', '.join(metadata.get('decision_atom_keys', [])[:5]) if metadata.get('decision_atom_keys') else 'None'}
2. **Precedents Referenced**: {len(metadata.get('precedent_ids', []))} precedent clause(s)
3. **Decision Atoms Used**: {metadata.get('num_decision_atoms', 0)} atom(s)

**To generate the actual clause:**
- Use the provided prompt with an LLM service
- Reference the precedent clauses in the metadata
- Incorporate the decision atoms listed above

**Error Details**: {error_message}
"""
            draft_text = placeholder
            llm_success = False
        
        # Step 3: Return response
        return GenerateClauseResponse(
            draft_text=draft_text,
            prompt=prompt,
            metadata={
                **metadata,
                "matter_id": matter_id,
                "clause_type": request.clause_type,
                "tenant_id": tenant_id,
                "generated_by": user_id,
                "llm_error": error_message if not llm_success else None
            },
            llm_success=llm_success
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating clause draft: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error generating clause draft: {str(e)}")


# ============================================================================
# Decision Trace Endpoints
# ============================================================================

@app.get("/clauses/{clause_id}/trace")
async def get_clause_trace(clause_id: str):
    """
    Get Decision Trace for a clause.
    
    Returns complete provenance: source Decision Atoms, policies evaluated,
    precedents used, etc.
    """
    try:
        trace = provenance_service.get_clause_trace(clause_id)
        
        if not trace:
            raise HTTPException(status_code=404, detail=f"Decision Trace not found for clause {clause_id}")
        
        return {
            "trace_id": trace.trace_id,
            "clause_id": trace.clause_id,
            "matter_id": trace.matter_id,
            "source_document_id": trace.source_document_id,
            "decision_atoms_used": trace.decision_atoms_used,
            "policies_evaluated": trace.policies_evaluated,
            "policy_violations": trace.policy_violations,
            "precedents_referenced": trace.precedents_referenced,
            "generated_at": trace.generated_at.isoformat(),
            "generated_by": trace.generated_by
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting clause trace: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting clause trace: {str(e)}")


@app.get("/matters/{matter_id}/traces")
async def get_matter_traces(matter_id: str):
    """Get all Decision Traces for a matter"""
    try:
        traces = provenance_service.get_draft_traces(matter_id)
        
        return {
            "matter_id": matter_id,
            "traces": [
                {
                    "trace_id": trace.trace_id,
                    "source_document_id": trace.source_document_id,
                    "decision_atoms_count": len(trace.decision_atoms_used),
                    "generated_at": trace.generated_at.isoformat()
                }
                for trace in traces
            ],
            "count": len(traces)
        }
        
    except Exception as e:
        logger.error(f"Error getting matter traces: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting matter traces: {str(e)}")


# ============================================================================
# Policy Endpoints
# ============================================================================

@app.post("/policies/evaluate",
    dependencies=[Depends(require_permission("policy.evaluate"))])
async def evaluate_policies(
    decision_atoms: List[Dict[str, Any]],
    industry: Optional[str] = None,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Evaluate Decision Atoms against tenant-specific policies.
    
    Requires: policy.evaluate permission
    
    Request body: List of Decision Atoms
    Returns: List of policy violations based on tenant's firm playbooks
    """
    try:
        from services.ontology.policy_engine import PolicyEngine
        from config.schemas import DecisionAtom
        
        tenant_id = str(user_context["tenant_id"])
        
        # Convert dicts to DecisionAtom objects
        atoms = []
        for atom_dict in decision_atoms:
            atom = DecisionAtom(
                atom_id=atom_dict.get("atom_id", f"atom_{len(atoms)}"),
                name=atom_dict["name"],
                value=atom_dict["value"],
                value_type=atom_dict.get("value_type", "string"),
                source_type=atom_dict.get("source_type", "User"),
                confidence_score=atom_dict.get("confidence", 1.0)
            )
            atoms.append(atom)
        
        policy_engine = PolicyEngine()
        # Pass tenant_id for tenant-specific policy evaluation
        violations = policy_engine.evaluate_policy(
            atoms, 
            industry=industry,
            tenant_id=tenant_id  # For tenant-specific policies
        )
        
        return {
            "violations": [
                {
                    "policy_id": v.policy_id,
                    "atom_name": v.decision_atom_name,
                    "severity": v.severity,
                    "message": v.message,
                    "suggested_fix": v.suggested_fix
                }
                for v in violations
            ],
            "count": len(violations)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error evaluating policies: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error evaluating policies: {str(e)}")


# ============================================================================
# Knowledge Graph Endpoints
# ============================================================================

@app.get("/matters/{matter_id}/knowledge_graph",
    dependencies=[Depends(require_permission("matter.read"))])
async def get_knowledge_graph(
    matter_id: str,
    user_context: dict = Depends(get_authenticated_user)
):
    """
    Get full knowledge graph (nodes and edges) for a matter.
    
    Returns graph structure suitable for visualization in the UI context map.
    
    Requires: matter.read permission
    
    Returns:
        Dictionary with:
        - nodes: List of graph nodes with id, type, label, attributes, etc.
        - edges: List of graph edges with source, target, relationship, style
        - summary: Summary statistics
    """
    try:
        tenant_id = str(user_context["tenant_id"])
        
        # Verify matter belongs to user's tenant
        matter = matter_service.get_matter(matter_id, tenant_id=tenant_id)
        if not matter or matter.tenant_id != tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: Matter not found or belongs to different tenant"
            )
        
        logger.info(f"Getting knowledge graph for matter: {matter_id}")
        
        graph_data = ontology_service.get_knowledge_graph(matter_id, tenant_id=tenant_id)
        
        return graph_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting knowledge graph: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting knowledge graph: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

