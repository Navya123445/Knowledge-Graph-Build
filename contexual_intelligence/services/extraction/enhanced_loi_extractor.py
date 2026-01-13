"""
Enhanced LOI Extraction Service

Extracts implicit terms, schedule references, and additional Decision Atoms
from LOI documents to enable comprehensive SPA draft generation.
"""

import re
import logging
from typing import List, Dict, Any, Optional
from config.schemas import Clause, DecisionAtom
from config.document_type_repository import get_document_config, get_extraction_patterns
from services.generation.llm_service import LLMService
from services.extraction.decision_atom_extractor import DecisionAtomExtractor
import uuid
from datetime import datetime

logger = logging.getLogger(__name__)


class EnhancedLOIExtractor:
    """
    Enhanced extraction service for LOI documents.
    
    Extracts:
    - Implicit terms referenced but not explicitly defined
    - Schedule references and structure
    - Additional Decision Atoms using document_type_repository patterns
    - Cross-references to SPA clauses
    """
    
    def __init__(
        self,
        llm_service: Optional[LLMService] = None,
        decision_atom_extractor: Optional[DecisionAtomExtractor] = None
    ):
        """
        Initialize Enhanced LOI Extractor.
        
        Args:
            llm_service: Optional LLMService instance
            decision_atom_extractor: Optional DecisionAtomExtractor instance
        """
        self.llm_service = llm_service or LLMService()
        self.decision_atom_extractor = decision_atom_extractor or DecisionAtomExtractor(llm_service)
        
    def extract_implicit_terms(
        self,
        document_content: str,
        clauses: List[Clause],
        document_id: str,
        matter_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract implicit terms that are referenced but not explicitly defined in LOI.
        
        Examples:
        - "as set forth in the SPA" → extract SPA references
        - "per Schedule X" → extract schedule references
        - "customary M&A terms" → infer standard terms
        - "subject to adjustment" → extract adjustment mechanics
        
        Args:
            document_content: Full document content
            clauses: List of extracted clauses
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            List of implicit term dictionaries
        """
        implicit_terms = []
        
        # Pattern 1: Schedule references
        schedule_refs = self._extract_schedule_references(document_content, clauses)
        implicit_terms.extend(schedule_refs)
        
        # Pattern 2: SPA/definitive agreement references
        spa_refs = self._extract_spa_references(document_content)
        implicit_terms.extend(spa_refs)
        
        # Pattern 3: Implicit standard terms (customary, standard, etc.)
        standard_terms = self._extract_standard_term_references(document_content)
        implicit_terms.extend(standard_terms)
        
        # Pattern 4: Adjustment mechanics
        adjustment_mechanics = self._extract_adjustment_mechanics(document_content)
        implicit_terms.extend(adjustment_mechanics)
        
        # Pattern 5: Cross-references to future documents
        cross_refs = self._extract_cross_references(document_content)
        implicit_terms.extend(cross_refs)
        
        # PHASE 1.3: NEW - Extract implicit legal concepts
        implicit_concepts = self._extract_implicit_legal_concepts(document_content, clauses)
        implicit_terms.extend(implicit_concepts)
        
        logger.info(f"Extracted {len(implicit_terms)} implicit terms from LOI")
        return implicit_terms
    
    def _extract_schedule_references(
        self,
        document_content: str,
        clauses: List[Clause]
    ) -> List[Dict[str, Any]]:
        """Extract schedule references from LOI."""
        schedule_refs = []
        
        # Pattern: "Schedule X", "Schedule 1.1", "as set forth in Schedule X"
        patterns = [
            r'(?:Schedule|Schedule\s+)(\d+\.?\d*[A-Z]?)\s*(?:of|to|in|attached|hereto)',
            r'(?:as\s+set\s+forth\s+in|defined\s+in|referenced\s+in|per|pursuant\s+to)\s+(?:Schedule|Schedule\s+)(\d+\.?\d*[A-Z]?)',
            r'(?:Schedule|Schedule\s+)(\d+\.?\d*[A-Z]?)\s*(?:shall|will|may|contains|includes)',
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, document_content, re.IGNORECASE)
            for match in matches:
                schedule_num = match.group(1) if match.lastindex else match.group(0)
                schedule_refs.append({
                    "type": "schedule_reference",
                    "name": f"Schedule {schedule_num}",
                    "schedule_number": schedule_num,
                    "reference_text": match.group(0),
                    "context": self._get_context(document_content, match.start(), match.end()),
                    "confidence": 0.9
                })
        
        # Deduplicate
        seen = set()
        unique_refs = []
        for ref in schedule_refs:
            key = (ref["name"], ref.get("schedule_number"))
            if key not in seen:
                seen.add(key)
                unique_refs.append(ref)
        
        logger.debug(f"Extracted {len(unique_refs)} schedule references")
        return unique_refs
    
    def _extract_spa_references(self, document_content: str) -> List[Dict[str, Any]]:
        """Extract references to SPA or definitive agreements."""
        spa_refs = []
        
        patterns = [
            r'(?:SPA|Stock\s+Purchase\s+Agreement|Share\s+Purchase\s+Agreement|definitive\s+agreement|definitive\s+agreements)',
            r'(?:as\s+set\s+forth\s+in|defined\s+in|referenced\s+in|per|pursuant\s+to)\s+(?:the\s+)?(?:SPA|Stock\s+Purchase\s+Agreement)',
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, document_content, re.IGNORECASE)
            for match in matches:
                spa_refs.append({
                    "type": "spa_reference",
                    "name": "SPA Reference",
                    "reference_text": match.group(0),
                    "context": self._get_context(document_content, match.start(), match.end()),
                    "confidence": 0.85
                })
        
        # Deduplicate
        seen = set()
        unique_refs = []
        for ref in spa_refs:
            key = ref["reference_text"]
            if key not in seen:
                seen.add(key)
                unique_refs.append(ref)
        
        logger.debug(f"Extracted {len(unique_refs)} SPA references")
        return unique_refs
    
    def _extract_standard_term_references(self, document_content: str) -> List[Dict[str, Any]]:
        """Extract references to standard/customary terms."""
        standard_terms = []
        
        # Pattern: "customary", "standard", "typical", "usual"
        patterns = [
            r'(?:customary|standard|typical|usual|normal|conventional)\s+(?:M&A|M\s*&\s*A|merger\s+and\s+acquisition|transaction|deal|agreement|terms|provisions|warranties|indemnities|representations|covenants)',
            r'(?:in\s+accordance\s+with|consistent\s+with|following)\s+(?:customary|standard|typical|usual)\s+(?:M&A|M\s*&\s*A|market|industry)\s+(?:practice|terms|provisions)',
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, document_content, re.IGNORECASE)
            for match in matches:
                standard_terms.append({
                    "type": "standard_term_reference",
                    "name": "Standard M&A Terms",
                    "reference_text": match.group(0),
                    "context": self._get_context(document_content, match.start(), match.end()),
                    "confidence": 0.7,
                    "inference": "Should use standard market terms for mid-market M&A"
                })
        
        logger.debug(f"Extracted {len(standard_terms)} standard term references")
        return standard_terms
    
    def _extract_adjustment_mechanics(self, document_content: str) -> List[Dict[str, Any]]:
        """Extract adjustment mechanics (working capital, net debt, etc.)."""
        adjustments = []
        
        patterns = [
            r'(?:subject\s+to|pursuant\s+to|per|in\s+accordance\s+with)\s+(?:customary|standard|typical|usual)?\s*(?:net\s+debt|working\s+capital|purchase\s+price)\s*(?:adjustment|adjustments|true-up|true\s+up)',
            r'(?:post-closing|post\s+closing|after\s+closing)\s+(?:adjustment|adjustments|true-up|true\s+up)\s+(?:based\s+on|for|of)\s+(?:actual|final|closing)\s+(?:net\s+debt|working\s+capital)',
            r'(?:purchase\s+price|base\s+purchase\s+price)\s+(?:shall\s+be|will\s+be|is)\s+(?:subject\s+to|adjusted\s+by|adjusted\s+for)\s+(?:net\s+debt|working\s+capital)',
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, document_content, re.IGNORECASE)
            for match in matches:
                adjustments.append({
                    "type": "adjustment_mechanic",
                    "name": "Purchase Price Adjustment",
                    "reference_text": match.group(0),
                    "context": self._get_context(document_content, match.start(), match.end()),
                    "confidence": 0.85,
                    "inference": "Requires working capital and net debt adjustment mechanics"
                })
        
        logger.debug(f"Extracted {len(adjustments)} adjustment mechanics")
        return adjustments
    
    def _extract_cross_references(self, document_content: str) -> List[Dict[str, Any]]:
        """Extract cross-references to future documents or sections."""
        cross_refs = []
        
        patterns = [
            r'(?:as\s+set\s+forth\s+in|defined\s+in|referenced\s+in|per|pursuant\s+to)\s+(?:the\s+)?(?:SPA|definitive\s+agreement|ancillary\s+documents|transaction\s+documents)',
            r'(?:will\s+be|shall\s+be|to\s+be)\s+(?:set\s+forth\s+in|defined\s+in|included\s+in|addressed\s+in)\s+(?:the\s+)?(?:SPA|definitive\s+agreement)',
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, document_content, re.IGNORECASE)
            for match in matches:
                cross_refs.append({
                    "type": "cross_reference",
                    "name": "Future Document Reference",
                    "reference_text": match.group(0),
                    "context": self._get_context(document_content, match.start(), match.end()),
                    "confidence": 0.8
                })
        
        logger.debug(f"Extracted {len(cross_refs)} cross-references")
        return cross_refs
    
    def extract_additional_decision_atoms(
        self,
        clauses: List[Clause],
        document_id: str,
        matter_id: Optional[str] = None,
        document_type: Optional[str] = None,
        document_title: Optional[str] = None
    ) -> List[DecisionAtom]:
        """
        Extract additional Decision Atoms from LOI using enhanced patterns.
        
        Uses document_type_repository patterns for LOI to extract more atoms.
        
        Args:
            clauses: List of clauses
            document_id: Document identifier
            matter_id: Optional matter identifier
            document_type: Document type
            document_title: Document title
            
        Returns:
            List of additional DecisionAtom objects
        """
        additional_atoms = []
        
        # Get extraction patterns from document_type_repository
        extraction_patterns = get_extraction_patterns(
            document_type=document_type,
            document_title=document_title,
            document_type_key="loi"
        )
        
        # If no LOI-specific patterns, use SPA patterns as fallback (they're similar)
        if not extraction_patterns:
            extraction_patterns = get_extraction_patterns(
                document_type="SPA",
                document_type_key="spa"
            )
        
        # Extract from each clause using enhanced patterns
        for clause in clauses:
            # Use standard Decision Atom extractor
            atoms = self.decision_atom_extractor.extract_from_clause(
                clause=clause,
                document_id=document_id,
                matter_id=matter_id,
                document_type=document_type,
                document_title=document_title
            )
            additional_atoms.extend(atoms)
            
            # Also extract using document_type_repository patterns if available
            if extraction_patterns and "node_patterns" in extraction_patterns:
                pattern_atoms = self._extract_using_patterns(
                    clause=clause,
                    patterns=extraction_patterns["node_patterns"],
                    document_id=document_id,
                    matter_id=matter_id
                )
                additional_atoms.extend(pattern_atoms)
        
        logger.info(f"Extracted {len(additional_atoms)} additional Decision Atoms from LOI")
        return additional_atoms
    
    def _extract_using_patterns(
        self,
        clause: Clause,
        patterns: List[Dict[str, Any]],
        document_id: str,
        matter_id: Optional[str] = None
    ) -> List[DecisionAtom]:
        """Extract Decision Atoms using patterns from document_type_repository."""
        atoms = []
        clause_content = clause.content if hasattr(clause, 'content') else str(clause)
        
        for pattern_config in patterns:
            try:
                pattern = pattern_config.get("pattern")
                if not pattern:
                    continue
                
                # Extract using regex pattern
                matches = re.finditer(pattern, clause_content, re.IGNORECASE)
                for match in matches:
                    # Create DecisionAtom from match
                    atom_name = self._infer_atom_name_from_pattern(pattern_config, match)
                    if atom_name:
                        atom = DecisionAtom(
                            atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                            name=atom_name,
                            value=self._extract_value_from_match(match, pattern_config),
                            value_type=self._infer_value_type(match, pattern_config),
                            source_type="LOI",
                            source_ref=clause.id,
                            confidence_score=pattern_config.get("confidence_threshold", 0.8),
                            matter_id=matter_id,
                            clause_id=clause.id,
                            tenant_id="default",
                            metadata={
                                "extracted_via": "enhanced_loi_extractor",
                                "pattern_id": pattern_config.get("pattern_id"),
                                "context": match.group(0)[:500]
                            }
                        )
                        atoms.append(atom)
            except Exception as e:
                logger.warning(f"Error extracting with pattern {pattern_config.get('pattern_id')}: {e}")
                continue
        
        return atoms
    
    def _infer_atom_name_from_pattern(
        self,
        pattern_config: Dict[str, Any],
        match: re.Match
    ) -> Optional[str]:
        """Infer Decision Atom name from pattern configuration."""
        # Try to get name from pattern config
        properties = pattern_config.get("properties", {})
        if "extract_name" in properties:
            name = properties["extract_name"]
            if isinstance(name, int):
                # Extract from match group
                if match.lastindex and name <= match.lastindex:
                    return match.group(name).strip()
            else:
                return str(name)
        
        # Fallback: infer from pattern_id
        pattern_id = pattern_config.get("pattern_id", "")
        if "purchase_price" in pattern_id:
            return "purchase_price"
        elif "working_capital" in pattern_id:
            return "working_capital"
        elif "net_debt" in pattern_id:
            return "net_debt"
        elif "cap_percent" in pattern_id:
            return "cap_percent"
        elif "basket" in pattern_id:
            return "basket_amount"
        elif "survival" in pattern_id:
            return "survival_general_months"
        elif "escrow" in pattern_id:
            return "escrow_percent"
        
        return None
    
    def _extract_value_from_match(
        self,
        match: re.Match,
        pattern_config: Dict[str, Any]
    ) -> Any:
        """Extract value from regex match based on pattern configuration."""
        properties = pattern_config.get("properties", {})
        
        # Try to extract value
        if "extract_value" in properties:
            if isinstance(properties["extract_value"], int):
                if match.lastindex and properties["extract_value"] <= match.lastindex:
                    value_str = match.group(properties["extract_value"])
                    # Try to parse as number
                    try:
                        # Remove commas and parse
                        cleaned = value_str.replace(",", "")
                        if "." in cleaned:
                            return float(cleaned)
                        else:
                            return int(cleaned)
                    except:
                        return value_str
        
        # Fallback: return first group
        if match.lastindex:
            return match.group(1) if match.lastindex >= 1 else match.group(0)
        
        return match.group(0)
    
    def _infer_value_type(
        self,
        match: re.Match,
        pattern_config: Dict[str, Any]
    ) -> str:
        """Infer value type from match and pattern."""
        value = self._extract_value_from_match(match, pattern_config)
        
        if isinstance(value, (int, float)):
            return "float" if isinstance(value, float) else "int"
        elif isinstance(value, str):
            # Check if it's a number string
            try:
                float(value.replace(",", ""))
                return "float"
            except:
                return "string"
        
        return "string"
    
    def _get_context(
        self,
        text: str,
        start: int,
        end: int,
        context_window: int = 200
    ) -> str:
        """Get context around a match."""
        context_start = max(0, start - context_window)
        context_end = min(len(text), end + context_window)
        return text[context_start:context_end]
    
    def _extract_implicit_legal_concepts(
        self,
        document_content: str,
        clauses: List[Clause]
    ) -> List[Dict[str, Any]]:
        """
        PHASE 1.3: Extract implicit legal concepts that are referenced but not explicitly defined.
        
        Examples:
        - "OrdinaryCourseOfBusiness" - referenced via "ordinary course", "consistent with past practice"
        - "MaterialAdverseEffect" - referenced via "material adverse effect", "materially adversely affect"
        - "KnowledgeQualifier" - referenced via "to Seller's Knowledge", "to the best of knowledge"
        
        Args:
            document_content: Full document content
            clauses: List of extracted clauses
            
        Returns:
            List of implicit concept dictionaries
        """
        implicit_concepts = []
        
        # Define detection patterns for implicit concepts
        IMPLICIT_CONCEPT_PATTERNS = {
            'OrdinaryCourseOfBusiness': {
                'patterns': [
                    r'ordinary\s+course\s+of\s+business',
                    r'consistent\s+with\s+past\s+practice',
                    r'normal\s+business\s+operations',
                    r'customary\s+business\s+practices',
                    r'in\s+the\s+ordinary\s+course'
                ],
                'confidence': 0.85
            },
            'MaterialAdverseEffect': {
                'patterns': [
                    r'material\s+adverse\s+effect',
                    r'materially\s+adversely\s+affect',
                    r'MAE',
                    r'except\s+to\s+the\s+extent.*material',
                    r'material\s+adverse\s+change'
                ],
                'confidence': 0.9
            },
            'KnowledgeQualifier': {
                'patterns': [
                    r"to\s+(?:the\s+)?(?:Seller'?s|Buyer'?s|Party'?s)\s+knowledge",
                    r"to\s+the\s+best\s+of\s+(?:Seller'?s|Buyer'?s|Party'?s)\s+knowledge",
                    r"(?:Seller'?s|Buyer'?s|Party'?s)\s+actual\s+knowledge",
                    r"to\s+(?:Seller'?s|Buyer'?s|Party'?s)\s+actual\s+knowledge"
                ],
                'confidence': 0.85
            },
            'DisclosedInformation': {
                'patterns': [
                    r'disclosed\s+information',
                    r'fairly\s+disclosed',
                    r'disclosure\s+schedule',
                    r'disclosed\s+in\s+the\s+disclosure\s+schedule',
                    r'except\s+as\s+disclosed'
                ],
                'confidence': 0.8
            }
        }
        
        # Search for each implicit concept
        for concept_name, config in IMPLICIT_CONCEPT_PATTERNS.items():
            found = False
            evidence_text = ""
            context = ""
            page_number = None
            
            for pattern in config['patterns']:
                matches = list(re.finditer(pattern, document_content, re.IGNORECASE))
                if matches:
                    found = True
                    # Use first match for evidence
                    match = matches[0]
                    evidence_text = match.group(0)
                    context = self._get_context(document_content, match.start(), match.end(), 300)
                    
                    # Try to find page number from clause
                    # Check if match text appears in any clause content
                    for clause in clauses:
                        clause_content = clause.content if hasattr(clause, 'content') else str(clause)
                        if evidence_text in clause_content or evidence_text.lower() in clause_content.lower():
                            page_number = clause.start_page if hasattr(clause, 'start_page') else None
                            break
                    
                    break
            
            if found:
                implicit_concepts.append({
                    "type": "implicit_legal_concept",
                    "name": concept_name,
                    "reference_text": evidence_text,
                    "context": context,
                    "page_number": page_number,
                    "confidence": config['confidence'],
                    "extraction_method": "pattern_matching",
                    "definition": self._infer_concept_definition(concept_name, context)
                })
                logger.debug(f"Found implicit concept: {concept_name}")
        
        # Also use LLM for more sophisticated detection
        try:
            llm_concepts = self._llm_extract_implicit_concepts(document_content, clauses)
            implicit_concepts.extend(llm_concepts)
        except Exception as e:
            logger.warning(f"LLM implicit concept extraction failed: {e}")
        
        logger.info(f"Extracted {len(implicit_concepts)} implicit legal concepts")
        return implicit_concepts
    
    def _infer_concept_definition(
        self,
        concept_name: str,
        context: str
    ) -> str:
        """Infer a definition for an implicit concept based on context."""
        definitions = {
            'OrdinaryCourseOfBusiness': 'the conduct of business in the ordinary course, consistent with past practice',
            'MaterialAdverseEffect': 'a material adverse effect on the business, operations, or financial condition',
            'KnowledgeQualifier': "to the knowledge of the specified party, based on actual knowledge",
            'DisclosedInformation': 'information fairly disclosed in the disclosure schedules or other disclosed materials'
        }
        
        base_definition = definitions.get(concept_name, f'{concept_name} as referenced in the document')
        
        # Enhance with context if available
        if context and len(context) > 50:
            # Extract key phrases from context
            key_phrases = re.findall(r'[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*', context[:200])
            if key_phrases:
                enhanced = f"{base_definition} (context: {', '.join(key_phrases[:3])})"
                return enhanced[:300]  # Limit length
        
        return base_definition
    
    def _llm_extract_implicit_concepts(
        self,
        document_content: str,
        clauses: List[Clause]
    ) -> List[Dict[str, Any]]:
        """Use LLM to extract implicit legal concepts."""
        try:
            prompt = f"""Analyze the following legal document and identify implicit legal concepts that are referenced but not explicitly defined.

Document excerpt:
{document_content[:4000]}

Look for:
1. "OrdinaryCourseOfBusiness" - references to "ordinary course", "consistent with past practice", "normal business operations"
2. "MaterialAdverseEffect" - references to "material adverse effect", "materially adversely affect", warranty qualifications
3. "KnowledgeQualifier" - references to "to Seller's Knowledge", "to the best of knowledge", "actual knowledge"
4. "DisclosedInformation" - references to "disclosed information", "fairly disclosed", "disclosure schedule"

For each concept found, provide:
- concept_name: The canonical name
- evidence_text: The exact phrase from the document
- context: Surrounding text (200 chars)
- confidence: 0.0-1.0

Return JSON array:
[
  {{
    "concept_name": "OrdinaryCourseOfBusiness",
    "evidence_text": "in the ordinary course of business",
    "context": "...",
    "confidence": 0.9
  }}
]

Return ONLY valid JSON, no explanations."""

            response = self.llm_service.generate_text(
                prompt=prompt,
                max_tokens=1000
            )
            
            # Parse JSON response with robust error handling
            import json
            concepts = []
            
            try:
                # Clean response
                json_str = response.strip()
                
                # Remove markdown code blocks if present
                if '```json' in json_str:
                    json_str = re.sub(r'```json\s*', '', json_str)
                    json_str = re.sub(r'```\s*$', '', json_str)
                elif '```' in json_str:
                    json_str = re.sub(r'```\s*', '', json_str)
                
                # Find JSON array
                start = json_str.find('[')
                end = json_str.rfind(']') + 1
                if start >= 0 and end > start:
                    json_str = json_str[start:end]
                
                # Try to parse JSON
                if json_str.strip():
                    concepts = json.loads(json_str)
                    
                    # Validate it's a list
                    if not isinstance(concepts, list):
                        concepts = []
                else:
                    logger.debug("LLM returned empty response for implicit concepts")
                    concepts = []
                    
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse LLM JSON response for implicit concepts: {e}. Response: {response[:200]}")
                concepts = []
            except Exception as e:
                logger.warning(f"Error parsing implicit concepts JSON: {e}")
                concepts = []
            
            # Convert to implicit term format
            implicit_concepts = []
            for concept in concepts:
                if not isinstance(concept, dict):
                    continue
                    
                concept_name = concept.get("concept_name")
                if not concept_name:
                    continue
                    
                implicit_concepts.append({
                    "type": "implicit_legal_concept",
                    "name": concept_name,
                    "reference_text": concept.get("evidence_text", ""),
                    "context": concept.get("context", ""),
                    "confidence": concept.get("confidence", 0.8),
                    "extraction_method": "llm",
                    "definition": self._infer_concept_definition(concept_name, concept.get("context", ""))
                })
                logger.debug(f"Found implicit concept: {concept_name}")
            
            return implicit_concepts
            
        except Exception as e:
            logger.warning(f"LLM implicit concept extraction error: {e}")
            return []
    
    def convert_implicit_terms_to_atoms(
        self,
        implicit_terms: List[Dict[str, Any]],
        document_id: str,
        matter_id: Optional[str] = None
    ) -> List[DecisionAtom]:
        """
        Convert key implicit terms to Decision Atoms for use in draft generation.
        
        Converts terms like:
        - Mexico Assets → mexico_assets Decision Atom
        - Carve-Out → carve_out Decision Atom
        - Transitional Services → transitional_services Decision Atom
        
        Args:
            implicit_terms: List of implicit term dictionaries
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            List of DecisionAtom objects created from implicit terms
        """
        atoms = []
        
        # Key terms to convert to Decision Atoms
        key_terms_mapping = {
            "mexico_assets": ["mexico assets", "mexico asset", "assets in mexico", "liabilities in mexico"],
            "carve_out": ["carve-out", "carve out", "carve-out step plan", "carve out step plan", "separation"],
            "transitional_services": ["transitional services", "transition services", "tsa", "transitional service agreement"],
            "works_council_consultation": ["works council", "works council consultation", "employee consultation"],
            "carve_out_actions_condition": ["carve-out actions", "carve out actions", "separation actions"],
            "due_diligence_condition": ["due diligence", "diligence"]
        }
        
        for implicit_term in implicit_terms:
            term_name = implicit_term.get("name", "").lower()
            term_type = implicit_term.get("type", "").lower()
            term_context = implicit_term.get("context", "").lower()
            reference_text = implicit_term.get("reference_text", "").lower()
            
            # Check each key term
            for atom_name, search_terms in key_terms_mapping.items():
                # Check if this implicit term matches any search term
                matches = any(
                    search_term in term_name or 
                    search_term in term_context or 
                    search_term in reference_text
                    for search_term in search_terms
                )
                
                if matches:
                    # Create Decision Atom
                    atom = DecisionAtom(
                        atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                        name=atom_name,
                        value=True,  # Boolean indicating presence
                        value_type="boolean",
                        source_type="LOI",
                        source_ref=document_id,
                        confidence_score=implicit_term.get("confidence", 0.85),
                        matter_id=matter_id,
                        clause_id=None,  # Document-level
                        tenant_id="default",
                        metadata={
                            "extracted_via": "enhanced_loi_extractor",
                            "from_implicit_term": True,
                            "original_term": implicit_term.get("name", ""),
                            "context": implicit_term.get("context", "")[:500]
                        }
                    )
                    atoms.append(atom)
                    logger.debug(f"Converted implicit term '{implicit_term.get('name', '')}' to Decision Atom '{atom_name}'")
                    break  # Only create one atom per implicit term
        
        # Deduplicate by atom name (keep highest confidence)
        seen = {}
        for atom in atoms:
            if atom.name not in seen or atom.confidence_score > seen[atom.name].confidence_score:
                seen[atom.name] = atom
        
        unique_atoms = list(seen.values())
        logger.info(f"Converted {len(unique_atoms)} implicit terms to Decision Atoms")
        return unique_atoms
    
    def map_to_spa_clauses(
        self,
        decision_atoms: List[DecisionAtom],
        implicit_terms: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Map LOI Decision Atoms and implicit terms to SPA clauses.
        
        Uses document_type_repository to determine SPA clause mappings.
        
        Args:
            decision_atoms: List of Decision Atoms from LOI
            implicit_terms: List of implicit terms
            
        Returns:
            Dictionary mapping SPA clause types to relevant atoms/terms
        """
        mapping = {}
        
        # Get SPA document config to understand clause structure
        spa_config = get_document_config(document_type="SPA", document_type_key="spa")
        
        # Map atoms to clause types based on their names
        clause_mappings = {
            "indemnification": ["cap_percent", "basket_amount", "basket_type", "survival_general_months", 
                              "survival_fundamental_months", "escrow_percent", "escrow_duration", "de_minimis"],
            "purchase_price": ["purchase_price", "base_purchase_price", "enterprise_value", "currency"],
            "adjustments": ["working_capital", "net_debt", "adjustment_principles"],
            "representations_warranties": ["warranty_survival", "knowledge_qualifier"],
            "covenants": ["covenant_period", "non_compete_period"],
            "conditions_precedent": ["closing_date", "regulatory_approvals"],
            "governing_law": ["governing_law", "dispute_resolution", "jurisdiction"],
            "definitions": ["business", "effective_time", "business_day", "applicable_law"]
        }
        
        for clause_type, atom_names in clause_mappings.items():
            relevant_atoms = [
                atom for atom in decision_atoms
                if any(name in atom.name.lower() for name in atom_names)
            ]
            
            relevant_terms = [
                term for term in implicit_terms
                if clause_type in term.get("type", "").lower() or
                   any(name in term.get("name", "").lower() for name in atom_names)
            ]
            
            if relevant_atoms or relevant_terms:
                mapping[clause_type] = {
                    "decision_atoms": [
                        {"name": atom.name, "value": atom.value, "value_type": atom.value_type}
                        for atom in relevant_atoms
                    ],
                    "implicit_terms": relevant_terms
                }
        
        logger.info(f"Mapped LOI content to {len(mapping)} SPA clause types")
        return mapping

