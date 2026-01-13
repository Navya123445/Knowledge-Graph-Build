"""
Document Ingestion Module

Handles document ingestion for LOI → SPA workflow:
- PDF parsing and text extraction
- Document classification (LOI vs SPA)
- Clause segmentation for indemnity-related sections
"""

from contexual_intelligence.services.ingestion.document_ingestion_service import DocumentIngestionService
from contexual_intelligence.services.ingestion.clause_segmentation import ClauseSegmentationService

__all__ = [
    "DocumentIngestionService",
    "ClauseSegmentationService"
]
