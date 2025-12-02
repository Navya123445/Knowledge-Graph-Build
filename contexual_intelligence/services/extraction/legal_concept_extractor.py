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
                    r'\bbreach\b',
                    r'\bdefault\b',
                    r'\bviolation\b',
                    r'breach\s+of\s+(warranty|representation|covenant)',
                ],
                "keywords": ["breach", "default", "violation"]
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
        
        for concept_name, config in self.concept_patterns.items():
            # Check if any pattern matches
            found = False
            evidence = ""
            
            for pattern in config["patterns"]:
                match = re.search(pattern, clause.content, re.IGNORECASE)
                if match:
                    found = True
                    evidence = match.group(0)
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
        Extract legal concepts from entire document.
        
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
        
        logger.info(f"Extracted {len(all_concepts)} unique legal concepts from document")
        return all_concepts

