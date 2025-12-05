from typing import List, Optional
from pydantic import BaseModel, Field

class TermSchema(BaseModel):
    name: str = Field(..., description="The defined term, e.g., 'Confidential Information'")
    definition: Optional[str] = Field(None, description="The specific definition text")

class ClauseSchema(BaseModel):
    clause_id: str = Field(..., description="Unique internal ID for the clause")
    text: str = Field(..., description="The full text of the clause")
    type: str = Field(..., description="Type of clause, e.g., 'Indemnity', 'Termination'")
    terms: List[TermSchema] = []

class DocumentSchema(BaseModel):
    doc_id: str = Field(..., description="Unique Document ID (e.g., contract reference number)")
    title: str = Field(..., description="Title of the legal document")
    client: str = Field(..., description="Client name")
    execution_date: str