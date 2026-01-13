"""
Structure-Aware PDF Parser

Detects document sections, extracts definitions from Clause 1.1,
extracts schedule references, and identifies document structure.

This service enhances the basic PDF parsing with structure detection
to improve extraction accuracy.
"""

import re
import logging
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class DocumentSection:
    """Represents a detected document section"""
    title: str
    content: str
    section_number: Optional[str] = None
    page_start: Optional[int] = None
    page_end: Optional[int] = None
    subsection: bool = False
    parent_section: Optional[str] = None


@dataclass
class ExtractedDefinition:
    """Represents an extracted definition"""
    term_name: str
    definition: str
    clause_reference: str
    evidence_text: str
    page_number: Optional[int] = None
    confidence: float = 1.0


@dataclass
class ScheduleReference:
    """Represents a schedule reference"""
    schedule_name: str
    schedule_number: Optional[str] = None
    referenced_in: str  # Clause or section where it's referenced
    page_number: Optional[int] = None
    content_preview: Optional[str] = None


class StructureAwareParser:
    """
    Structure-aware parser that detects document sections,
    extracts definitions comprehensively, and identifies schedules.
    """
    
    def __init__(self):
        """Initialize the structure-aware parser"""
        self.sections: Dict[str, DocumentSection] = {}
        self.definitions: List[ExtractedDefinition] = []
        self.schedule_references: List[ScheduleReference] = []
        
    def parse_document_structure(
        self,
        document_text: str,
        document_type: Optional[str] = None
    ) -> Dict[str, DocumentSection]:
        """
        Detect and parse document sections.
        
        Args:
            document_text: Full document text
            document_type: Optional document type (SPA, LOI, etc.)
            
        Returns:
            Dictionary of sections keyed by section title
        """
        logger.info("Parsing document structure...")
        sections = {}
        
        # Pattern for section headers (e.g., "1. Definitions", "1.1 General", "SCHEDULE 1")
        section_patterns = [
            # Numbered sections: "1. Title", "1.1 Subtitle", "1.1.1 Sub-subtitle"
            r'^(\d+(?:\.\d+)*)\s+([A-Z][^\n]{0,200})',
            # SCHEDULE patterns: "SCHEDULE 1", "Schedule A", "EXHIBIT 1"
            r'^(SCHEDULE|Schedule|EXHIBIT|Exhibit|APPENDIX|Appendix)\s+([A-Z0-9]+)',
            # Roman numeral sections: "I. Title", "II. Title"
            r'^([IVX]+)\.\s+([A-Z][^\n]{0,200})',
            # Lettered sections: "A. Title", "B. Title"
            r'^([A-Z])\.\s+([A-Z][^\n]{0,200})',
        ]
        
        lines = document_text.split('\n')
        current_section = None
        current_content = []
        
        for i, line in enumerate(lines):
            line_stripped = line.strip()
            if not line_stripped:
                continue
                
            # Check if this line is a section header
            is_section_header = False
            section_number = None
            section_title = None
            
            for pattern in section_patterns:
                match = re.match(pattern, line_stripped, re.IGNORECASE)
                if match:
                    is_section_header = True
                    if len(match.groups()) >= 2:
                        section_number = match.group(1)
                        section_title = match.group(2).strip()
                    else:
                        section_title = line_stripped
                    break
            
            if is_section_header:
                # Save previous section
                if current_section and current_content:
                    sections[current_section] = DocumentSection(
                        title=current_section,
                        content='\n'.join(current_content),
                        section_number=section_number
                    )
                
                # Start new section
                current_section = section_title
                current_content = []
            else:
                # Add to current section content
                if current_section:
                    current_content.append(line)
                else:
                    # Content before first section
                    if 'introduction' not in sections:
                        sections['Introduction'] = DocumentSection(
                            title='Introduction',
                            content='',
                            section_number='0'
                        )
                    if sections.get('Introduction'):
                        sections['Introduction'].content += '\n' + line
        
        # Save last section
        if current_section and current_content:
            sections[current_section] = DocumentSection(
                title=current_section,
                content='\n'.join(current_content),
                section_number=section_number
            )
        
        self.sections = sections
        logger.info(f"Detected {len(sections)} document sections")
        return sections
    
    def extract_definitions_comprehensive(
        self,
        document_text: str,
        document_type: Optional[str] = None
    ) -> List[ExtractedDefinition]:
        """
        Extract ALL definitions comprehensively from Clause 1.1 or definitions section.
        Target: 100+ definitions per SPA.
        
        Args:
            document_text: Full document text
            document_type: Optional document type
            
        Returns:
            List of extracted definitions
        """
        logger.info("Extracting definitions comprehensively...")
        definitions = []
        
        # Find definitions section (usually Clause 1.1 or "Definitions")
        definitions_section = None
        definitions_text = ""
        
        # Try to find definitions section
        for section_title, section in self.sections.items():
            section_lower = section_title.lower()
            if ('definition' in section_lower or 
                section.section_number == '1' or
                section.section_number == '1.1' or
                'interpretation' in section_lower):
                definitions_section = section
                definitions_text = section.content
                break
        
        # If no section found, search entire document
        if not definitions_text:
            # Look for "1.1 Definitions" or similar patterns in text
            def_pattern = r'(?:^|\n)\s*(?:1\.1|1\.\s*Definitions?|Definitions?)\s*[:\n]'
            match = re.search(def_pattern, document_text, re.IGNORECASE | re.MULTILINE)
            if match:
                # Extract from match position to next major section
                start_pos = match.end()
                # Find next section (starts with number or SCHEDULE)
                next_section = re.search(r'\n\s*(?:2\.|SCHEDULE|Schedule)', document_text[start_pos:], re.IGNORECASE)
                if next_section:
                    definitions_text = document_text[start_pos:start_pos + next_section.start()]
                else:
                    definitions_text = document_text[start_pos:start_pos + 10000]  # First 10k chars
            else:
                definitions_text = document_text[:10000]  # First 10k chars as fallback
        
        if not definitions_text:
            logger.warning("No definitions section found")
            return []
        
        # Multiple extraction patterns for comprehensive coverage
        
        # Pattern 1: "Term" means definition
        pattern1 = r'"([^"]+)"\s+(?:means|shall mean|is defined as|means that)\s+([^"]+?)(?=\s*[\.;]\s*["\n]|$)'
        matches1 = re.finditer(pattern1, definitions_text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
        for match in matches1:
            term_name = match.group(1).strip()
            definition = match.group(2).strip()
            if self._is_valid_definition(term_name, definition):
                definitions.append(ExtractedDefinition(
                    term_name=term_name,
                    definition=definition,
                    clause_reference="1.1 Definitions" if definitions_section else "Definitions",
                    evidence_text=match.group(0),
                    confidence=0.95
                ))
        
        # Pattern 2: Term: definition (colon pattern)
        pattern2 = r'(?:^|\n)\s*([A-Z][A-Za-z0-9\s\'\-&]{2,60}):\s+([^\n]{10,500})'
        matches2 = re.finditer(pattern2, definitions_text, re.MULTILINE)
        for match in matches2:
            term_name = match.group(1).strip()
            definition = match.group(2).strip()
            if self._is_valid_definition(term_name, definition):
                definitions.append(ExtractedDefinition(
                    term_name=term_name,
                    definition=definition,
                    clause_reference="1.1 Definitions" if definitions_section else "Definitions",
                    evidence_text=match.group(0),
                    confidence=0.90
                ))
        
        # Pattern 3: **"Term"** means definition (markdown bold)
        pattern3 = r'\*\*"([^"]+)"\*\*\s+(?:means|shall mean|is defined as)\s+([^"]+?)(?=\s*[\.;]\s*["\n]|$)'
        matches3 = re.finditer(pattern3, definitions_text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
        for match in matches3:
            term_name = match.group(1).strip()
            definition = match.group(2).strip()
            if self._is_valid_definition(term_name, definition):
                definitions.append(ExtractedDefinition(
                    term_name=term_name,
                    definition=definition,
                    clause_reference="1.1 Definitions" if definitions_section else "Definitions",
                    evidence_text=match.group(0),
                    confidence=0.95
                ))
        
        # Pattern 4: Term means definition (without quotes, for capitalized terms)
        pattern4 = r'\b([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){0,4})\s+(?:means|shall mean|is defined as)\s+([^\.]+?)(?=\.\s+[A-Z]|\.$|\n\n|$)'
        matches4 = re.finditer(pattern4, definitions_text, re.MULTILINE | re.DOTALL)
        for match in matches4:
            term_name = match.group(1).strip()
            definition = match.group(2).strip()
            if self._is_valid_definition(term_name, definition) and term_name not in [d.term_name for d in definitions]:
                definitions.append(ExtractedDefinition(
                    term_name=term_name,
                    definition=definition,
                    clause_reference="1.1 Definitions" if definitions_section else "Definitions",
                    evidence_text=match.group(0),
                    confidence=0.85
                ))
        
        # Pattern 5: Bullet point definitions: - "Term" means ...
        pattern5 = r'[-•]\s*"?([^"]+)"?\s+(?:means|shall mean|is defined as)\s+([^\n]+?)(?=\n\s*[-•]|$)'
        matches5 = re.finditer(pattern5, definitions_text, re.MULTILINE)
        for match in matches5:
            term_name = match.group(1).strip()
            definition = match.group(2).strip()
            if self._is_valid_definition(term_name, definition) and term_name not in [d.term_name for d in definitions]:
                definitions.append(ExtractedDefinition(
                    term_name=term_name,
                    definition=definition,
                    clause_reference="1.1 Definitions" if definitions_section else "Definitions",
                    evidence_text=match.group(0),
                    confidence=0.90
                ))
        
        # Deduplicate by term name (keep highest confidence)
        seen_terms = {}
        deduplicated = []
        for defn in definitions:
            term_lower = defn.term_name.lower()
            if term_lower not in seen_terms or seen_terms[term_lower].confidence < defn.confidence:
                if term_lower in seen_terms:
                    deduplicated.remove(seen_terms[term_lower])
                seen_terms[term_lower] = defn
                deduplicated.append(defn)
        
        self.definitions = deduplicated
        logger.info(f"Extracted {len(deduplicated)} definitions")
        return deduplicated
    
    def extract_schedule_references(
        self,
        document_text: str
    ) -> List[ScheduleReference]:
        """
        Extract schedule references comprehensively.
        Target: 24+ schedules per SPA.
        
        Args:
            document_text: Full document text
            
        Returns:
            List of schedule references
        """
        logger.info("Extracting schedule references...")
        schedule_refs = []
        
        # Pattern 1: "Schedule 1", "Schedule A", "Schedule 1.1"
        pattern1 = r'(?:Schedule|SCHEDULE|Exhibit|EXHIBIT|Appendix|APPENDIX)\s+([A-Z0-9\.]+)'
        matches1 = re.finditer(pattern1, document_text, re.IGNORECASE)
        for match in matches1:
            schedule_num = match.group(1)
            # Find context (surrounding text)
            start = max(0, match.start() - 100)
            end = min(len(document_text), match.end() + 100)
            context = document_text[start:end]
            
            # Try to find schedule name
            schedule_name = f"Schedule {schedule_num}"
            
            # Look for schedule title in nearby text
            title_match = re.search(r'(?:Schedule|SCHEDULE)\s+' + re.escape(schedule_num) + r'[:\s]+([^\n]{0,100})', context, re.IGNORECASE)
            if title_match:
                schedule_name = title_match.group(1).strip()
            
            schedule_refs.append(ScheduleReference(
                schedule_name=schedule_name,
                schedule_number=schedule_num,
                referenced_in="Document",
                content_preview=context[:200]
            ))
        
        # Pattern 2: "as set forth in Schedule X"
        pattern2 = r'(?:as\s+set\s+forth\s+in|as\s+provided\s+in|as\s+described\s+in|pursuant\s+to)\s+(?:Schedule|SCHEDULE|Exhibit|EXHIBIT)\s+([A-Z0-9\.]+)'
        matches2 = re.finditer(pattern2, document_text, re.IGNORECASE)
        for match in matches2:
            schedule_num = match.group(1)
            if schedule_num not in [s.schedule_number for s in schedule_refs]:
                schedule_refs.append(ScheduleReference(
                    schedule_name=f"Schedule {schedule_num}",
                    schedule_number=schedule_num,
                    referenced_in="Document",
                    content_preview=document_text[max(0, match.start()-50):match.end()+50]
                ))
        
        # Pattern 3: Find actual schedule sections in document
        schedule_section_pattern = r'(?:^|\n)\s*(?:Schedule|SCHEDULE|Exhibit|EXHIBIT|Appendix|APPENDIX)\s+([A-Z0-9\.]+)[:\s]*([^\n]{0,200})'
        matches3 = re.finditer(schedule_section_pattern, document_text, re.IGNORECASE | re.MULTILINE)
        for match in matches3:
            schedule_num = match.group(1)
            schedule_title = match.group(2).strip() if match.group(2) else f"Schedule {schedule_num}"
            
            # Check if we already have this schedule
            existing = [s for s in schedule_refs if s.schedule_number == schedule_num]
            if not existing:
                schedule_refs.append(ScheduleReference(
                    schedule_name=schedule_title,
                    schedule_number=schedule_num,
                    referenced_in="Schedule Section",
                    content_preview=schedule_title
                ))
        
        # Deduplicate
        seen = {}
        deduplicated = []
        for sched in schedule_refs:
            key = sched.schedule_number or sched.schedule_name
            if key not in seen:
                seen[key] = sched
                deduplicated.append(sched)
        
        self.schedule_references = deduplicated
        logger.info(f"Extracted {len(deduplicated)} schedule references")
        return deduplicated
    
    def _is_valid_definition(self, term_name: str, definition: str) -> bool:
        """
        Validate if a term and definition are valid.
        
        Args:
            term_name: Term name
            definition: Definition text
            
        Returns:
            True if valid, False otherwise
        """
        # Term name validation
        if not term_name or len(term_name) < 2:
            return False
        
        # Term should start with capital letter
        if not term_name[0].isupper():
            return False
        
        # Term should not be too long (likely not a term)
        if len(term_name) > 100:
            return False
        
        # Definition validation
        if not definition or len(definition) < 10:
            return False
        
        # Definition should not be just punctuation
        if definition.strip() in ['.', ';', ',', '-']:
            return False
        
        # Exclude common false positives
        false_positives = ['the', 'a', 'an', 'this', 'that', 'these', 'those', 'it', 'they']
        if term_name.lower() in false_positives:
            return False
        
        return True
    
    def get_definitions_section(self) -> Optional[DocumentSection]:
        """Get the definitions section if found"""
        for section_title, section in self.sections.items():
            if 'definition' in section_title.lower() or section.section_number in ['1', '1.1']:
                return section
        return None
    
    def get_schedule_sections(self) -> List[DocumentSection]:
        """Get all schedule sections"""
        schedule_sections = []
        for section_title, section in self.sections.items():
            if 'schedule' in section_title.lower() or 'exhibit' in section_title.lower():
                schedule_sections.append(section)
        return schedule_sections
