"""
SPA Analysis Service

Combined service for analyzing reference SPAs:
- SPA structure and pattern extraction
- Backward mapping (LOI → SPA content)

Identifies common document structure, legal language patterns, and variations.
Maps LOI information to SPA sections.
"""

import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
from contexual_intelligence.services.learning.reference_document_service import ReferenceDocumentService

logger = logging.getLogger(__name__)


@dataclass
class SPASection:
    """SPA section definition"""
    section_number: str
    title: str
    content: str
    is_boilerplate: bool = False
    deal_specific_indicators: List[str] = None  # What makes it deal-specific


@dataclass
class SPAPattern:
    """Legal language pattern found in SPAs"""
    pattern_type: str  # "standard_phrase", "definition", "cross_reference"
    pattern_text: str
    frequency: int
    variations: List[str] = None


@dataclass
class SPAAnalysisResult:
    """Complete SPA analysis result"""
    document_id: str
    sections: List[SPASection]
    patterns: List[SPAPattern]
    common_structure: Dict[str, Any]
    standard_language: List[str]
    deal_specific_content: List[str]
    metadata: Dict[str, Any]


@dataclass
class LOISPAMapping:
    """Mapping from LOI information to SPA content"""
    spa_section: str  # SPA section number/title
    loi_sources: List[str]  # LOI clauses/fields that provide this content
    calculation_required: bool  # Whether calculation/derivation is needed
    is_boilerplate: bool  # Whether this is standard boilerplate
    extraction_patterns: List[str]  # Patterns to extract from LOI
    derivation_rules: Optional[Dict[str, Any]] = None  # Rules for calculation


@dataclass
class BackwardMappingResult:
    """Complete backward mapping result"""
    document_id: str
    mappings: List[LOISPAMapping]
    coverage: float  # % of SPA sections mapped to LOI sources
    metadata: Dict[str, Any]


