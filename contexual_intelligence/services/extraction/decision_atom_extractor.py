"""
Decision Atom Extractor

LLM-powered extraction of Decision Atoms (typed legal terms) from documents.
Focused on LOI → SPA Indemnity workflow.
"""

import json
import re
from typing import List, Dict, Any, Optional
from config.schemas import DecisionAtom, Clause
from config.ontology_schema import TermType
from services.generation.llm_service import LLMService
import logging
import uuid
from datetime import datetime

logger = logging.getLogger(__name__)


class DecisionAtomExtractor:
    """
    Extracts Decision Atoms from legal documents using LLM.
    
    Decision Atoms are typed units of legal meaning:
    - cap_percent, basket_type, survival_general_months, escrow_percent, etc.
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None):
        """
        Initialize Decision Atom Extractor.
        
        Args:
            llm_service: Optional LLMService instance
        """
        self.llm_service = llm_service or LLMService()
    
    def extract_from_clause(
        self,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> List[DecisionAtom]:
        """
        Extract Decision Atoms from a single clause.
        
        This method is DYNAMIC and FLEXIBLE:
        - Extracts whatever Decision Atoms are present in the clause
        - Returns empty list if no Decision Atoms are found (this is normal)
        - Never fails - always returns a list (empty or with atoms)
        - Handles errors gracefully by returning empty list
        
        Args:
            clause: Clause object to extract from
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            List of DecisionAtom objects (empty list if none found - this is normal)
        """
        logger.debug(f"Extracting Decision Atoms from clause: {clause.id} (type: {clause.clause_type})")
        
        # Build extraction prompt based on clause type
        prompt = self._build_extraction_prompt(clause)
        
        try:
            # System prompt to enforce JSON output
            system_prompt = """You are a legal document analyst. You must respond with valid JSON only. Do not include any explanatory text, markdown formatting, or code blocks. Return only the JSON object. If no Decision Atoms are found, return {"decision_atoms": []}."""
            
            # Call LLM for extraction
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=1000
            )
            
            # Debug: Log LLM response (first 500 chars)
            logger.debug(f"LLM response (first 500 chars): {response[:500]}")
            
            # Parse LLM response
            decision_atoms = self._parse_llm_response(
                response=response,
                clause=clause,
                document_id=document_id,
                matter_id=matter_id
            )
            
            if len(decision_atoms) == 0:
                logger.debug(f"No Decision Atoms found in clause {clause.id} - this is normal and expected for some clauses")
            else:
                logger.info(f"Extracted {len(decision_atoms)} Decision Atoms from clause {clause.id}")
            
            return decision_atoms
            
        except Exception as e:
            # Never fail - return empty list on error
            logger.warning(f"Error extracting Decision Atoms from clause {clause.id}: {e}. Returning empty list.")
            return []
    
    def extract_from_document(
        self,
        document_content: str,
        clauses: List[Clause],
        document_id: str,
        matter_id: Optional[str] = None
    ) -> List[DecisionAtom]:
        """
        Extract Decision Atoms from entire document (all clauses).
        
        This method is DYNAMIC and FLEXIBLE:
        - Extracts whatever Decision Atoms are present across all clauses
        - Returns empty list if no Decision Atoms are found (this is normal)
        - Never fails - always returns a list (empty or with atoms)
        - Different documents will have different Decision Atoms - this is expected
        
        Args:
            document_content: Full document text
            clauses: List of extracted clauses
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            List of DecisionAtom objects from all clauses (empty list if none found - this is normal)
        """
        logger.info(f"Extracting Decision Atoms from document: {document_id} (processing {len(clauses)} clauses)")
        
        all_atoms = []
        
        # Extract from each clause (each clause may have 0 or more Decision Atoms)
        for clause in clauses:
            try:
                atoms = self.extract_from_clause(clause, document_id, matter_id)
                all_atoms.extend(atoms)
            except Exception as e:
                # Never fail on individual clause - continue processing
                logger.warning(f"Error extracting from clause {clause.id}, continuing: {e}")
                continue
        
        # Also try to extract from full document for document-level terms
        try:
            document_atoms = self._extract_document_level_atoms(
                document_content, document_id, matter_id
            )
            all_atoms.extend(document_atoms)
        except Exception as e:
            # Never fail on document-level extraction - continue
            logger.warning(f"Error extracting document-level atoms, continuing: {e}")
        
        if len(all_atoms) == 0:
            logger.info(f"No Decision Atoms extracted from document {document_id} - this is normal for some documents")
        else:
            logger.info(f"Total Decision Atoms extracted: {len(all_atoms)} (from {len(clauses)} clauses)")
        
        return all_atoms
    
    def _build_extraction_prompt(self, clause: Clause) -> str:
        """
        Build LLM prompt for Decision Atom extraction.
        
        This prompt is DYNAMIC - it extracts whatever Decision Atoms are present,
        not just a predefined list. The system gracefully handles documents with
        any combination of Decision Atoms (including none).
        
        Args:
            clause: Clause to extract from
        
        Returns:
            Prompt string
        """
        # Limit clause content for prompt
        clause_content = clause.content[:3000]  # First 3000 chars
        
        prompt = f"""You are a legal document analyst. Extract Decision Atoms (typed legal terms) from this {clause.clause_type} clause.

