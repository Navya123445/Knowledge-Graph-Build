"""
Document Ingestion Service for LOI → SPA Workflow

Focused on ingesting LOI and SPA documents with:
- PDF parsing (pdfplumber with PyPDF2 fallback)
- Document classification (LOI vs SPA vs other)
- Text extraction and cleaning
- Error handling for corrupted PDFs
"""

import os
import pdfplumber
import PyPDF2
from typing import Optional, Dict, Any, Tuple
from datetime import datetime
import uuid
import logging
import re
from config.schemas import Document, DocumentType
from services.generation.llm_service import LLMService
from config.settings import LLM_PROVIDER

logger = logging.getLogger(__name__)


class DocumentIngestionService:
    """
    Document ingestion service for LOI and SPA documents.
    
    Focused on the LOI → SPA indemnity workflow.
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None):
        """
        Initialize document ingestion service.
        
        Args:
            llm_service: Optional LLMService for document classification
        """
        self.llm_service = llm_service or LLMService()
    
    def ingest_document(
        self,
        file_path: str,
        matter_id: Optional[str] = None,
        tenant_id: str = "default"
    ) -> Document:
        """
        Ingest a document (primarily PDF for LOI/SPA).
        
        Args:
            file_path: Path to the document file
            matter_id: Optional matter ID
            tenant_id: Tenant/firm ID
        
        Returns:
            Document model with extracted content and classification
        
        Raises:
            FileNotFoundError: If file doesn't exist
            RuntimeError: If document parsing fails
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Document not found: {file_path}")
        
        file_name = os.path.basename(file_path)
        logger.info(f"Ingesting document: {file_name}")
        
        # Extract content from PDF
        content, metadata = self._parse_pdf(file_path)
        
        # Classify document type (LOI, SPA, or other)
        document_type = self._classify_document(content, file_name)
        metadata["classified_type"] = document_type
        
        # Clean and normalize text
        content = self._clean_text(content)
        
        # Extract file metadata
        file_stats = os.stat(file_path)
        
        # Create Document model
        document = Document(
            id=f"doc_{uuid.uuid4().hex[:12]}",
            title=file_name,
            content=content,
            source_type=DocumentType.PDF,
            file_path=file_path,
            metadata={
                **metadata,
                "file_size": file_stats.st_size,
                "file_modified": datetime.fromtimestamp(file_stats.st_mtime).isoformat(),
                "file_created": datetime.fromtimestamp(file_stats.st_ctime).isoformat(),
                "document_type": document_type
            },
            matter_id=matter_id,
            tenant_id=tenant_id
        )
        
        logger.info(f"Successfully ingested document: {file_name} (Type: {document_type})")
        return document
    
    def _parse_pdf(self, file_path: str) -> Tuple[str, Dict[str, Any]]:
        """
        Parse PDF document with error handling.
        
        Uses pdfplumber first (better text extraction), falls back to PyPDF2.
        
        Args:
            file_path: Path to PDF file
        
        Returns:
            Tuple of (content, metadata)
        
        Raises:
            RuntimeError: If both parsing methods fail
        """
        content_parts = []
        metadata = {
            "pages": 0,
            "parsing_method": None,
            "errors": []
        }
        
        # Try pdfplumber first (better for text extraction)
        try:
            with pdfplumber.open(file_path) as pdf:
                metadata["pages"] = len(pdf.pages)
                metadata["parsing_method"] = "pdfplumber"
                
                for i, page in enumerate(pdf.pages):
                    try:
                        text = page.extract_text()
                        if text and text.strip():
                            content_parts.append(f"--- Page {i+1} ---\n{text}\n")
                    except Exception as e:
                        logger.warning(f"Error extracting text from page {i+1}: {e}")
                        metadata["errors"].append(f"Page {i+1}: {str(e)}")
                
                content = "\n".join(content_parts)
                
                if not content.strip():
                    raise ValueError("No text extracted from PDF")
                
                logger.debug(f"Successfully parsed PDF with pdfplumber: {metadata['pages']} pages")
                return content, metadata
                
        except Exception as e:
            logger.warning(f"pdfplumber failed: {e}. Trying PyPDF2 fallback...")
            metadata["errors"].append(f"pdfplumber: {str(e)}")
        
        # Fallback to PyPDF2
        try:
            reader = PyPDF2.PdfReader(file_path)
            metadata["pages"] = len(reader.pages)
            metadata["parsing_method"] = "PyPDF2"
            
            for i, page in enumerate(reader.pages):
                try:
                    text = page.extract_text()
                    if text and text.strip():
                        content_parts.append(f"--- Page {i+1} ---\n{text}\n")
                except Exception as e:
                    logger.warning(f"Error extracting text from page {i+1}: {e}")
                    metadata["errors"].append(f"Page {i+1}: {str(e)}")
            
            content = "\n".join(content_parts)
            
            if not content.strip():
                raise ValueError("No text extracted from PDF with either method")
            
            logger.debug(f"Successfully parsed PDF with PyPDF2: {metadata['pages']} pages")
            return content, metadata
            
        except Exception as e2:
            error_msg = f"Failed to parse PDF with both methods. pdfplumber: {metadata['errors'][0] if metadata['errors'] else 'unknown'}, PyPDF2: {str(e2)}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
    
    def _classify_document(self, content: str, file_name: str) -> str:
        """
        Classify document type (LOI, SPA, or other).
        
        Uses LLM to classify based on content and filename.
        
        Args:
            content: Extracted document content
            file_name: Document filename
        
        Returns:
            Document type: "LOI", "SPA", or "other"
        """
        # Quick filename-based classification first
        file_lower = file_name.lower()
        if "loi" in file_lower or "letter of intent" in file_lower:
            logger.debug("Classified as LOI based on filename")
            return "LOI"
        if "spa" in file_lower or "sale and purchase" in file_lower or "purchase agreement" in file_lower:
            logger.debug("Classified as SPA based on filename")
            return "SPA"
        
        # Use LLM for content-based classification
        try:
            # Take first 2000 characters for classification
            content_sample = content[:2000]
            
            prompt = f"""Classify this legal document. You must respond with ONLY one word: either "LOI", "SPA", or "other".

Filename: {file_name}

Content sample:
{content_sample}

Based on the filename and content, classify this document. Respond with ONLY the classification word (LOI, SPA, or other):"""
            
            response = self.llm_service.generate_text(prompt, max_tokens=5)
            classification = response.strip().upper()
            
            # Clean up response (remove any punctuation, extra words)
            classification = re.sub(r'[^A-Z]', '', classification)
            
            # Validate response
            if classification in ["LOI", "SPA", "OTHER"]:
                if classification == "OTHER":
                    classification = "other"
                logger.debug(f"LLM classified document as: {classification}")
                return classification
            else:
                logger.warning(f"Unexpected LLM classification: '{classification}'. Defaulting to 'other'")
                return "other"
                
        except Exception as e:
            logger.warning(f"LLM classification failed: {e}. Defaulting to 'other'")
            return "other"
    
    def _clean_text(self, text: str) -> str:
        """
        Clean and normalize extracted text.
        
        Args:
            text: Raw extracted text
        
        Returns:
            Cleaned text
        """
        # Remove excessive whitespace
        text = re.sub(r'\n{3,}', '\n\n', text)  # Max 2 newlines
        text = re.sub(r' {2,}', ' ', text)  # Max 1 space
        
        # Remove page markers if they're just "--- Page X ---"
        text = re.sub(r'^--- Page \d+ ---\s*$', '', text, flags=re.MULTILINE)
        
        # Normalize unicode characters
        text = text.replace('\u2019', "'")  # Right single quotation mark
        text = text.replace('\u201c', '"')  # Left double quotation mark
        text = text.replace('\u201d', '"')  # Right double quotation mark
        text = text.replace('\u2013', '-')  # En dash
        text = text.replace('\u2014', '--')  # Em dash
        
        # Remove control characters
        text = ''.join(char for char in text if ord(char) >= 32 or char in '\n\t')
        
        return text.strip()