class SPAAnalysisService:
    """
    Combined service for SPA analysis and backward mapping.
    
    Provides:
    - SPA structure analysis (sections, patterns, standard language)
    - Backward mapping (LOI → SPA content mapping)
    """
    
    def __init__(
        self,
        repository: Optional[ReferenceDocumentService] = None
    ):
        """
        Initialize SPA analysis service.
        
        Args:
            repository: Optional ReferenceDocumentService instance
        """
        self.repository = repository or ReferenceDocumentService()
        logger.info("SPA Analysis Service initialized")
    
    # ========== SPA Analysis ==========
    
    def analyze_spa(self, document_id: str) -> SPAAnalysisResult:
        """
        Analyze a reference SPA document.
        
        Args:
            document_id: Reference SPA document ID
        
        Returns:
            SPAAnalysisResult with structure, patterns, and language analysis
        """
        logger.info(f"Analyzing SPA: {document_id}")
        
        # Get document content
        content = self.repository.get_document_content(document_id)
        if not content:
            raise ValueError(f"Document {document_id} not found or content unavailable")
        
        # Extract sections
        sections = self._extract_sections(content)
        
        # Identify patterns
        patterns = self._identify_patterns(content, sections)
        
        # Analyze structure
        common_structure = self._analyze_structure(sections)
        
        # Identify standard language vs deal-specific
        standard_language = self._identify_standard_language(sections)
        deal_specific_content = self._identify_deal_specific_content(sections)
        
        result = SPAAnalysisResult(
            document_id=document_id,
            sections=sections,
            patterns=patterns,
            common_structure=common_structure,
            standard_language=standard_language,
            deal_specific_content=deal_specific_content,
            metadata={
                "total_sections": len(sections),
                "boilerplate_sections": sum(1 for s in sections if s.is_boilerplate),
                "deal_specific_sections": len(deal_specific_content)
            }
        )
        
        logger.info(f"SPA analysis complete: {len(sections)} sections, {len(patterns)} patterns")
        return result
    
    def _extract_sections(self, content: str) -> List[SPASection]:
        """Extract sections from SPA content"""
        sections = []
        
        # Simple section extraction (would be enhanced with better parsing)
        import re
        section_pattern = r'(\d+\.\d*)\s+([^\n]+)'
        matches = re.finditer(section_pattern, content)
        
        for match in matches:
            section_num = match.group(1)
            title = match.group(2).strip()
            
            # Extract content until next section or end
            start_pos = match.end()
            next_match = re.search(section_pattern, content[start_pos:])
            if next_match:
                section_content = content[start_pos:start_pos + next_match.start()]
            else:
                section_content = content[start_pos:]
            
            section = SPASection(
                section_number=section_num,
                title=title,
                content=section_content.strip(),
                is_boilerplate=self._is_boilerplate(title, section_content)
            )
            sections.append(section)
        
        return sections
    
    def _is_boilerplate(self, title: str, content: str) -> bool:
        """Determine if section is boilerplate"""
        boilerplate_keywords = [
            "governing law", "severability", "entire agreement",
            "notices", "assignments", "waiver", "counterparts"
        ]
        
        title_lower = title.lower()
        content_lower = content.lower()
        
        return any(keyword in title_lower or keyword in content_lower for keyword in boilerplate_keywords)
    
    def _identify_patterns(self, content: str, sections: List[SPASection]) -> List[SPAPattern]:
        """Identify legal language patterns"""
        patterns = []
        
        # Common legal phrases
        common_phrases = [
            r"shall\s+not",
            r"hereby\s+agrees",
            r"subject\s+to",
            r"notwithstanding",
            r"in\s+accordance\s+with"
        ]
        
        for phrase_pattern in common_phrases:
            import re
            matches = re.findall(phrase_pattern, content, re.IGNORECASE)
            if matches:
                pattern = SPAPattern(
                    pattern_type="standard_phrase",
                    pattern_text=phrase_pattern,
                    frequency=len(matches),
                    variations=list(set(matches))
                )
                patterns.append(pattern)
        
        return patterns
    
    def _analyze_structure(self, sections: List[SPASection]) -> Dict[str, Any]:
        """Analyze document structure"""
        return {
            "total_sections": len(sections),
            "section_numbers": [s.section_number for s in sections],
            "section_titles": [s.title for s in sections],
            "boilerplate_count": sum(1 for s in sections if s.is_boilerplate)
        }
    
    def _identify_standard_language(self, sections: List[SPASection]) -> List[str]:
        """Identify standard legal language sections"""
        return [s.title for s in sections if s.is_boilerplate]
    
    def _identify_deal_specific_content(self, sections: List[SPASection]) -> List[str]:
        """Identify deal-specific content sections"""
        return [s.title for s in sections if not s.is_boilerplate]
    
    # ========== Backward Mapping ==========
    
    def map_loi_to_spa(self, spa_document_id: str) -> BackwardMappingResult:
        """
        Map LOI information → SPA content.
        
        For each SPA section, determines:
        - What LOI information directly provides this content
        - What needs to be calculated or derived
        - What is standard boilerplate
        - How to search for and extract this from any LOI
        
        Args:
            spa_document_id: Reference SPA document ID
        
        Returns:
            BackwardMappingResult with LOI → SPA mappings
        """
        logger.info(f"Mapping LOI to SPA: {spa_document_id}")
        
        # Analyze SPA first
        analysis = self.analyze_spa(spa_document_id)
        
        # Create mappings for each section
        mappings = []
        for section in analysis.sections:
            mapping = self._create_section_mapping(section)
            if mapping:
                mappings.append(mapping)
        
        # Calculate coverage
        total_sections = len(analysis.sections)
        mapped_sections = len([m for m in mappings if m.loi_sources])
        coverage = mapped_sections / total_sections if total_sections > 0 else 0.0
        
        result = BackwardMappingResult(
            document_id=spa_document_id,
            mappings=mappings,
            coverage=coverage,
            metadata={
                "total_sections": total_sections,
                "mapped_sections": mapped_sections,
                "boilerplate_sections": sum(1 for m in mappings if m.is_boilerplate)
            }
        )
        
        logger.info(f"Backward mapping complete: {coverage:.1%} coverage")
        return result
    
    def _create_section_mapping(self, section: SPASection) -> Optional[LOISPAMapping]:
        """Create LOI → SPA mapping for a section"""
        # Map section titles to LOI sources
        section_lower = section.title.lower()
        
        loi_sources = []
        extraction_patterns = []
        calculation_required = False
        
        # Common mappings
        if "purchase price" in section_lower or "consideration" in section_lower:
            loi_sources = ["purchase_price", "consideration", "enterprise_value"]
            extraction_patterns = [r'\$\d+[,\d]*', r'purchase\s+price[:\s]+([\d,]+)']
        
        elif "indemnification" in section_lower or "indemnity" in section_lower:
            loi_sources = ["cap_percent", "basket_type", "survival_general_months"]
            extraction_patterns = [r'(\d+(?:\.\d+)?)\s*%', r'(first\s+dollar|deductible|tipping)']
        
        elif "closing" in section_lower:
            loi_sources = ["closing_date", "target_closing_date"]
            extraction_patterns = [r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}']
        
        elif "conditions precedent" in section_lower or "cp" in section_lower:
            loi_sources = ["closing_conditions", "regulatory_approvals"]
            extraction_patterns = []
        
        elif "representations" in section_lower or "warranties" in section_lower:
            loi_sources = ["warranties", "representations"]
            extraction_patterns = []
        
        # Check if calculation is required
        if "adjustment" in section_lower or "working capital" in section_lower:
            calculation_required = True
        
        return LOISPAMapping(
            spa_section=section.section_number,
            loi_sources=loi_sources,
            calculation_required=calculation_required,
            is_boilerplate=section.is_boilerplate,
            extraction_patterns=extraction_patterns,
            derivation_rules=None
        )

