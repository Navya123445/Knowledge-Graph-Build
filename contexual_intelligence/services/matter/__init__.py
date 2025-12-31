"""
Matter Service Module

Handles matter management, document management, and matter-related operations.
"""

from services.matter.matter_service import MatterService
from services.matter.document_service import DocumentService

__all__ = [
    "MatterService",
    "DocumentService"
]

