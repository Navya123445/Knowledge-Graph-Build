"""
Enhanced Warranty Extractor

Extracts individual warranties (50+) from documents, not just categories.
Creates warranty nodes and links them to parties.

Target: Extract 50+ specific warranties per SPA document.
"""

import re
import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from services.generation.llm_service import LLMService
from config.ontology_schema import NodeType

logger = logging.getLogger(__name__)


@dataclass
class ExtractedWarranty:
    """Represents an extracted individual warranty"""
    warranty_id: str
    warranty_title: str
    warranty_text: str
    warranty_number: Optional[str] = None
    clause_reference: Optional[str] = None
    party: Optional[str] = None  # Seller, Buyer, etc.
    qualifiers: List[str] = None
    survival_period: Optional[str] = None
    category: Optional[str] = None  # Organization, Capitalization, etc.
    confidence: float = 0.9


class EnhancedWarrantyExtractor:
    """
    Enhanced warranty extractor that extracts individual warranties,
    not just warranty categories.
    
    Target: 50+ specific warranties per SPA document.
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None):
        """
        Initialize enhanced warranty extractor.
        
        Args:
            llm_service: Optional LLM service for extraction
        """
        self.llm_service = llm_service or LLMService()
    
    def extract_individual_warranties(
        self,
        document_content: str,
        document_id: str,
        matter_id: Optional[str] = None,
        clauses: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract individual warranties from document.
        Target: 50+ specific warranties.
        
        Args:
            document_content: Full document text
            document_id: Document identifier
            matter_id: Optional matter identifier
            clauses: Optional list of extracted clauses
            
        Returns:
            List of warranty node dictionaries
        """
        logger.info(f"Extracting individual warranties from document: {document_id}")
        
        # Find warranties section
        warranties_section = self._find_warranties_section(document_content)
        
        if not warranties_section:
            logger.warning("No warranties section found")
            return []
        
        # Extract warranties using multiple methods
        warranties = []
        
        # Method 1: LLM-based extraction (most comprehensive)
        llm_warranties = self._extract_warranties_with_llm(warranties_section, document_id, matter_id)
        warranties.extend(llm_warranties)
        
        # Method 2: Pattern-based extraction (fallback and supplement)
        pattern_warranties = self._extract_warranties_with_patterns(warranties_section, document_id, matter_id)
        
        # Merge, avoiding duplicates
        seen_titles = {w.get('name', '').lower() for w in warranties}
        for warranty in pattern_warranties:
            title_lower = warranty.get('name', '').lower()
            if title_lower not in seen_titles:
                warranties.append(warranty)
                seen_titles.add(title_lower)
        
        logger.info(f"Extracted {len(warranties)} individual warranties")
        return warranties
    
    def _find_warranties_section(self, document_content: str) -> Optional[str]:
        """
        Find the warranties section in the document.
        
        Args:
            document_content: Full document text
            
        Returns:
            Warranties section text or None
        """
        # Look for warranties section (usually Section 6)
        patterns = [
            r'(?:^|\n)\s*(?:6\.|Section\s+6|SECTION\s+6)[:\s]+(?:Representations?\s+and\s+)?Warranties?[^\n]*\n(.*?)(?=\n\s*(?:7\.|Section\s+7|COVENANTS|INDEMNIFICATION|$))',
            r'(?:^|\n)\s*(?:Representations?\s+and\s+)?Warranties?[^\n]*\n(.*?)(?=\n\s*(?:Covenants|Indemnification|Closing|$))',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, document_content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
            if match:
                return match.group(1)
        
        # Fallback: search for warranty keywords
        warranty_keywords = ['warranty', 'representation', 'represents and warrants']
        for keyword in warranty_keywords:
            if keyword in document_content.lower():
                # Extract context around keyword
                keyword_pos = document_content.lower().find(keyword)
                start = max(0, keyword_pos - 500)
                end = min(len(document_content), keyword_pos + 20000)  # 20k chars
                return document_content[start:end]
        
        return None
    
    def _extract_warranties_with_llm(
        self,
        warranties_section: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """
        Extract warranties using LLM for comprehensive extraction.
        
        Args:
            warranties_section: Warranties section text
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            List of warranty node dictionaries
        """
        warranties = []
        
        try:
            prompt = f"""Extract ALL individual warranties from this SPA warranties section.
            
Extract each warranty as a separate item. Look for:
- Warranty subsections (e.g., 6.1 Organization, 6.2 Capitalization, 6.3 Authority, etc.)
- Individual warranty statements within each subsection
- Warranty titles and full text
- Which party gives the warranty (Seller, Buyer, etc.)
- Any qualifiers (e.g., "to Seller's Knowledge", "except as disclosed")
- Survival periods if mentioned

Warranties Section:
{warranties_section[:15000]}

Return a JSON array with objects containing:
- warranty_number: subsection number (e.g., "6.1", "6.2.1")
- warranty_title: title of the warranty
- warranty_text: full warranty text
- party: "Seller", "Buyer", or other
- qualifiers: array of qualifiers (e.g., ["to Seller's Knowledge"])
- category: warranty category (e.g., "Organization", "Capitalization", "Authority")
- survival_period: survival period if mentioned

Example:
[
  {{
    "warranty_number": "6.1",
    "warranty_title": "Organization",
    "warranty_text": "The Company is a corporation duly organized...",
    "party": "Seller",
    "qualifiers": [],
    "category": "Organization",
    "survival_period": "18 months"
  }},
  {{
    "warranty_number": "6.1.1",
    "warranty_title": "Due Organization",
    "warranty_text": "The Company is a corporation duly organized, validly existing...",
    "party": "Seller",
    "qualifiers": [],
    "category": "Organization",
    "survival_period": null
  }}
]

Extract as many warranties as you can find. Return ONLY valid JSON array.
"""
            
            response = self.llm_service.generate_text(
                prompt=prompt,
                max_tokens=4000,
                temperature=0.1
            )
            
            # Parse JSON from response
            import json
            json_match = re.search(r'\[.*\]', response, re.DOTALL)
            if json_match:
                warranty_data = json.loads(json_match.group(0))
                
                for i, warranty_info in enumerate(warranty_data):
                    warranty_id = f"warranty_{document_id}_{warranty_info.get('warranty_number', i)}"
                    warranty_title = warranty_info.get('warranty_title', f"Warranty {i+1}")
                    warranty_text = warranty_info.get('warranty_text', '')
                    
                    if warranty_title and warranty_text:
                        warranties.append({
                            "id": warranty_id,
                            "name": warranty_title,
                            "node_type": NodeType.WARRANTY.value,
                            "document_id": document_id,
                            "matter_id": matter_id,
                            "properties": {
                                "warranty_number": warranty_info.get('warranty_number'),
                                "warranty_title": warranty_title,
                                "warranty_text": warranty_text[:1000],  # Limit length
                                "party": warranty_info.get('party', 'Seller'),
                                "qualifiers": warranty_info.get('qualifiers', []),
                                "category": warranty_info.get('category'),
                                "survival_period": warranty_info.get('survival_period'),
                                "clause_reference": warranty_info.get('warranty_number'),
                                "confidence": 0.9
                            }
                        })
        except Exception as e:
            logger.warning(f"LLM warranty extraction failed: {e}, falling back to pattern extraction")
        
        return warranties
    
    def _extract_warranties_with_patterns(
        self,
        warranties_section: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """
        Extract warranties using pattern matching.
        
        Args:
            warranties_section: Warranties section text
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            List of warranty node dictionaries
        """
        warranties = []
        
        # Pattern 1: Numbered warranty subsections (e.g., "6.1 Organization", "6.2.1 Due Organization")
        pattern1 = r'(?:^|\n)\s*(\d+(?:\.\d+)+)\s+([A-Z][^\n]{0,100})\s*\n(.*?)(?=\n\s*\d+\.\d+|$)'
        matches1 = re.finditer(pattern1, warranties_section, re.MULTILINE | re.DOTALL)
        
        for match in matches1:
            warranty_number = match.group(1)
            warranty_title = match.group(2).strip()
            warranty_text = match.group(3).strip()[:1000]  # Limit length
            
            if warranty_title and len(warranty_text) > 20:
                # Determine party (usually Seller for warranties)
                party = "Seller"
                if "buyer" in warranty_text.lower() and "warrant" in warranty_text.lower():
                    party = "Buyer"
                
                # Extract qualifiers
                qualifiers = []
                if "knowledge" in warranty_text.lower():
                    qualifiers.append("to Seller's Knowledge")
                if "disclosed" in warranty_text.lower() or "disclosure" in warranty_text.lower():
                    qualifiers.append("except as disclosed")
                
                warranties.append({
                    "id": f"warranty_{document_id}_{warranty_number.replace('.', '_')}",
                    "name": warranty_title,
                    "node_type": NodeType.WARRANTY.value,
                    "document_id": document_id,
                    "matter_id": matter_id,
                    "properties": {
                        "warranty_number": warranty_number,
                        "warranty_title": warranty_title,
                        "warranty_text": warranty_text,
                        "party": party,
                        "qualifiers": qualifiers,
                        "clause_reference": warranty_number,
                        "confidence": 0.85
                    }
                })
        
        # Pattern 2: Bullet point warranties
        pattern2 = r'[-•]\s*([A-Z][^\n]{0,100})\s*\n(.*?)(?=\n\s*[-•]|$)'
        matches2 = re.finditer(pattern2, warranties_section, re.MULTILINE | re.DOTALL)
        
        for i, match in enumerate(matches2):
            warranty_title = match.group(1).strip()
            warranty_text = match.group(2).strip()[:1000]
            
            if warranty_title and len(warranty_text) > 20:
                warranties.append({
                    "id": f"warranty_{document_id}_bullet_{i}",
                    "name": warranty_title,
                    "node_type": NodeType.WARRANTY.value,
                    "document_id": document_id,
                    "matter_id": matter_id,
                    "properties": {
                        "warranty_title": warranty_title,
                        "warranty_text": warranty_text,
                        "party": "Seller",
                        "qualifiers": [],
                        "confidence": 0.80
                    }
                })
        
        return warranties