Clause Title: {clause.title}
Clause Content:
{clause_content}

Extract ANY Decision Atoms that are explicitly mentioned in the clause. Look for these common types (but extract ANY that you find, even if not in this list):

COMMON DECISION ATOMS (extract if found):
- cap_percent: Indemnification cap percentage (e.g., 10, 15, 100, 150) - return as float
- basket_type: Basket type - must be exactly one of: "first_dollar", "deductible", "tipping" - return as string
- basket_amount: Basket threshold amount in dollars - return as float
- survival_general_months: General representations survival period in months (e.g., 18, 24) - return as int
- survival_fundamental_months: Fundamental representations survival period in months (use -1 for indefinite) - return as int
- escrow_percent: Escrow holdback percentage (e.g., 5, 8, 10) - return as float
- escrow_duration: Escrow duration in months - return as int
- governing_law: Governing law jurisdiction (e.g., "Delaware", "New York") - return as string
- industry: Industry type (e.g., "Healthcare", "SaaS", "Manufacturing") - return as string
- notice_period: Notice period for claims in days or months - return as int
- de_minimis: De minimis threshold amount - return as float
- purchase_price: Purchase price amount - return as float
- deal_size: Deal size category - return as string
- dispute_resolution: Dispute resolution method (e.g., "arbitration", "litigation") - return as string
- knowledge_qualifier: Knowledge qualifier type - return as string

IMPORTANT INSTRUCTIONS:
1. Extract ONLY Decision Atoms that are EXPLICITLY mentioned in the clause
2. If a Decision Atom is NOT mentioned, DO NOT include it
3. If NO Decision Atoms are found, return an empty array: {{"decision_atoms": []}}
4. This is normal - not all documents contain all Decision Atoms
5. Return ONLY valid JSON, no explanatory text

Example response format:
{{
    "decision_atoms": [
        {{
            "name": "cap_percent",
            "value": 15.0,
            "value_type": "float",
            "confidence": 0.95,
            "context": "The indemnification cap shall not exceed 15% of the purchase price"
        }}
    ]
}}

If no Decision Atoms are found, return: {{"decision_atoms": []}}

