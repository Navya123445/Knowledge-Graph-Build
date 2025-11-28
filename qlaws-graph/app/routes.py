from fastapi import APIRouter, HTTPException
from .models import DocumentSchema, ClauseSchema
from .database import db

router = APIRouter()


@router.post("/documents/", tags=["Documents"])
async def create_document(doc: DocumentSchema):
    try:
        db.create_full_document(doc)
        return {"status": "success", "message": f"Document {doc.doc_id} indexed."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/documents/{doc_id}/clauses", tags=["Clauses"])
async def add_clause(doc_id: str, clause: ClauseSchema):
    try:
        db.add_clause_to_document(doc_id, clause)
        return {"status": "success", "message": f"Clause {clause.clause_id} added to {doc_id}."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/documents/{doc_id}/graph", tags=["Analysis"])
async def get_graph(doc_id: str):
    """
    Returns the graph structure (Document -> Clauses -> Terms)
    """
    data = db.get_document_graph(doc_id)
    if not data:
        raise HTTPException(status_code=404, detail="Document not found")

    return {"graph_data": data}