"""
Data Models for Contextual Intelligence System

This module defines all Pydantic models used throughout the system.
These models provide:
- Type safety and validation
- Data serialization/deserialization
- Clear data contracts between components
- Documentation through type hints
"""

from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any, Union
from datetime import datetime
from enum import Enum
import uuid


# ============================================================================
# Enums
# ============================================================================

class DocumentType(str, Enum):
    """Document source types"""
    PDF = "pdf"
    WORD = "word"
    EMAIL = "email"
    EXCEL = "excel"
    OTHER = "other"


class EntityType(str, Enum):
    """Types of entities that can be extracted from documents"""
    PARTY = "party"
    PERSON = "person"
    ORGANIZATION = "organization"
    DATE = "date"
    AMOUNT = "amount"
    JURISDICTION = "jurisdiction"
    CASE_NUMBER = "case_number"
    CLAUSE = "clause"
    CONTRACT_TERM = "contract_term"
    LEGAL_REFERENCE = "legal_reference"


class RiskSeverity(str, Enum):
    """Risk severity levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RiskCategory(str, Enum):
    """Risk categories"""
    LEGAL = "legal"
    FINANCIAL = "financial"
    COMPLIANCE = "compliance"
    OPERATIONAL = "operational"
    REPUTATIONAL = "reputational"


# ============================================================================
# Core Document Models
# ============================================================================

class Document(BaseModel):
    """
    Core document model representing any ingested document.
    
    This is the primary data structure for documents in the system.
    Used by:
    - Document ingestion services
    - Metadata extraction
    - Vector storage
    - Context generation
    
    Example:
        doc = Document(
            id="doc_123",
            title="Contract Agreement",
            content="Full text content...",
            source_type=DocumentType.PDF
        )
    """
    id: str = Field(default_factory=lambda: f"doc_{uuid.uuid4().hex[:12]}")
    title: str
    content: str
    source_type: DocumentType
    file_path: Optional[str] = None
    url: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    entities: List['Entity'] = Field(default_factory=list)
    clauses: List['Clause'] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    matter_id: Optional[str] = None
    tenant_id: str = "default"
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
        use_enum_values = True
    
    @validator('content')
    def content_not_empty(cls, v):
        if not v or not v.strip():
            raise ValueError('Document content cannot be empty')
        return v


class Entity(BaseModel):
    """
    Extracted entity from a document.
    
    Represents named entities found in documents (people, organizations, dates, etc.)
    Used by:
    - Metadata extraction services
    - Entity recognition
    - Document indexing
    
    Example:
        entity = Entity(
            text="John Smith",
            type=EntityType.PERSON,
            start_pos=100,
            end_pos=110,
            confidence=0.95
        )
    """
    text: str
    type: EntityType
    start_pos: int
    end_pos: int
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    context: Optional[str] = None
    normalized_value: Optional[str] = None
    
    @validator('end_pos')
    def end_after_start(cls, v, values):
        if 'start_pos' in values and v <= values['start_pos']:
            raise ValueError('end_pos must be greater than start_pos')
        return v


class Clause(BaseModel):
    """
    Contract clause extracted from legal documents.
    
    Represents individual clauses in contracts or legal documents.
    Used by:
    - Clause extraction services
    - Contract analysis
    - Clause comparison
    
    Example:
        clause = Clause(
            id="clause_001",
            title="Termination Clause",
            content="Either party may terminate...",
            clause_type="termination"
        )
    """
    id: str = Field(default_factory=lambda: f"clause_{uuid.uuid4().hex[:8]}")
    title: str
    content: str
    clause_type: str  # e.g., "termination", "payment", "liability", "confidentiality"
    start_page: Optional[int] = None
    end_page: Optional[int] = None
    related_clauses: List[str] = Field(default_factory=list)
    
    @validator('clause_type')
    def validate_clause_type(cls, v):
        common_types = [
            "termination", "payment", "liability", "confidentiality",
            "indemnification", "warranty", "governing_law", "dispute_resolution"
        ]
        # Allow custom types but warn if not common
        return v.lower()


class Party(BaseModel):
    """
    Legal party or entity involved in a matter.
    
    Represents parties mentioned in legal documents (plaintiffs, defendants, clients, etc.)
    Used by:
    - Party extraction
    - ContextSheet generation
    - Matter management
    
    Example:
        party = Party(
            name="Acme Corporation",
            role="defendant",
            type="corporation"
        )
    """
    name: str
    role: str  # e.g., "plaintiff", "defendant", "client", "witness"
    type: str  # "individual", "corporation", "partnership", "llc"
    contact_info: Optional[Dict[str, str]] = None
    
    @validator('role')
    def validate_role(cls, v):
        common_roles = ["plaintiff", "defendant", "petitioner", "respondent", "client", "witness"]
        return v.lower()


class DecisionAtom(BaseModel):
    """
    Decision Atom - Smallest structured unit of a legal/business decision.
    
    These are Deal Facts extracted from documents (LOI, SPA, etc.).
    Used by:
    - Decision Atom extraction services
    - Matter Graph building
    - Draft generation
    - Policy compliance checking
    
    Example:
        atom = DecisionAtom(
            atom_id="atom_001",
            name="cap_percent",
            value=10.0,
            value_type="float",
            source_type="LOI",
            source_ref="loi_001",
            confidence_score=0.95,
            matter_id="matter_001"
        )
    """
    atom_id: str = Field(default_factory=lambda: f"atom_{uuid.uuid4().hex[:12]}")
    name: str  # TermType enum value (e.g., "cap_percent", "basket_type")
    value: Union[str, int, float, bool, List[Any]]  # The actual value
    value_type: str  # "float", "int", "string", "boolean", "list"
    source_type: str  # "LOI", "SPA", "User", "Playbook", "AI"
    source_ref: Optional[str] = None  # Reference to source document/clause
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    matter_id: Optional[str] = None
    clause_id: Optional[str] = None  # If derived from a clause
    tenant_id: str = "default"
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    
    @validator('name')
    def validate_name(cls, v):
        """
        Validate that name is a valid TermType.
        
        The system is DYNAMIC - it allows custom Decision Atom names
        that may not be in the predefined TermType enum. This enables
        the system to extract any legal terms found in documents,
        not just a fixed list.
        """
        from config.ontology_schema import TermType
        valid_names = [term.value for term in TermType]
        if v not in valid_names:
            # Allow custom names - system is flexible and dynamic
            # This enables extraction of Decision Atoms not in the predefined list
            pass
        return v
    
    @validator('value_type')
    def validate_value_type(cls, v):
        valid_types = ["float", "int", "string", "boolean", "list"]
        if v not in valid_types:
            raise ValueError(f'value_type must be one of {valid_types}')
        return v
    
    @validator('source_type')
    def validate_source_type(cls, v):
        valid_sources = ["LOI", "SPA", "User", "Playbook", "AI"]
        if v.upper() not in [s.upper() for s in valid_sources]:
            # Allow custom sources but warn
            pass
        return v.upper()


# ============================================================================
# Metadata Models
# ============================================================================

class Metadata(BaseModel):
    """
    Comprehensive metadata extracted from a document.
    
    Aggregates all extracted information about a document.
    Used by:
    - Metadata extraction services
    - Document indexing
    - Search and filtering
    
    Example:
        metadata = Metadata(
            document_id="doc_123",
            matter_id="matter_456",
            parties=[party1, party2],
            jurisdictions=["New York State Court"],
            dates=[datetime(2025, 1, 1)],
            amounts=[100000.00]
        )
    """
    document_id: str
    matter_id: Optional[str] = None
    parties: List[Party] = Field(default_factory=list)
    jurisdictions: List[str] = Field(default_factory=list)
    dates: List[datetime] = Field(default_factory=list)
    amounts: List[float] = Field(default_factory=list)
    case_numbers: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    custom_fields: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


# ============================================================================
# Vector Storage Models
# ============================================================================

class Chunk(BaseModel):
    """
    Document chunk for vector storage.
    
    Represents a portion of a document that will be stored in the vector database.
    Used by:
    - Document chunking services
    - Vector storage (Weaviate)
    - RAG retrieval
    
    Example:
        chunk = Chunk(
            id="chunk_001",
            document_id="doc_123",
            content="Text content of this chunk...",
            chunk_index=0,
            start_char=0,
            end_char=500
        )
    """
    id: str = Field(default_factory=lambda: f"chunk_{uuid.uuid4().hex[:12]}")
    document_id: str
    content: str
    chunk_index: int
    start_char: int
    end_char: int
    embedding: Optional[List[float]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    @validator('end_char')
    def end_after_start(cls, v, values):
        if 'start_char' in values and v <= values['start_char']:
            raise ValueError('end_char must be greater than start_char')
        return v


# ============================================================================
# Context Generation Models
# ============================================================================

class EconomicSummary(BaseModel):
    """
    Economic/financial summary extracted from documents.
    
    Represents financial information found in legal documents.
    Used by:
    - ContextSheet generation
    - Financial analysis
    - Risk assessment
    
    Example:
        economics = EconomicSummary(
            total_amount=1000000.00,
            currency="USD",
            payment_terms=["Net 30", "2% discount if paid within 10 days"]
        )
    """
    total_amount: Optional[float] = None
    currency: str = "USD"
    payment_terms: List[str] = Field(default_factory=list)
    financial_obligations: List[Dict[str, Any]] = Field(default_factory=list)
    
    @validator('currency')
    def validate_currency(cls, v):
        valid_currencies = ["USD", "EUR", "GBP", "JPY", "CAD", "AUD"]
        if v.upper() not in valid_currencies:
            # Allow custom currencies but warn
            pass
        return v.upper()


class Risk(BaseModel):
    """
    Identified risk from document analysis.
    
    Represents risks identified by LLM analysis of documents.
    Used by:
    - Risk identification services
    - ContextSheet generation
    - Risk reporting
    
    Example:
        risk = Risk(
            id="risk_001",
            title="High Liability Exposure",
            description="Contract contains unlimited liability clause...",
            severity=RiskSeverity.HIGH,
            category=RiskCategory.LEGAL
        )
    """
    id: str = Field(default_factory=lambda: f"risk_{uuid.uuid4().hex[:8]}")
    title: str
    description: str
    severity: Union[RiskSeverity, str] = RiskSeverity.MEDIUM
    category: Union[RiskCategory, str] = RiskCategory.LEGAL
    mitigation: Optional[str] = None
    source_document_id: Optional[str] = None
    
    @validator('severity')
    def validate_severity(cls, v):
        if isinstance(v, str):
            return v.lower()
        return v


class ContextSheet(BaseModel):
    """
    Generated context sheet for a legal matter.
    
    This is the main output of the context generation system.
    Aggregates all information about a matter into a structured summary.
    Used by:
    - ContextSheet generation service
    - Matter management
    - Legal research
    
    Example:
        context_sheet = ContextSheet(
            id="context_001",
            matter_id="matter_456",
            title="Matter Summary: Acme vs. Beta Corp",
            facts=["Fact 1", "Fact 2"],
            parties=[party1, party2]
        )
    """
    id: str = Field(default_factory=lambda: f"context_{uuid.uuid4().hex[:12]}")
    matter_id: str
    title: str
    facts: List[str] = Field(default_factory=list)
    parties: List[Party] = Field(default_factory=list)
    economics: Optional[EconomicSummary] = None
    key_dates: List[datetime] = Field(default_factory=list)
    risks: List[Risk] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    source_documents: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


# ============================================================================
# RAG and Query Models
# ============================================================================

class Citation(BaseModel):
    """
    Source citation for RAG results.
    
    Provides attribution for information retrieved from documents.
    Used by:
    - RAG engine
    - Context generation
    - Source attribution
    
    Example:
        citation = Citation(
            document_id="doc_123",
            document_title="Contract Agreement",
            page_number=5,
            excerpt="Payment terms are...",
            relevance_score=0.92
        )
    """
    document_id: str
    document_title: str
    page_number: Optional[int] = None
    chunk_id: Optional[str] = None
    excerpt: str
    relevance_score: float = Field(ge=0.0, le=1.0)


class RAGResult(BaseModel):
    """
    Result from a RAG (Retrieval Augmented Generation) query.
    
    Contains retrieved chunks and generated context.
    Used by:
    - RAG engine
    - Query services
    - LLM context provision
    
    Example:
        rag_result = RAGResult(
            query="What are the payment terms?",
            results=[chunk1, chunk2],
            context="Combined context from chunks...",
            sources=[citation1, citation2]
        )
    """
    query: str
    results: List[Chunk]
    context: str
    sources: List[Citation] = Field(default_factory=list)
    confidence_scores: List[float] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=datetime.now)
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    
    @validator('confidence_scores')
    def validate_confidence_scores(cls, v, values):
        if 'results' in values and len(v) != len(values['results']):
            raise ValueError('confidence_scores length must match results length')
        return v


# ============================================================================
# Forward References Resolution
# ============================================================================

# Update forward references
Document.model_rebuild()
ContextSheet.model_rebuild()
RAGResult.model_rebuild()

