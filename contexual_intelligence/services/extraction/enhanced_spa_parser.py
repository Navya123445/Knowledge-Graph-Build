"""
Enhanced Legal Document Structure Parser

Generic, template-based parser for extracting all components from legal documents (LOI, SPA, etc.):
- Definitions (Section 1.1 or equivalent)
- Schedules (all schedule references)
- Warranties (Section 6 or equivalent, individual warranties)
- Economic Terms (purchase price components, financial terms)
- Conditions Precedent (Section 4 or equivalent)

This parser is generic and works with any legal document structure, not hardcoded to specific document types.
"""

import re
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class ExtractedDefinition:
    """Extracted definition from document"""
    term: str
    definition: str
    clause_number: str
    page_number: int
    confidence: float = 0.9


@dataclass
class ExtractedSchedule:
    """Extracted schedule reference"""
    schedule_number: str
    schedule_name: str
    description: str
    referenced_in_clause: str


@dataclass
class ExtractedWarranty:
    """Extracted warranty from document"""
    warranty_number: str
    warranty_title: str
    warranty_text: str
    qualifiers: List[str]
    survival_period: Optional[str] = None


@dataclass
class ExtractedEconomicTerm:
    """Extracted economic term"""
    name: str
    value: float
    currency: str
    description: Optional[str] = None


@dataclass
class ExtractedCondition:
    """Extracted condition precedent"""
    number: str
    name: str
    description: str
    waivable: bool = False


