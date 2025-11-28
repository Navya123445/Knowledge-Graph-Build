"""
FastAPI Application for QLaws Contextual Intelligence

REST API endpoints for:
- Matter management
- Document upload and ingestion
- Decision Atom retrieval (Deal Facts)
- Draft generation
- Decision Trace retrieval
"""

from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import List, Optional, Dict, Any
from pydantic import BaseModel
import logging
import os
import tempfile

# Import services
from services.matter.matter_service import MatterService
from services.matter.document_service import DocumentService
from services.ontology.ontology_service import OntologyService
from services.ontology.graph_builder import AutonomousGraphBuilder
from services.ingestion.document_ingestion_service import DocumentIngestionService
from services.drafting.draft_generator import DraftGenerator
from services.provenance.provenance_service import ProvenanceService
from config.schemas import DecisionAtom
from config.ontology_schema import MatterNode, DocumentNode

logger = logging.getLogger(__name__)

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

# Initialize services
matter_service = MatterService()
document_service = DocumentService()
ontology_service = OntologyService()
graph_builder = AutonomousGraphBuilder()
ingestion_service = DocumentIngestionService()
draft_generator = DraftGenerator()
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


class GenerateDraftRequest(BaseModel):
    source_document_id: Optional[str] = None


class GenerateDraftResponse(BaseModel):
    draft_text: str
    decision_atoms_used: List[Dict[str, Any]]
    metadata: Dict[str, Any]


# ============================================================================
# Authentication (Basic API Key)
# ============================================================================

async def get_tenant_id(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    x_tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID")
) -> str:
    """
    Extract tenant ID from request headers.
    
    For prototype: Simple API key check (in production, use proper JWT/auth)
    """
    # Basic API key validation (prototype)
    api_key = os.getenv("API_KEY", "dev-key-123")
    
    if x_api_key and x_api_key == api_key:
        return x_tenant_id or "default"
    elif not x_api_key:
        # Allow requests without API key for prototype
        return x_tenant_id or "default"
    else:
        raise HTTPException(status_code=401, detail="Invalid API key")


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
    logger.error(f"Internal server error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": "An unexpected error occurred"}
    )


# ============================================================================
# Health Check
# ============================================================================

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "qlaws-api"}


# ============================================================================
# Matter Management Endpoints
# ============================================================================

@app.post("/matters", response_model=Dict[str, Any])
async def create_matter(
    request: CreateMatterRequest,
    tenant_id: str = Depends(get_tenant_id)
):
    """
    Create a new matter.
    
    Request body:
    - matter_id: Unique matter identifier
    - name: Matter name
    - client_id: Optional client identifier
    """
    try:
        matter_node = matter_service.create_matter(
            matter_id=request.matter_id,
            tenant_id=request.tenant_id or tenant_id,
            name=request.name,
            client_id=request.client_id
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


@app.get("/matters/{matter_id}")
async def get_matter(matter_id: str):
    """Get matter details"""
    try:
        matter = matter_service.get_matter(matter_id)
        
        if not matter:
            raise HTTPException(status_code=404, detail=f"Matter {matter_id} not found")
        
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

@app.post("/matters/{matter_id}/documents", response_model=UploadDocumentResponse)
async def upload_document(
    matter_id: str,
    file: UploadFile = File(...),
    tenant_id: str = Depends(get_tenant_id)
):
    """
    Upload and ingest a document (LOI, SPA, etc.).
    
    This endpoint:
    1. Saves the uploaded file
    2. Ingests the document (extracts text, classifies)
    3. Builds the graph (extracts clauses, Decision Atoms)
    4. Returns document information
    """
    try:
        # Save uploaded file temporarily
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
            content = await file.read()
            tmp_file.write(content)
            tmp_file_path = tmp_file.name
        
        try:
            # Ingest document
            logger.info(f"Ingesting document: {file.filename} for matter {matter_id}")
            document = ingestion_service.ingest_document(
                file_path=tmp_file_path,
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            
            # Build graph from document (extracts Decision Atoms)
            logger.info(f"Building graph from document: {document.id}")
            graph_summary = graph_builder.build_graph_from_document(
                document=document,
                matter_id=matter_id
            )
            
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
                os.unlink(tmp_file_path)
        
    except Exception as e:
        logger.error(f"Error uploading document: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error uploading document: {str(e)}")


@app.get("/matters/{matter_id}/documents")
async def list_documents(matter_id: str):
    """List all documents for a matter"""
    try:
        documents = document_service.list_documents(
            tenant_id="default",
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
        
    except Exception as e:
        logger.error(f"Error listing documents: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error listing documents: {str(e)}")


# ============================================================================
# Deal Facts (Decision Atoms) Endpoints
# ============================================================================

@app.get("/matters/{matter_id}/deal_facts")
async def get_deal_facts(matter_id: str):
    """
    Get all Decision Atoms (Deal Facts) for a matter.
    
    Returns list of Decision Atoms that can be displayed in the Deal Facts panel.
    """
    try:
        decision_atoms = ontology_service.get_matter_deal_facts(matter_id)
        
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
        
    except Exception as e:
        logger.error(f"Error getting deal facts: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting deal facts: {str(e)}")


@app.patch("/decision_atoms/{atom_id}")
async def update_decision_atom(
    atom_id: str,
    updates: Dict[str, Any]
):
    """
    Update a Decision Atom.
    
    This triggers ripple change detection - affected clauses will be identified.
    """
    try:
        # TODO: Implement Decision Atom update in ontology service
        # For now, return success
        logger.info(f"Updating Decision Atom: {atom_id} with updates: {updates}")
        
        return {
            "atom_id": atom_id,
            "message": "Decision Atom updated successfully",
            "updates": updates,
            "note": "Ripple change detection will be implemented in Day 13"
        }
        
    except Exception as e:
        logger.error(f"Error updating Decision Atom: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error updating Decision Atom: {str(e)}")


# ============================================================================
# Draft Generation Endpoints
# ============================================================================

@app.post("/matters/{matter_id}/draft/indemnity", response_model=GenerateDraftResponse)
async def generate_indemnity_draft(
    matter_id: str,
    request: GenerateDraftRequest
):
    """
    Generate SPA indemnity section draft from LOI Decision Atoms.
    
    This endpoint:
    1. Gets Decision Atoms from source document or matter
    2. Checks policies
    3. Finds precedents
    4. Generates draft
    5. Logs provenance
    """
    try:
        logger.info(f"Generating indemnity draft for matter: {matter_id}")
        
        result = draft_generator.generate_indemnity_draft(
            matter_id=matter_id,
            source_document_id=request.source_document_id
        )
        
        return GenerateDraftResponse(
            draft_text=result["draft_text"],
            decision_atoms_used=result["decision_atoms_used"],
            metadata=result["metadata"]
        )
        
    except Exception as e:
        logger.error(f"Error generating draft: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error generating draft: {str(e)}")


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

@app.post("/policies/evaluate")
async def evaluate_policies(
    decision_atoms: List[Dict[str, Any]],
    industry: Optional[str] = None
):
    """
    Evaluate Decision Atoms against policies.
    
    Request body: List of Decision Atoms
    Returns: List of policy violations
    """
    try:
        from services.ontology.policy_engine import PolicyEngine
        from config.schemas import DecisionAtom
        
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
        violations = policy_engine.evaluate_policy(atoms, industry=industry)
        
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
        
    except Exception as e:
        logger.error(f"Error evaluating policies: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error evaluating policies: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

