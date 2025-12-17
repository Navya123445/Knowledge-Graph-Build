"""
Legal Concept Extractor

Extracts implicit legal concepts that are critical for SPAs:
- Material Adverse Effect (MAE)
- Breach
- Indemnification
- Third Party Consent
- Knowledge Qualifiers
- Disclosure limitations
"""

from typing import List, Dict, Any, Optional
from config.schemas import Clause
import logging
import re
import uuid
from datetime import datetime

logger = logging.getLogger(__name__)


class LegalConceptExtractor:
    """
    Extracts LegalConcept nodes from clauses.
    
    These are often implicit but critical concepts like:
    - Material Adverse Effect
    - Breach/Default
    - Indemnification
    - Third Party Consent
    """
    
    def __init__(self):
        # Patterns for detecting legal concepts
        self.concept_patterns = {
            "MaterialAdverseEffect": {
                "patterns": [
                    r'material\s+adverse\s+(effect|change|impact)',
                    r'MAE\b',
                    r'materially\s+adverse',
                ],
                "keywords": ["material", "adverse", "effect", "change", "impact"]
            },
            "Breach": {
                "patterns": [
                    r'\bbreach\b',  # Word boundary ensures exact match
                    r'\bdefault\b',
                    r'\bviolation\b',
                    r'breach\s+of\s+(warranty|representation|covenant|clause|agreement)',
                    r'breach\s+of\s+clause\s+[\d\.]+',  # "breach of clause 8.14.3"
                    r'brcealh',  # OCR error variant
                    r'br\s*e\s*a\s*c\s*h',  # OCR spacing errors
                ],
                "keywords": ["breach", "default", "violation", "brcealh"]
            },
            "Indemnification": {
                "patterns": [
                    r'\bindemnif(y|ication)\b',
                    r'hold\s+harmless',
                    r'defend\s+and\s+indemnify',
                ],
                "keywords": ["indemnify", "indemnification", "hold harmless", "defend"]
            },
            "ThirdPartyConsent": {
                "patterns": [
                    r'third\s+party\s+consent',
                    r'consent\s+of\s+third\s+part(y|ies)',
                    r'required\s+consent',
                ],
                "keywords": ["third party", "consent", "approval"]
            },
            "KnowledgeQualifier": {
                "patterns": [
                    r'to\s+the\s+(Seller|Buyer|Party)\'?s?\s+[Kk]nowledge',
                    r'to\s+the\s+best\s+of\s+.*\s+knowledge',
                    r'actual\s+knowledge',
                ],
                "keywords": ["knowledge", "actual knowledge", "best knowledge"]
            },
            "DisclosureLimitation": {
                "patterns": [
                    r'[Ff]airly\s+[Dd]isclosed',
                    r'disclosed\s+in\s+.*\s+[Ss]chedule',
                    r'except\s+as\s+disclosed',
                ],
                "keywords": ["fairly disclosed", "disclosed", "disclosure"]
            },
            "SurvivalPeriod": {
                "patterns": [
                    r'surviv(e|al|ing)',
                    r'(shall|will)\s+survive',
                    r'survival\s+period',
                ],
                "keywords": ["survive", "survival", "surviving"]
            },
            "TimePeriod": {
                "patterns": [
                    r'within\s+(\d+)\s+(?:Business\s+)?(?:Day|Days|Month|Months|Year|Years)',
                    r'for\s+a\s+period\s+of\s+(\d+)\s+(?:Business\s+)?(?:Day|Days|Month|Months|Year|Years)',
                    r'during\s+(\d+)\s+(?:Business\s+)?(?:Day|Days|Month|Months|Year|Years)',
                    r'(?:within|during|for\s+a\s+period\s+of|for|within\s+a\s+period)\s+(\d+)\s+(?:Business\s+)?(?:Day|Days|Month|Months|Year|Years)\s*(?:from|after|following)?',
                ],
                "keywords": ["time period", "period", "duration", "within", "during", "for a period"]
            },
            "LiabilityCap": {
                "patterns": [
                    r'cap\s+on\s+liability',
                    r'maximum\s+liability',
                    r'(shall|will)\s+not\s+exceed',
                    r'limited\s+to',
                ],
                "keywords": ["cap", "maximum", "liability", "limited"]
            },
            "Basket": {
                "patterns": [
                    r'\bbasket\b',
                    r'threshold\s+amount',
                    r'de\s+minimis',
                ],
                "keywords": ["basket", "threshold", "de minimis"]
            },
            "GoverningLaw": {
                "patterns": [
                    r'governed\s+by\s+.*\s+law',
                    r'governing\s+law',
                    r'laws\s+of\s+(Delaware|New York|England)',
                ],
                "keywords": ["governing law", "governed by"]
            }
        }
    
    def extract_from_clause(
        self,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract LegalConcept nodes from a clause.
        
        Args:
            clause: Clause object
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            List of legal concept dictionaries
        """
        logger.debug(f"Extracting legal concepts from clause: {clause.id}")
        
        concepts = []
        
        # Normalize clause content for better matching
        clause_text_lower = clause.content.lower()
        
        for concept_name, config in self.concept_patterns.items():
            # Check if any pattern matches
            found = False
            evidence = ""
            
            # First try regex patterns (more precise)
            for pattern in config["patterns"]:
                match = re.search(pattern, clause.content, re.IGNORECASE)
                if match:
                    found = True
                    evidence = match.group(0)
                    break
            
            # If no regex match, try keyword-based matching (more lenient)
            # ENHANCED: Lower threshold for implicit concepts (MAE, ThirdPartyConsent)
            if not found and "keywords" in config:
                for keyword in config["keywords"]:
                    if keyword.lower() in clause_text_lower:
                        # Find the context around the keyword
                        keyword_lower = keyword.lower()
                        idx = clause_text_lower.find(keyword_lower)
                        if idx >= 0:
                            # Extract surrounding context (50 chars before and after)
                            start = max(0, idx - 50)
                            end = min(len(clause.content), idx + len(keyword) + 50)
                            evidence = clause.content[start:end].strip()
                            found = True
                            # For implicit concepts, accept even with partial keyword match
                            if concept_name in ["MaterialAdverseEffect", "ThirdPartyConsent", "Breach"]:
                                found = True  # Accept partial matches for implicit concepts
                    if found:
                        break
            
            if found:
                concept = self._create_concept_node(
                    concept_name=concept_name,
                    evidence=evidence,
                    clause=clause,
                    document_id=document_id,
                    matter_id=matter_id,
                    config=config
                )
                concepts.append(concept)
                logger.debug(f"Found concept: {concept_name} in clause {clause.id}")
        
        logger.info(f"Extracted {len(concepts)} legal concepts from clause {clause.id}")
        return concepts
    
    def _create_concept_node(
        self,
        concept_name: str,
        evidence: str,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str],
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create a LegalConcept node dictionary"""
        
        # Extract context (enhanced: 200 chars before and after for better value extraction)
        try:
            start = max(0, clause.content.index(evidence) - 200)
            end = min(len(clause.content), clause.content.index(evidence) + len(evidence) + 200)
            context = clause.content[start:end]
        except:
            context = evidence
        
        concept = {
            "id": f"concept_{uuid.uuid4().hex[:12]}",
            "concept_id": f"concept_{uuid.uuid4().hex[:12]}",
            "name": concept_name,
            "concept_type": concept_name,
            "definition_source": f"Clause {clause.title}",
            "triggers": self._extract_triggers(context, config),
            "qualifies": [],  # Will be populated when creating relationships
            "document_id": document_id,
            "matter_id": matter_id,
            "clause_id": clause.id,
            "tenant_id": "default",
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "evidence_text": context[:500],
            "confidence": 0.9,
            "metadata": {
                "extracted_from_clause": clause.title,
                "clause_type": clause.clause_type,
                "keywords": config.get("keywords", [])
            }
        }
        
        return concept
    
    def _extract_triggers(self, context: str, config: Dict[str, Any]) -> List[str]:
        """Extract what this concept triggers or affects"""
        triggers = []
        
        # Look for common trigger patterns
        trigger_patterns = [
            r'trigger(s|ing)?\s+(\w+)',
            r'result(s|ing)?\s+in\s+(\w+)',
            r'cause(s|ing)?\s+(\w+)',
            r'lead(s|ing)?\s+to\s+(\w+)',
        ]
        
        for pattern in trigger_patterns:
            matches = re.finditer(pattern, context, re.IGNORECASE)
            for match in matches:
                if len(match.groups()) >= 2:
                    triggers.append(match.group(2))
        
        return triggers[:3]  # Limit to 3
    
    def extract_from_document(
        self,
        document_content: str,
        clauses: List[Clause],
        document_id: str,
        matter_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract legal concepts from entire document with document-wide context.
        
        ENHANCED: Now checks document-wide context for implicit concepts that might
        not be explicitly stated in individual clauses (e.g., MAE, ThirdPartyConsent).
        
        Args:
            document_content: Full document text
            clauses: List of clauses
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            List of all legal concept dictionaries
        """
        logger.info(f"Extracting legal concepts from document: {document_id}")
        
        all_concepts = []
        concept_names_seen = set()
        
        # Extract from each clause
        for clause in clauses:
            concepts = self.extract_from_clause(clause, document_id, matter_id)
            
            # Deduplicate by concept name (only keep first occurrence)
            for concept in concepts:
                concept_name = concept.get("name")
                if concept_name not in concept_names_seen:
                    all_concepts.append(concept)
                    concept_names_seen.add(concept_name)
        
            # ENHANCED: Document-wide pattern matching for implicit concepts (Priority 3)
            # Check document content for concepts that might be referenced but not explicitly defined
            document_lower = document_content.lower()
            
            # FIXED: Lower confidence thresholds for implicit concepts (Priority 3)
            implicit_concepts = ["ThirdPartyConsent", "Breach", "TimePeriod", "MaterialAdverseEffect"]
            
            for concept_name, config in self.concept_patterns.items():
                # Skip if already found
                if concept_name in concept_names_seen:
                    continue
                
                # Check document-wide for implicit concepts
                found = False
                evidence = ""
                confidence = 0.9  # Default confidence
                
                # Lower confidence for implicit concepts (Priority 3)
                if concept_name in implicit_concepts:
                    confidence = 0.7  # Lower threshold for implicit concepts
                
                # Try regex patterns on full document (ENHANCED: OCR-tolerant)
                for pattern in config["patterns"]:
                    # Normalize whitespace for OCR tolerance
                    normalized_doc = re.sub(r'\s+', ' ', document_content)
                    match = re.search(pattern, normalized_doc, re.IGNORECASE)
                    if match:
                        found = True
                        evidence = match.group(0)
                        logger.debug(f"Found {concept_name} via pattern: {pattern[:50]}... (evidence: {evidence[:100]})")
                        break
                
                # If no regex match, try keyword-based matching on full document (ENHANCED)
                if not found and "keywords" in config:
                    for keyword in config["keywords"]:
                        # More lenient matching for implicit concepts
                        if concept_name in implicit_concepts:
                            # Check if any part of keyword appears
                            keyword_parts = keyword.split()
                            if any(part.lower() in document_lower for part in keyword_parts if len(part) > 3):
                                idx = document_lower.find(keyword.lower())
                                if idx == -1:
                                    # Try to find any part of the keyword
                                    for part in keyword_parts:
                                        if len(part) > 3:
                                            idx = document_lower.find(part.lower())
                                            if idx >= 0:
                                                break
                                if idx >= 0:
                                    start = max(0, idx - 200)
                                    end = min(len(document_content), idx + len(keyword) + 200)
                                    evidence = document_content[start:end].strip()
                                    found = True
                                    confidence = 0.6  # Lower confidence for partial matches
                                    logger.debug(f"Found {concept_name} via keyword: {keyword} (evidence: {evidence[:100]})")
                                    break
                        else:
                            # Standard exact keyword matching
                            if keyword.lower() in document_lower:
                                idx = document_lower.find(keyword.lower())
                                if idx >= 0:
                                    start = max(0, idx - 200)
                                    end = min(len(document_content), idx + len(keyword) + 200)
                                    evidence = document_content[start:end].strip()
                                    found = True
                                    logger.debug(f"Found {concept_name} via keyword: {keyword} (evidence: {evidence[:100]})")
                                    break
                
                # Create concept if found (FIXED: moved inside loop)
                if found:
                    # Create concept from document-wide match
                    # Create a dummy clause object for document-wide concepts
                    from config.schemas import Clause
                    dummy_clause = Clause(
                        id="document_wide",
                        title="Document",
                        content=document_content[:1000],
                        clause_type="document"
                    )
                    concept = self._create_concept_node(
                        concept_name=concept_name,
                        evidence=evidence,
                        clause=dummy_clause,
                        document_id=document_id,
                        matter_id=matter_id,
                        config=config
                    )
                    # Update confidence for implicit concepts (Priority 3)
                    concept["confidence"] = confidence
                    all_concepts.append(concept)
                    concept_names_seen.add(concept_name)
                    logger.debug(f"Found document-wide concept: {concept_name} (confidence: {confidence})")
        
        logger.info(f"Extracted {len(all_concepts)} unique legal concepts from document ({len([c for c in all_concepts if c.get('clause_id') == 'document_wide'])} from document-wide context)")
        return all_concepts