class EnhancedSPAParser:
    """
    Enhanced parser for legal documents (LOI, SPA, etc.) that extracts all structural components.
    
    Generic and template-based - works with any legal document structure.
    Automatically detects document type and adapts extraction patterns.
    """
    
    def __init__(self, document_text: str, document_type: Optional[str] = None):
        """
        Initialize parser with document text.
        
        Args:
            document_text: Full text content of the legal document
            document_type: Optional document type hint (e.g., 'loi', 'spa') for pattern adaptation
        """
        self.document_text = document_text
        self.document_type = (document_type or "").lower()
        self.sections = {}
        self._identify_sections()
    
    def _identify_sections(self):
        """Identify major sections in the document using generic patterns."""
        # Pattern for main sections: "1. DEFINITIONS", "2. SALE AND PURCHASE", etc.
        # Also handles markdown headers: "## 1. DEFINITIONS"
        section_patterns = [
            r'^#+\s*(\d+)\.\s+([A-Z][A-Z\s,]+)$',  # Markdown headers
            r'^(\d+)\.\s+([A-Z][A-Z\s,]+)$',  # Plain numbered sections
            r'^SECTION\s+(\d+)[:.]\s+([A-Z][A-Z\s,]+)$',  # "SECTION 1: DEFINITIONS"
        ]
        
        lines = self.document_text.split('\n')
        current_section = None
        current_text = []
        
        for line in lines:
            matched = False
            for pattern in section_patterns:
                match = re.match(pattern, line.strip(), re.IGNORECASE)
                if match:
                    # Save previous section
                    if current_section:
                        self.sections[current_section] = '\n'.join(current_text)
                    
                    # Start new section
                    section_num = match.group(1)
                    section_title = match.group(2).strip()
                    current_section = f"{section_num}. {section_title}"
                    current_text = []
                    matched = True
                    break
            
            if not matched and current_section:
                current_text.append(line)
        
        # Save last section
        if current_section:
            self.sections[current_section] = '\n'.join(current_text)
        
        logger.info(f"Identified {len(self.sections)} sections")
    
    def extract_definitions(self) -> List[ExtractedDefinition]:
        """
        Extract ALL definitions using multiple patterns.
        
        Works for both LOI and SPA documents:
        - LOI: May have definitions scattered or in a definitions section
        - SPA: Usually in Section 1.1
        
        Generic patterns that work with various formats:
        1. "Term" means ...
        2. **"Term"** means ...
        3. - **"Term"** means ...
        4. Term: definition
        5. Term means ... (without quotes)
        """
        definitions = []
        
        # Get definitions section text (try multiple section name variations)
        def_section_text = ""
        for section_key in self.sections.keys():
            section_lower = section_key.lower()
            # Look for definitions section (works for both LOI and SPA)
            if ('definition' in section_lower or 
                '1.' in section_key or 
                'interpretation' in section_lower or
                (self.document_type == 'loi' and 'term' in section_lower)):
                def_section_text = self.sections[section_key]
                break
        
        # If no dedicated section found, search entire document (for LOI)
        if not def_section_text and self.document_type == 'loi':
            def_section_text = self.document_text[:5000]  # First 5000 chars for LOI
        
        if not def_section_text:
            logger.debug("No definitions section found, searching entire document")
            def_section_text = self.document_text
        
        # Pattern 1: Simple quoted definition - "Term" means ...
        pattern1 = r'"([A-Z][A-Za-z\s]+)"\s+means\s+([^"]+?)(?=\n\s*[-•]\s*\*?\*?"[A-Z]|$|\.\s*[A-Z])'
        
        # Pattern 2: Markdown bold definition - **"Term"** means ...
        pattern2 = r'\*\*"([A-Z][A-Za-z\s]+)"\*\*\s+means\s+([^"]+?)(?=\n\s*[-•]\s*\*?\*?"[A-Z]|$|\.\s*[A-Z])'
        
        # Pattern 3: Bullet point definition - - **"Term"** means ...
        pattern3 = r'[-•]\s*\*?\*?"([A-Z][A-Za-z\s]+)"\*?\*?\s+means\s+([^"]+?)(?=\n\s*[-•]|$|\.\s*[A-Z])'
        
        # Pattern 4: Colon definition - Term: definition
        pattern4 = r'\b([A-Z][A-Za-z\s]{2,40}):\s+([^\.]+?)(?=\.\s*[A-Z]|\.$|\n\n|$)'
        
        # Pattern 5: Term means ... (without quotes, for LOI and informal definitions)
        pattern5 = r'\b([A-Z][A-Za-z\s]{2,40})\s+means\s+([^\.]+?)(?=\.\s*[A-Z]|\.$|\n\n|$)'
        
        for pattern in [pattern1, pattern2, pattern3, pattern4, pattern5]:
            matches = re.finditer(pattern, def_section_text, re.MULTILINE | re.DOTALL)
            for match in matches:
                term = match.group(1).strip()
                definition_text = match.group(2).strip()
                
                # Clean up definition text
                definition_text = re.sub(r'\s+', ' ', definition_text)
                definition_text = definition_text[:500]  # Limit length
                
                # Skip if too short or invalid
                if len(term) < 2 or len(definition_text) < 10:
                    continue
                
                # Find approximate page number (simple heuristic)
                page_num = self._estimate_page_number(term, definition_text)
                
                definitions.append(ExtractedDefinition(
                    term=term,
                    definition=definition_text,
                    clause_number='1.1',
                    page_number=page_num,
                    confidence=0.9
                ))
        
        # Remove duplicates (keep first occurrence)
        seen = set()
        unique_definitions = []
        for defn in definitions:
            if defn.term not in seen:
                seen.add(defn.term)
                unique_definitions.append(defn)
        
        logger.info(f"Extracted {len(unique_definitions)} definitions")
        return unique_definitions
    
    def extract_schedules(self) -> List[ExtractedSchedule]:
        """
        Extract all schedule references from the document.
        
        Patterns:
        - Schedule 1.1AA
        - Schedule 1.1DI (Disclosed Information)
        - as set forth in Schedule 3.1.2
        """
        schedules = []
        
        # Pattern: Schedule [number][optional letters] [(optional description)]
        schedule_pattern = r'Schedule\s+([\d\.]+[A-Z]*)\s*(?:\(([^)]+)\))?'
        
        matches = re.finditer(schedule_pattern, self.document_text, re.IGNORECASE)
        
        schedule_dict = {}
        for match in matches:
            schedule_num = match.group(1)
            schedule_desc = match.group(2) if match.group(2) else ""
            
            if schedule_num not in schedule_dict:
                schedule_dict[schedule_num] = {
                    'number': schedule_num,
                    'description': schedule_desc,
                    'references': []
                }
            
            # Find which clause references this schedule
            context = self._get_context_around_match(match, 200)
            clause_ref = self._extract_clause_number_from_context(context)
            schedule_dict[schedule_num]['references'].append(clause_ref)
        
        # Convert to list
        for sched_num, sched_data in schedule_dict.items():
            schedules.append(ExtractedSchedule(
                schedule_number=sched_data['number'],
                schedule_name=sched_data['description'] or f"Schedule {sched_num}",
                description=sched_data['description'],
                referenced_in_clause=', '.join(set(sched_data['references']))
            ))
        
        logger.info(f"Extracted {len(schedules)} schedule references")
        return schedules
    
    def extract_warranties(self) -> List[ExtractedWarranty]:
        """
        Extract individual warranties from warranties section.
        
        Works for both LOI and SPA:
        - LOI: May mention warranties in general terms
        - SPA: Usually in Section 6 with detailed subsections
        
        Structure:
        6.1 Organization
          6.1.1 Due Organization
          6.1.2 Power and Authority
        6.2 Capitalization
        """
        warranties = []
        
        # Get warranties section (try multiple section name variations)
        warranty_section = ""
        for section_key in self.sections.keys():
            section_lower = section_key.lower()
            if ('warrant' in section_lower or 
                'represent' in section_lower or 
                '6.' in section_key or
                (self.document_type == 'loi' and ('seller warrant' in section_lower or 'buyer warrant' in section_lower))):
                warranty_section = self.sections[section_key]
                break
        
        # For LOI, if no dedicated section, search for warranty mentions
        if not warranty_section and self.document_type == 'loi':
            # Look for warranty-related content in the document
            warranty_keywords = ['warranty', 'warranties', 'representation', 'representations']
            for keyword in warranty_keywords:
                if keyword in self.document_text.lower():
                    # Extract context around warranty mentions
                    warranty_section = self._extract_context_around_keyword(keyword, 2000)
                    if warranty_section:
                        break
        
        if not warranty_section:
            logger.debug("No warranties section found (this is normal for LOI documents)")
            return warranties
        
        # Pattern for warranty subsections: 6.1, 6.2, etc. or 6.1.1, 6.1.2, etc.
        # Also handle generic warranty mentions for LOI
        if self.document_type == 'loi':
            # For LOI, look for warranty mentions in text (more flexible)
            warranty_pattern = r'(?:seller|buyer)\s+(?:warranties?|representations?)[\s:]+([^\.]+?)(?=\.|$|\n\n)'
        else:
            # For SPA, look for numbered warranty sections
            warranty_pattern = r'(?:###?\s*)?6\.(\d+(?:\.\d+)?)\s+([A-Za-z\s]+)\n((?:(?!###?\s*6\.\d+).)+)'
        
        matches = re.finditer(warranty_pattern, warranty_section, re.MULTILINE | re.DOTALL | re.IGNORECASE)
        
        for match in matches:
            if self.document_type == 'loi':
                # For LOI, create generic warranty from mention
                warranty_text = match.group(1).strip() if match.groups() else match.group(0)
                warranty_num = f"LOI-Warranty-{len(warranties) + 1}"
                warranty_title = "General Warranty"
            else:
                # For SPA, use structured warranty format
                warranty_num = f"6.{match.group(1)}"
                warranty_title = match.group(2).strip()
                warranty_text = match.group(3).strip()
            
            # Extract qualifiers
            qualifiers = []
            if 'knowledge' in warranty_text.lower() or 'Knowledge' in warranty_text:
                qualifiers.append('Knowledge')
            if 'fairly disclosed' in warranty_text.lower() or 'Fairly Disclosed' in warranty_text:
                qualifiers.append('FairlyDisclosed')
            if 'material adverse' in warranty_text.lower():
                qualifiers.append('MaterialAdverseEffect')
            
            # Extract survival period if mentioned
            survival_match = re.search(r'(\d+)\s+months?.*surviv', warranty_text, re.IGNORECASE)
            survival_period = survival_match.group(1) + ' months' if survival_match else None
            
            warranties.append(ExtractedWarranty(
                warranty_number=warranty_num,
                warranty_title=warranty_title,
                warranty_text=warranty_text[:300],  # First 300 chars
                qualifiers=qualifiers,
                survival_period=survival_period
            ))
        
        logger.info(f"Extracted {len(warranties)} warranties")
        return warranties
    
    def extract_economic_terms(self) -> List[ExtractedEconomicTerm]:
        """
        Extract all economic values and their relationships.
        
        Generic patterns for common economic terms.
        """
        economic_terms = []
        
        # Patterns for economic values (generic, not document-specific)
        patterns = {
            'EnterpriseValue': r'Enterprise\s+Value["\s:]+(?:EUR|USD|GBP)?\s*([\d,]+\.?\d*)',
            'PurchasePrice': r'Purchase\s+Price["\s:]+(?:EUR|USD|GBP)?\s*([\d,]+\.?\d*)',
            'NormalizedWorkingCapital': r'Normalized\s+Working\s+Capital["\s:]+(?:EUR|USD|GBP)?\s*([\d,]+\.?\d*)',
            'EstimatedClosingNetDebt': r'Estimated\s+Closing\s+Net\s+Debt["\s:]+(?:EUR|USD|GBP)?\s*([\d,]+\.?\d*)',
            'EstimatedClosingWorkingCapital': r'Estimated\s+Closing\s+Working\s+Capital["\s:]+(?:EUR|USD|GBP)?\s*([\d,]+\.?\d*)',
            'WorkingCapital': r'Working\s+Capital["\s:]+(?:EUR|USD|GBP)?\s*([\d,]+\.?\d*)',
            'NetDebt': r'Net\s+Debt["\s:]+(?:EUR|USD|GBP)?\s*([\d,]+\.?\d*)',
        }
        
        # Detect currency from document
        currency = 'EUR'  # Default
        currency_match = re.search(r'\b(EUR|USD|GBP|€|\$|£)\s*[\d,]', self.document_text)
        if currency_match:
            currency_map = {'€': 'EUR', '$': 'USD', '£': 'GBP'}
            currency = currency_map.get(currency_match.group(1), currency_match.group(1))
        
        for term_name, pattern in patterns.items():
            match = re.search(pattern, self.document_text, re.IGNORECASE)
            if match:
                value_str = match.group(1).replace(',', '')
                try:
                    value = float(value_str)
                    economic_terms.append(ExtractedEconomicTerm(
                        name=term_name,
                        value=value,
                        currency=currency,
                        description=f"{term_name} extracted from document"
                    ))
                except ValueError:
                    pass
        
        logger.info(f"Extracted {len(economic_terms)} economic terms")
        return economic_terms
    
    def extract_conditions(self) -> List[ExtractedCondition]:
        """
        Extract conditions precedent from conditions section.
        
        Works for both LOI and SPA:
        - LOI: Usually mentions conditions in general terms
        - SPA: Usually in Section 4 with detailed subsections
        """
        conditions = []
        
        # Get conditions section
        condition_section = ""
        for section_key in self.sections.keys():
            section_lower = section_key.lower()
            if ('condition' in section_lower or 
                '4.' in section_key or
                (self.document_type == 'loi' and 'precedent' in section_lower)):
                condition_section = self.sections[section_key]
                break
        
        # For LOI, if no dedicated section, search for condition mentions
        if not condition_section and self.document_type == 'loi':
            condition_keywords = ['condition precedent', 'conditions precedent', 'closing condition', 'condition to closing']
            for keyword in condition_keywords:
                if keyword in self.document_text.lower():
                    condition_section = self._extract_context_around_keyword(keyword, 2000)
                    if condition_section:
                        break
        
        if not condition_section:
            logger.debug("No conditions section found (this is normal for LOI documents)")
            return conditions
        
        # Pattern for condition subsections: 4.1, 4.2, etc.
        # Also handle generic condition mentions for LOI
        if self.document_type == 'loi':
            # For LOI, look for condition mentions in text
            condition_pattern = r'(?:condition\s+precedent|closing\s+condition)[\s:]+([^\.]+?)(?=\.|$|\n\n)'
        else:
            # For SPA, look for numbered condition sections
            condition_pattern = r'(?:###?\s*)?4\.(\d+)\s+([A-Za-z\s]+)\n((?:(?!###?\s*4\.\d+).)+)'
        
        matches = re.finditer(condition_pattern, condition_section, re.MULTILINE | re.DOTALL | re.IGNORECASE)
        
        for match in matches:
            if self.document_type == 'loi':
                # For LOI, create generic condition from mention
                condition_text = match.group(1).strip() if match.groups() else match.group(0)
                condition_num = f"LOI-Condition-{len(conditions) + 1}"
                condition_name = "Condition Precedent"
            else:
                # For SPA, use structured condition format
                condition_num = f"4.{match.group(1)}"
                condition_name = match.group(2).strip()
                condition_text = match.group(3).strip()
            
            conditions.append(ExtractedCondition(
                number=condition_num,
                name=condition_name,
                description=condition_text[:200],
                waivable='waiv' in condition_text.lower()
            ))
        
        logger.info(f"Extracted {len(conditions)} conditions")
        return conditions
    
    def parse_all(self) -> Dict[str, Any]:
        """
        Parse all components from the legal document (LOI, SPA, etc.).
        
        Returns:
            Dictionary with all extracted components
        """
        return {
            'definitions': self.extract_definitions(),
            'schedules': self.extract_schedules(),
            'warranties': self.extract_warranties(),
            'economic_terms': self.extract_economic_terms(),
            'conditions': self.extract_conditions(),
            'sections': list(self.sections.keys()),
            'document_type': self.document_type
        }
    
    def _extract_context_around_keyword(self, keyword: str, context_chars: int = 2000) -> str:
        """
        Extract context around a keyword in the document.
        
        Args:
            keyword: Keyword to search for
            context_chars: Number of characters of context to extract
            
        Returns:
            Extracted context text
        """
        keyword_lower = keyword.lower()
        doc_lower = self.document_text.lower()
        
        # Find first occurrence
        idx = doc_lower.find(keyword_lower)
        if idx == -1:
            return ""
        
        # Extract context
        start = max(0, idx - context_chars)
        end = min(len(self.document_text), idx + len(keyword) + context_chars)
        return self.document_text[start:end]
    
    def _estimate_page_number(self, term: str, context: str) -> int:
        """Estimate page number based on position in document."""
        # Simple heuristic: assume ~2000 chars per page
        position = self.document_text.find(term)
        if position > 0:
            return min(int(position / 2000) + 1, 100)  # Cap at 100
        return 1
    
    def _get_context_around_match(self, match, chars: int = 200) -> str:
        """Get text context around a regex match."""
        start = max(0, match.start() - chars)
        end = min(len(self.document_text), match.end() + chars)
        return self.document_text[start:end]
    
    def _extract_clause_number_from_context(self, context: str) -> str:
        """Extract clause number from context text."""
        clause_match = re.search(r'(?:Section|Clause|Section)\s+([\d\.]+)', context, re.IGNORECASE)
        if clause_match:
            return clause_match.group(1)
        return "unknown"

