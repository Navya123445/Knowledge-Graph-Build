"""
Clause Segmentation Service

Identifies and extracts indemnity-related clauses from LOI and SPA documents.
Focuses on the LOI → SPA indemnity workflow.
"""

import re
from typing import List, Dict, Any, Optional, Tuple
from config.schemas import Clause
import logging
import uuid

logger = logging.getLogger(__name__)


class ClauseSegmentationService:
    """
    Service for segmenting documents into indemnity-related clauses.
    
    Identifies:
    - Indemnity clauses
    - Limitations of liability
    - Survival clauses
    - Escrow clauses
    - Dispute resolution clauses
    """
    
    # Clause type patterns (keywords to identify clause types)
    CLAUSE_PATTERNS = {
        "indemnification": [
            r"indemnif",
            r"indemnity",
            r"hold harmless",
            r"defend and indemnify",
            r"breach of representation"
        ],
        "limitations": [
            r"limitation.*liability",
            r"cap.*liability",
            r"maximum.*liability",
            r"liability.*cap",
            r"exclusive.*remedy"
        ],
        "survival": [
            r"survival",
            r"survive.*closing",
            r"survive.*closing date",
            r"expiration.*representation",
            r"period.*survival"
        ],
        "escrow": [
            r"escrow",
            r"holdback",
            r"escrow.*amount",
            r"escrow.*fund",
            r"escrow.*holdback"
        ],
        "dispute_resolution": [
            r"dispute.*resolution",
            r"arbitration",
            r"governing.*law",
            r"jurisdiction",
            r"venue",
            r"choice.*law"
        ]
    }
    
    def __init__(self):
        """Initialize clause segmentation service"""
        # Compile regex patterns for performance
        self.compiled_patterns = {
            clause_type: [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
            for clause_type, patterns in self.CLAUSE_PATTERNS.items()
        }
    
    def extract_clauses(
        self,
        document_content: str,
        document_id: str
    ) -> List[Clause]:
        """
        Extract indemnity-related clauses from document content.
        
        Args:
            document_content: Full document text
            document_id: Document identifier
        
        Returns:
            List of Clause objects
        """
        logger.info(f"Extracting clauses from document: {document_id}")
        
        # Split document into potential clause sections
        sections = self._split_into_sections(document_content)
        
        clauses = []
        for section_idx, (section_text, start_pos, end_pos) in enumerate(sections):
            # Classify section
            clause_type = self._classify_clause_type(section_text)
            
            if clause_type:
                # Extract clause
                clause = self._create_clause(
                    section_text=section_text,
                    clause_type=clause_type,
                    document_id=document_id,
                    start_pos=start_pos,
                    end_pos=end_pos,
                    section_index=section_idx
                )
                
                if clause:
                    clauses.append(clause)
                    logger.debug(f"Extracted {clause_type} clause: {clause.title[:50]}...")
        
        logger.info(f"Extracted {len(clauses)} clauses from document {document_id}")
        return clauses
    
    def _split_into_sections(self, content: str) -> List[Tuple[str, int, int]]:
        """
        Split document into potential clause sections.
        
        Uses common legal document patterns:
        - Numbered sections (1., 2., etc.)
        - Lettered sections (a., b., etc.)
        - Section headers (SECTION, ARTICLE, etc.)
        
        Args:
            content: Document content
        
        Returns:
            List of tuples: (section_text, start_pos, end_pos)
        """
        sections = []
        
        # Pattern for section headers
        section_patterns = [
            r'\n\s*(?:SECTION|ARTICLE|Section|Article)\s+[IVX\d]+[.:]\s+[A-Z][^\n]*\n',  # SECTION I: Title
            r'\n\s*\d+[.)]\s+[A-Z][^\n]*\n',  # 1. Title
            r'\n\s*[a-z][.)]\s+[A-Z][^\n]*\n',  # a. Title
            r'\n\s*\([a-z\d]+\)\s+[A-Z][^\n]*\n',  # (a) Title
        ]
        
        # Find all section boundaries
        boundaries = [0]  # Start with beginning of document
        
        for pattern in section_patterns:
            for match in re.finditer(pattern, content):
                boundaries.append(match.start())
        
        boundaries.append(len(content))  # End with end of document
        boundaries = sorted(set(boundaries))  # Remove duplicates and sort
        
        # Create sections
        for i in range(len(boundaries) - 1):
            start = boundaries[i]
            end = boundaries[i + 1]
            section_text = content[start:end].strip()
            
            if section_text and len(section_text) > 50:  # Minimum section length
                sections.append((section_text, start, end))
        
        # If no sections found, treat entire document as one section
        if not sections:
            sections.append((content, 0, len(content)))
        
        return sections
    
    def _classify_clause_type(self, section_text: str) -> Optional[str]:
        """
        Classify clause type based on content.
        
        Args:
            section_text: Section text to classify
        
        Returns:
            Clause type or None if not indemnity-related
        """
        # Check each clause type pattern
        for clause_type, patterns in self.compiled_patterns.items():
            for pattern in patterns:
                if pattern.search(section_text):
                    return clause_type
        
        return None
    
    def _create_clause(
        self,
        section_text: str,
        clause_type: str,
        document_id: str,
        start_pos: int,
        end_pos: int,
        section_index: int
    ) -> Optional[Clause]:
        """
        Create a Clause object from section text.
        
        Args:
            section_text: Section text
            clause_type: Classified clause type
            document_id: Document identifier
            start_pos: Start position in document
            end_pos: End position in document
            section_index: Section index
        
        Returns:
            Clause object or None if invalid
        """
        # Extract title (first line or first sentence)
        lines = section_text.split('\n')
        title = lines[0].strip() if lines else f"{clause_type.title()} Clause"
        
        # Limit title length
        if len(title) > 200:
            title = title[:197] + "..."
        
        # Clean content
        content = section_text.strip()
        
        # Estimate page numbers (rough estimate: 2500 chars per page)
        start_page = (start_pos // 2500) + 1
        end_page = (end_pos // 2500) + 1
        
        try:
            clause = Clause(
                id=f"clause_{uuid.uuid4().hex[:8]}",
                title=title,
                content=content,
                clause_type=clause_type,
                start_page=start_page,
                end_page=end_page
            )
            
            return clause
            
        except Exception as e:
            logger.error(f"Error creating clause: {e}")
            return None
    
    def find_indemnity_sections(self, document_content: str) -> List[Dict[str, Any]]:
        """
        Find all indemnity-related sections in document.
        
        Args:
            document_content: Document content
        
        Returns:
            List of section dictionaries with type and content
        """
        sections = self._split_into_sections(document_content)
        indemnity_sections = []
        
        for section_text, start_pos, end_pos in sections:
            clause_type = self._classify_clause_type(section_text)
            
            if clause_type:
                indemnity_sections.append({
                    "type": clause_type,
                    "content": section_text[:500],  # First 500 chars
                    "start_pos": start_pos,
                    "end_pos": end_pos,
                    "length": len(section_text)
                })
        
        return indemnity_sections

