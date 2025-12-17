"""
Clause Segmentation Service

Identifies and extracts clauses from legal documents.
Document-type agnostic - adapts to different document types (M&A, Venture Capital, Commercial, etc.).
"""

import re
from typing import List, Dict, Any, Optional, Tuple
from config.schemas import Clause
from config.document_type_repository import get_document_config, DocumentCategory
import logging
import uuid

logger = logging.getLogger(__name__)


class ClauseSegmentationService:
    """
    Service for segmenting documents into clauses.
    
    Document-type agnostic - adapts to different document types:
    - M&A: Indemnity, Survival, Escrow, etc.
    - Venture Capital: Investment, Valuation, Vesting, Conversion, etc.
    - Commercial: Payment, Delivery, Termination, etc.
    - Employment: Compensation, Benefits, Termination, etc.
    """
    
    # Universal clause patterns (work across document types)
    UNIVERSAL_PATTERNS = {
        "governing_law": [
            r"governing.*law",
            r"choice.*law",
            r"jurisdiction",
            r"venue",
            r"applicable.*law"
        ],
        "dispute_resolution": [
            r"dispute.*resolution",
            r"arbitration",
            r"mediation",
            r"litigation"
        ],
        "termination": [
            r"termination",
            r"expiration",
            r"end.*agreement",
            r"cancel.*agreement"
        ],
        "payment": [
            r"payment",
            r"purchase.*price",
            r"consideration",
            r"compensation"
        ]
    }
    
    # M&A-specific clause patterns
    MNA_PATTERNS = {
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
        ]
    }
    
    # Venture Capital-specific clause patterns
    VC_PATTERNS = {
        "investment": [
            r"investment",
            r"investment.*amount",
            r"purchase.*shares",
            r"subscription"
        ],
        "valuation": [
            r"valuation",
            r"pre.*money",
            r"post.*money",
            r"price.*share"
        ],
        "liquidation_preference": [
            r"liquidation.*preference",
            r"preference.*multiple",
            r"preference.*amount"
        ],
        "conversion": [
            r"conversion",
            r"convertible",
            r"conversion.*ratio",
            r"automatic.*conversion"
        ],
        "vesting": [
            r"vesting",
            r"vest.*schedule",
            r"vest.*period",
            r"cliff"
        ],
        "board": [
            r"board.*directors",
            r"board.*composition",
            r"board.*seats",
            r"observer"
        ],
        "anti_dilution": [
            r"anti.*dilution",
            r"weighted.*average",
            r"full.*ratchet"
        ],
        "option_pool": [
            r"option.*pool",
            r"equity.*incentive",
            r"reserved.*shares"
        ]
    }
    
    # Combined clause patterns (will be built dynamically)
    CLAUSE_PATTERNS = {}
    
    def __init__(self):
        """Initialize clause segmentation service"""
        # Start with universal patterns
        self.CLAUSE_PATTERNS = self.UNIVERSAL_PATTERNS.copy()
        # Compile regex patterns for performance
        self._compile_patterns()
    
    def _compile_patterns(self):
        """Compile regex patterns for performance"""
        self.compiled_patterns = {
            clause_type: [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
            for clause_type, patterns in self.CLAUSE_PATTERNS.items()
        }
    
    def set_document_type(self, document_type: Optional[str] = None, document_title: Optional[str] = None):
        """
        Adapt clause patterns based on document type using repository.
        
        Args:
            document_type: Document type (LOI, SPA, Term Sheet, etc.)
            document_title: Optional document title for better detection
        """
        # Reset to universal patterns
        self.CLAUSE_PATTERNS = self.UNIVERSAL_PATTERNS.copy()
        
        # Use document type repository to detect category
        doc_config = get_document_config(document_title=document_title, document_type=document_type)
        
        if doc_config:
            category = doc_config.category
            logger.info(f"Detected document category: {category.value} for '{document_title or document_type}'")
            
            if category == DocumentCategory.VENTURE_CAPITAL:
                self.CLAUSE_PATTERNS.update(self.VC_PATTERNS)
                logger.info("Using Venture Capital-specific clause patterns")
            elif category == DocumentCategory.MA:
                self.CLAUSE_PATTERNS.update(self.MNA_PATTERNS)
                logger.info("Using M&A-specific clause patterns")
            elif category == DocumentCategory.IMMIGRATION:
                # Immigration documents may have different clause patterns
                logger.info("Using universal clause patterns for Immigration documents")
            else:
                logger.info(f"Using universal clause patterns for category: {category.value}")
        else:
            # Fallback to old logic if repository doesn't have a match
            if not document_type:
                self._compile_patterns()
                return
            
            doc_type_lower = document_type.lower()
            
            # Add M&A patterns
            if "loi" in doc_type_lower or "spa" in doc_type_lower or "purchase agreement" in doc_type_lower or "m&a" in doc_type_lower:
                self.CLAUSE_PATTERNS.update(self.MNA_PATTERNS)
                logger.info("Using M&A-specific clause patterns (fallback)")
            
            # Add Venture Capital patterns
            elif "term sheet" in doc_type_lower or "venture" in doc_type_lower or "seed" in doc_type_lower or "series" in doc_type_lower:
                self.CLAUSE_PATTERNS.update(self.VC_PATTERNS)
                logger.info("Using Venture Capital-specific clause patterns (fallback)")
        
        # Recompile patterns
        self._compile_patterns()
    
    def extract_clauses(
        self,
        document_content: str,
        document_id: str,
        document_type: Optional[str] = None
    ) -> List[Clause]:
        """
        Extract clauses from document content.
        
        Adapts to document type to extract relevant clauses:
        - M&A documents: Indemnity, Survival, Escrow, etc.
        - Venture Capital: Investment, Valuation, Vesting, etc.
        - Other documents: Universal clauses (Governing Law, Payment, etc.)
        
        Args:
            document_content: Full document text
            document_id: Document identifier
            document_type: Optional document type for pattern adaptation
        
        Returns:
            List of Clause objects
        """
        logger.info(f"Extracting clauses from document: {document_id} (type: {document_type or 'unknown'})")
        
        # Adapt patterns to document type (using repository)
        # Note: document_title not available here, but document_type should be sufficient
        self.set_document_type(document_type=document_type)
        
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
        
        # If no clauses found with patterns, extract all sections as generic clauses
        if len(clauses) == 0 and len(sections) > 0:
            logger.info("No pattern-matched clauses found. Extracting all sections as generic clauses.")
            for section_idx, (section_text, start_pos, end_pos) in enumerate(sections):
                if len(section_text.strip()) > 100:  # Minimum length
                    clause = self._create_clause(
                        section_text=section_text,
                        clause_type="general",
                        document_id=document_id,
                        start_pos=start_pos,
                        end_pos=end_pos,
                        section_index=section_idx
                    )
                    if clause:
                        clauses.append(clause)
        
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
        
        # Pattern for section headers - More lenient to handle OCR errors
        section_patterns = [
            r'\n\s*(?:SECTION|ARTICLE|Section|Article|SECTI0N|ARTICL|Secti0n)\s+[IVX\d]+[.:]\s+[A-Z][^\n]*\n',  # SECTION I: Title (with OCR errors)
            r'\n\s*\d+[.)]\s+[A-Z][^\n]{5,}\n',  # 1. Title (more lenient)
            r'\n\s*[a-z][.)]\s+[A-Z][^\n]{5,}\n',  # a. Title
            r'\n\s*\([a-z\d]+\)\s+[A-Z][^\n]{5,}\n',  # (a) Title
            r'\n\s*\d+\.\s+[A-Z][^\n]{5,}\n',  # 1. Title (with period)
            r'\n\s*\d+\s+[A-Z][^\n]{5,}\n',  # 1 Title (without punctuation - OCR error)
            r'\n\s*[A-Z][A-Z\s]{3,}:\s*\n',  # ALL CAPS HEADER: (for definitions sections)
        ]
        
        # Find all section boundaries
        boundaries = [0]  # Start with beginning of document
        
        for pattern in section_patterns:
            for match in re.finditer(pattern, content, re.IGNORECASE):
                boundaries.append(match.start())
        
        # Also look for common legal document markers that might be missed
        # Look for numbered items at start of lines (more lenient)
        numbered_pattern = r'\n\s*(\d{1,2})[.)\s]+([A-Z][^\n]{10,})'
        for match in re.finditer(numbered_pattern, content):
            # Check if this looks like a section header (capitalized, reasonable length)
            potential_title = match.group(2).strip()
            if len(potential_title) > 10 and len(potential_title) < 200:
                boundaries.append(match.start())
        
        boundaries.append(len(content))  # End with end of document
        boundaries = sorted(set(boundaries))  # Remove duplicates and sort
        
        # Create sections
        for i in range(len(boundaries) - 1):
            start = boundaries[i]
            end = boundaries[i + 1]
            section_text = content[start:end].strip()
            
            # More lenient minimum length - accept shorter sections too
            if section_text and len(section_text) > 30:  # Reduced from 50 to 30
                sections.append((section_text, start, end))
        
        # If no sections found, split by double newlines or page breaks
        if not sections or len(sections) < 3:
            logger.debug("Few sections found with patterns, trying alternative splitting")
            # Split by double newlines
            alt_sections = re.split(r'\n\n+', content)
            current_pos = 0
            for alt_section in alt_sections:
                alt_section = alt_section.strip()
                if alt_section and len(alt_section) > 100:  # Minimum length for alternative
                    start_pos = content.find(alt_section, current_pos)
                    if start_pos != -1:
                        end_pos = start_pos + len(alt_section)
                        sections.append((alt_section, start_pos, end_pos))
                        current_pos = end_pos
        
        # If still no sections found, treat entire document as one section
        if not sections:
            logger.warning("No sections found, treating entire document as one clause")
            sections.append((content, 0, len(content)))
        
        logger.debug(f"Split document into {len(sections)} potential sections")
        return sections
    
    def _classify_clause_type(self, section_text: str) -> Optional[str]:
        """
        Classify clause type based on content.
        
        Args:
            section_text: Section text to classify
        
        Returns:
            Clause type or None if no match found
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

