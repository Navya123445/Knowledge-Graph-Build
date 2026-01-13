"""
Reference Document Service

Manages reference SPA documents for few-shot learning.
Combines repository (storage) and service (operations) in one file.
"""

import logging
import json
from typing import Dict, Any, Optional, List
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, asdict
import hashlib

logger = logging.getLogger(__name__)


@dataclass
class ReferenceDocument:
    """Reference document metadata"""
    document_id: str
    file_path: str
    document_type: str  # "SPA", "NDA", etc.
    title: str
    jurisdiction: Optional[str] = None
    deal_type: Optional[str] = None
    complexity_level: Optional[str] = None  # "simple", "medium", "complex"
    date: Optional[str] = None
    quality_score: Optional[float] = None  # Legal expert review score (0-1)
    expert_approved: bool = False
    metadata: Optional[Dict[str, Any]] = None
    created_at: str = ""
    updated_at: str = ""
    schema_version: Optional[str] = None  # Schema version this document contributed to


class ReferenceDocumentService:
    """
    Service for managing reference documents.
    
    Provides:
    - Upload and validation
    - Categorization by deal characteristics
    - Link to extraction schemas
    - Quality management
    """
    
    def __init__(self, storage_path: Optional[str] = None):
        """
        Initialize reference document service.
        
        Args:
            storage_path: Path to storage directory (default: config/reference_documents/)
        """
        if storage_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            storage_path = project_root / "contexual_intelligence" / "config" / "reference_documents"
        
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        
        # Subdirectories
        self.spa_path = self.storage_path / "spa_references"
        self.spa_path.mkdir(parents=True, exist_ok=True)
        
        # Metadata file
        self.metadata_file = self.storage_path / "reference_documents_metadata.json"
        
        # Load existing metadata
        self.documents: Dict[str, ReferenceDocument] = {}
        self._load_metadata()
        
        logger.info(f"Reference Document Service initialized at {self.storage_path}")
    
    def _load_metadata(self) -> None:
        """Load metadata from file"""
        if self.metadata_file.exists():
            try:
                with open(self.metadata_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for doc_id, doc_data in data.get("documents", {}).items():
                        self.documents[doc_id] = ReferenceDocument(**doc_data)
                logger.info(f"Loaded {len(self.documents)} reference documents")
            except Exception as e:
                logger.warning(f"Error loading metadata: {e}")
    
    def _save_metadata(self) -> None:
        """Save metadata to file"""
        try:
            data = {
                "version": "1.0",
                "last_updated": datetime.now().isoformat(),
                "documents": {
                    doc_id: asdict(doc) for doc_id, doc in self.documents.items()
                }
            }
            with open(self.metadata_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error saving metadata: {e}")
    
    def add_reference_document(
        self,
        file_path: str,
        document_type: str = "SPA",
        title: Optional[str] = None,
        jurisdiction: Optional[str] = None,
        deal_type: Optional[str] = None,
        complexity_level: Optional[str] = None,
        date: Optional[str] = None,
        quality_score: Optional[float] = None,
        expert_approved: bool = False,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ReferenceDocument:
        """
        Add a reference document to the repository.
        
        Args:
            file_path: Path to document file
            document_type: Type of document (SPA, NDA, etc.)
            title: Document title
            jurisdiction: Legal jurisdiction
            deal_type: Type of deal (M&A, venture capital, etc.)
            complexity_level: Complexity level (simple, medium, complex)
            date: Document date
            quality_score: Quality score from legal expert (0-1)
            expert_approved: Whether document has been approved by legal expert
            metadata: Additional metadata
        
        Returns:
            ReferenceDocument instance
        """
        # Generate document ID from file path hash
        file_path_str = str(file_path)
        doc_id = hashlib.md5(file_path_str.encode()).hexdigest()[:16]
        
        # Copy file to repository if not already there
        source_path = Path(file_path)
        if document_type == "SPA":
            target_path = self.spa_path / f"{doc_id}_{source_path.name}"
        else:
            target_path = self.storage_path / f"{doc_id}_{source_path.name}"
        
        if source_path.exists() and not target_path.exists():
            import shutil
            shutil.copy2(source_path, target_path)
            logger.info(f"Copied reference document to {target_path}")
        
        # Create reference document
        ref_doc = ReferenceDocument(
            document_id=doc_id,
            file_path=str(target_path),
            document_type=document_type,
            title=title or source_path.stem,
            jurisdiction=jurisdiction,
            deal_type=deal_type,
            complexity_level=complexity_level,
            date=date,
            quality_score=quality_score,
            expert_approved=expert_approved,
            metadata=metadata or {},
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )
        
        self.documents[doc_id] = ref_doc
        self._save_metadata()
        
        logger.info(f"Added reference document: {doc_id} ({title})")
        return ref_doc
    
    def upload_reference_document(
        self,
        file_path: str,
        document_type: str = "SPA",
        metadata: Optional[Dict[str, Any]] = None
    ) -> ReferenceDocument:
        """
        Upload a reference document (convenience method).
        
        Args:
            file_path: Path to document file
            document_type: Type of document
            metadata: Optional metadata (jurisdiction, deal_type, etc.)
        
        Returns:
            ReferenceDocument instance
        """
        metadata = metadata or {}
        return self.add_reference_document(
            file_path=file_path,
            document_type=document_type,
            title=metadata.get("title"),
            jurisdiction=metadata.get("jurisdiction"),
            deal_type=metadata.get("deal_type"),
            complexity_level=metadata.get("complexity_level"),
            date=metadata.get("date"),
            quality_score=metadata.get("quality_score"),
            expert_approved=metadata.get("expert_approved", False),
            metadata=metadata
        )
    
    def get_reference_document(self, document_id: str) -> Optional[ReferenceDocument]:
        """Get reference document by ID"""
        return self.documents.get(document_id)
    
    def list_reference_documents(
        self,
        document_type: Optional[str] = None,
        expert_approved_only: bool = False
    ) -> List[ReferenceDocument]:
        """
        List reference documents with optional filtering.
        
        Args:
            document_type: Filter by document type
            expert_approved_only: Only return expert-approved documents
        
        Returns:
            List of ReferenceDocument instances
        """
        docs = list(self.documents.values())
        
        if document_type:
            docs = [d for d in docs if d.document_type == document_type]
        
        if expert_approved_only:
            docs = [d for d in docs if d.expert_approved]
        
        return docs
    
    def update_quality_score(
        self,
        document_id: str,
        quality_score: float,
        expert_approved: bool = False
    ) -> bool:
        """
        Update quality score and approval status.
        
        Args:
            document_id: Document ID
            quality_score: Quality score (0-1)
            expert_approved: Whether approved by expert
        
        Returns:
            True if updated, False if document not found
        """
        if document_id not in self.documents:
            return False
        
        self.documents[document_id].quality_score = quality_score
        self.documents[document_id].expert_approved = expert_approved
        self.documents[document_id].updated_at = datetime.now().isoformat()
        self._save_metadata()
        
        logger.info(f"Updated quality score for {document_id}: {quality_score}")
        return True
    
    def get_document_content(self, document_id: str) -> Optional[str]:
        """
        Get document content as text.
        
        For PDF files, parses the PDF to extract text.
        For text files, reads directly.
        
        Args:
            document_id: Document ID
        
        Returns:
            Document content or None if not found
        """
        doc = self.documents.get(document_id)
        if not doc:
            return None
        
        file_path = Path(doc.file_path)
        if not file_path.exists():
            logger.warning(f"Reference document file not found: {file_path}")
            return None
        
        # Check if it's a PDF
        if file_path.suffix.lower() == '.pdf':
            # Parse PDF using document ingestion service
            try:
                from contexual_intelligence.services.ingestion.document_ingestion_service import DocumentIngestionService
                ingestion_service = DocumentIngestionService()
                content, metadata = ingestion_service._parse_pdf(str(file_path))
                return content
            except Exception as e:
                logger.error(f"Error parsing PDF reference document: {e}")
                return None
        else:
            # Read text file directly
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    return f.read()
            except Exception as e:
                logger.error(f"Error reading reference document: {e}")
                return None
    
    def validate_reference_document(self, document_id: str) -> Dict[str, Any]:
        """
        Validate a reference document (check file exists, content readable).
        
        Args:
            document_id: Document ID
        
        Returns:
            Validation result dictionary
        """
        doc = self.get_reference_document(document_id)
        if not doc:
            return {
                "valid": False,
                "error": "Document not found"
            }
        
        file_path = Path(doc.file_path)
        if not file_path.exists():
            return {
                "valid": False,
                "error": "File not found"
            }
        
        content = self.get_document_content(document_id)
        if not content:
            return {
                "valid": False,
                "error": "Cannot read file content"
            }
        
        return {
            "valid": True,
            "document_id": document_id,
            "file_size": file_path.stat().st_size,
            "content_length": len(content),
            "file_path": str(file_path)
        }
    
    def get_reference_spas(
        self,
        expert_approved_only: bool = True,
        min_quality_score: Optional[float] = None
    ) -> List[ReferenceDocument]:
        """
        Get reference SPA documents.
        
        Args:
            expert_approved_only: Only return expert-approved documents
            min_quality_score: Minimum quality score threshold
        
        Returns:
            List of reference SPA documents
        """
        spas = self.list_reference_documents(
            document_type="SPA",
            expert_approved_only=expert_approved_only
        )
        
        if min_quality_score is not None:
            spas = [s for s in spas if s.quality_score and s.quality_score >= min_quality_score]
        
        return spas
    
    def approve_document(
        self,
        document_id: str,
        quality_score: float,
        expert_name: Optional[str] = None
    ) -> bool:
        """
        Approve a document after legal expert review.
        
        Args:
            document_id: Document ID
            quality_score: Quality score (0-1)
            expert_name: Name of reviewing expert
        
        Returns:
            True if approved, False if document not found
        """
        success = self.update_quality_score(
            document_id=document_id,
            quality_score=quality_score,
            expert_approved=True
        )
        
        if success and expert_name:
            doc = self.get_reference_document(document_id)
            if doc:
                doc.metadata = doc.metadata or {}
                doc.metadata["expert_reviewer"] = expert_name
                doc.metadata["review_date"] = doc.updated_at
                self._save_metadata()
        
        logger.info(f"Document {document_id} approved by {expert_name or 'expert'}")
        return success
    
    def get_summary(self) -> Dict[str, Any]:
        """Get repository summary"""
        total = len(self.documents)
        approved = sum(1 for d in self.documents.values() if d.expert_approved)
        spa_count = sum(1 for d in self.documents.values() if d.document_type == "SPA")
        
        return {
            "total_documents": total,
            "expert_approved": approved,
            "spa_count": spa_count,
            "storage_path": str(self.storage_path),
            "documents": [
                {
                    "document_id": doc.document_id,
                    "title": doc.title,
                    "type": doc.document_type,
                    "expert_approved": doc.expert_approved,
                    "quality_score": doc.quality_score
                }
                for doc in self.documents.values()
            ]
        }