Now extract Decision Atoms from the clause above (extract only what is present):"""
        
        return prompt
    
    def _parse_llm_response(
        self,
        response: str,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[DecisionAtom]:
        """
        Parse LLM response into DecisionAtom objects.
        
        Args:
            response: LLM response text
            clause: Source clause
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            List of DecisionAtom objects
        """
        decision_atoms = []
        
        try:
            # Try to extract JSON from response
            # First, try to find JSON object with decision_atoms
            json_match = re.search(r'\{[^{}]*"decision_atoms"[^{}]*\[.*?\]\s*\}', response, re.DOTALL)
            if json_match:
                json_str = json_match.group()
            else:
                # Try to find any JSON object
                json_match = re.search(r'\{.*\}', response, re.DOTALL)
                if json_match:
                    json_str = json_match.group()
                else:
                    # Use entire response if it looks like JSON
                    json_str = response.strip()
                    if not json_str.startswith('{'):
                        logger.warning(f"LLM response doesn't contain JSON: {response[:200]}")
                        return []
            
            # Clean up JSON string (remove markdown code blocks if present)
            json_str = re.sub(r'```json\s*', '', json_str)
            json_str = re.sub(r'```\s*', '', json_str)
            json_str = json_str.strip()
            
            data = json.loads(json_str)
            atoms_data = data.get("decision_atoms", [])
            
            logger.debug(f"Parsed {len(atoms_data)} Decision Atoms from JSON")
            
            for atom_data in atoms_data:
                try:
                    # Validate atom name
                    atom_name = atom_data.get("name")
                    if not atom_name:
                        logger.warning(f"Decision Atom missing name. Skipping.")
                        continue
                    
                    # Check if it's a known TermType, but allow custom names (with warning)
                    valid_term_types = [t.value for t in TermType]
                    if atom_name not in valid_term_types:
                        logger.info(f"Custom Decision Atom type detected: {atom_name}. This is allowed - the system is dynamic.")
                        # Allow it to proceed - system is flexible
                    
                    # Get value and type
                    value = atom_data.get("value")
                    value_type = atom_data.get("value_type", self._infer_value_type(value))
                    confidence = float(atom_data.get("confidence", 0.8))
                    
                    # Normalize value based on type
                    normalized_value = self._normalize_value(value, value_type)
                    
                    # Create DecisionAtom
                    decision_atom = DecisionAtom(
                        atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                        name=atom_name,
                        value=normalized_value,
                        value_type=value_type,
                        source_type="LOI" if "LOI" in document_id.upper() else "SPA",
                        source_ref=clause.id,
                        confidence_score=confidence,
                        matter_id=matter_id,
                        clause_id=clause.id,
                        tenant_id="default",
                        metadata={
                            "context": atom_data.get("context", ""),
                            "extracted_from": clause.clause_type
                        }
                    )
                    
                    decision_atoms.append(decision_atom)
                    
                except Exception as e:
                    logger.warning(f"Error parsing Decision Atom: {e}. Data: {atom_data}")
                    continue
            
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse LLM response as JSON: {e}")
            logger.debug(f"Response was: {response[:500]}")
            logger.debug(f"JSON string attempted: {json_str[:500] if 'json_str' in locals() else 'N/A'}")
            # Try fallback parsing
            decision_atoms = self._fallback_parse(response, clause, document_id, matter_id)
        except Exception as e:
            logger.error(f"Error parsing LLM response: {e}", exc_info=True)
        
        return decision_atoms
    
    def _infer_value_type(self, value: Any) -> str:
        """Infer value type from value"""
        if isinstance(value, bool):
            return "boolean"
        elif isinstance(value, int):
            return "int"
        elif isinstance(value, float):
            return "float"
        elif isinstance(value, list):
            return "list"
        else:
            return "string"
    
    def _normalize_value(self, value: Any, value_type: str) -> Any:
        """Normalize value based on type"""
        if value is None:
            return None
        
        try:
            if value_type == "float":
                if isinstance(value, str):
                    # Extract number from string (e.g., "15%" -> 15.0)
                    number = re.search(r'[\d.]+', str(value))
                    return float(number.group()) if number else None
                return float(value)
            elif value_type == "int":
                if isinstance(value, str):
                    number = re.search(r'\d+', str(value))
                    return int(number.group()) if number else None
                return int(value)
            elif value_type == "boolean":
                if isinstance(value, str):
                    return value.lower() in ["true", "yes", "1"]
                return bool(value)
            else:
                return str(value)
        except (ValueError, TypeError):
            return value
    
    def _fallback_parse(
        self,
        response: str,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[DecisionAtom]:
        """
        Fallback parser for non-JSON LLM responses.
        
        Tries to extract key-value pairs from text.
        """
        decision_atoms = []
        
        # Look for patterns like "cap_percent: 15" or "cap_percent = 15"
        patterns = [
            r'(\w+)[:\s=]+([\d.]+%?)',  # name: value or name = value
            r'"(\w+)":\s*([\d.]+)',  # "name": value
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, response, re.IGNORECASE)
            for match in matches:
                name = match.group(1).lower()
                value_str = match.group(2)
                
                # Check if name is a valid TermType
                if name in [t.value for t in TermType]:
                    try:
                        value = float(value_str.replace('%', ''))
                        value_type = "float" if '.' in value_str or '%' in value_str else "int"
                        
                        decision_atom = DecisionAtom(
                            atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                            name=name,
                            value=value,
                            value_type=value_type,
                            source_type="LOI",
                            source_ref=clause.id,
                            confidence_score=0.6,  # Lower confidence for fallback
                            matter_id=matter_id,
                            clause_id=clause.id,
                            tenant_id="default"
                        )
                        decision_atoms.append(decision_atom)
                    except Exception:
                        continue
        
        return decision_atoms
    
    def _extract_document_level_atoms(
        self,
        document_content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[DecisionAtom]:
        """
        Extract document-level Decision Atoms (not clause-specific).
        
        Examples: industry, governing_law, purchase_price
        """
        logger.debug("Extracting document-level Decision Atoms")
        
        prompt = f"""Extract document-level Decision Atoms from this legal document.

Document Content (first 2000 chars):
{document_content[:2000]}

Extract these Decision Atoms if present:
- industry: Industry type (e.g., "Healthcare", "SaaS") - return as string
- governing_law: Governing law jurisdiction (e.g., "Delaware") - return as string
- purchase_price: Purchase price amount - return as float

Return ONLY a valid JSON object:
{{
    "decision_atoms": [
        {{
            "name": "industry",
            "value": "Healthcare",
            "value_type": "string",
            "confidence": 0.9,
            "context": "relevant text"
        }}
    ]
}}

Return ONLY the JSON object, no other text."""
        
        try:
            system_prompt = """You are a legal document analyst. You must respond with valid JSON only. Do not include any explanatory text, markdown formatting, or code blocks. Return only the JSON object."""
            
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=500
            )
            atoms = self._parse_llm_response(
                response=response,
                clause=Clause(id="document_level", title="Document", content=document_content, clause_type="document"),
                document_id=document_id,
                matter_id=matter_id
            )
            return atoms
        except Exception as e:
            logger.warning(f"Error extracting document-level atoms: {e}")
            return []

