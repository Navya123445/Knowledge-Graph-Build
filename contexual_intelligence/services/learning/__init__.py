"""
Learning Services Module

Provides few-shot learning capabilities for extraction and generation:
- Reference document management
- SPA analysis and pattern extraction
- Schema generation and validation
- Backward mapping (LOI → SPA)
"""

from services.learning.reference_document_service import ReferenceDocumentService, ReferenceDocument
from services.learning.spa_analysis_service import SPAAnalysisService, SPASection, SPAPattern, SPAAnalysisResult, LOISPAMapping, BackwardMappingResult
from services.learning.schema_service import SchemaService, ExtractionSchema, EntityType, RelationshipType

__all__ = [
    "ReferenceDocumentService",
    "ReferenceDocument",
    "SPAAnalysisService",
    "SPASection",
    "SPAPattern",
    "SPAAnalysisResult",
    "LOISPAMapping",
    "BackwardMappingResult",
    "SchemaService",
    "ExtractionSchema",
    "EntityType",
    "RelationshipType"
]

