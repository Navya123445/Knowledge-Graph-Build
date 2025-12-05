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
            # System prompt to enforce JSON output - ENHANCED for better compliance
            system_prompt = """You are a legal document analyst. You MUST respond with ONLY valid JSON. 

CRITICAL RULES:
1. Return ONLY the JSON object, nothing else
2. NO markdown code blocks (no ```json or ```)
3. NO explanatory text before or after the JSON
4. NO comments in the JSON
5. Start with { and end with }
6. If no Decision Atoms are found, return: {"decision_atoms": []}

VALID FORMAT EXAMPLE:
{"decision_atoms": [{"name": "cap_percent", "value": 15.0, "value_type": "float", "confidence": 0.95, "context": "text"}]}

INVALID FORMATS (DO NOT USE):
- ```json {...} ```
- Here are the decision atoms: {...}
- {"decision_atoms": [...]} No atoms found.

Return ONLY the JSON object starting with { and ending with }."""
            
            # Call LLM for extraction
            # Increase max_tokens for GPT-5/o1 models which use tokens for reasoning
            # Need at least 2000-3000 tokens: reasoning (1000-1500) + content (500-1000)
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=3000  # Increased from 1000 to handle GPT-5 reasoning tokens
            )
            
            # Debug: Log FULL LLM response for troubleshooting
            logger.info(f"LLM response (full, {len(response)} chars):\n{response}")
            logger.debug(f"LLM response (first 1000 chars): {response[:1000]}")
            
            # Parse LLM response
            decision_atoms = self._parse_llm_response(
                response=response,
                clause=clause,
                document_id=document_id,
                matter_id=matter_id
            )
            
            # Post-process to enhance extracted values
            decision_atoms = self._enhance_extracted_atoms(decision_atoms, clause)
            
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
- purchase_price: Purchase price amount - return as float. Look for formats like "EUR 107,500,000.00", "Enterprise Value EUR 107,500,000", or "107.5 million EUR". Extract the numeric value and currency if present.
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
            # IMPROVED JSON PARSING
            # Step 1: Clean the response
            json_str = response.strip()
            
            # Remove markdown code blocks
            if '```json' in json_str:
                json_str = re.sub(r'```json\s*', '', json_str)
                json_str = re.sub(r'```\s*$', '', json_str)
            elif '```' in json_str:
                # Remove any code blocks
                json_str = re.sub(r'```[^\n]*\n', '', json_str)
                json_str = re.sub(r'```\s*$', '', json_str)
            
            # Step 2: Try to find JSON object (ENHANCED - more robust patterns)
            # Look for the most complete JSON object with decision_atoms
            json_patterns = [
                # Pattern 1: Complete JSON object with nested arrays/objects
                r'\{(?:[^{}]|(?:\{[^{}]*\}))*"decision_atoms"\s*:\s*\[(?:[^\[\]]|(?:\[[^\[\]]*\]))*\](?:[^{}]|(?:\{[^{}]*\}))*\}',
                # Pattern 2: Simple object with decision_atoms array
                r'\{[^{}]*"decision_atoms"[^{}]*:\s*\[[^\]]*\][^{}]*\}',
                # Pattern 3: Minimal object
                r'\{\s*"decision_atoms"\s*:\s*\[[^\]]*\]\s*\}',
                # Pattern 4: Any object with decision_atoms (DOTALL - handles multiline)
                r'\{.*?"decision_atoms".*?\}',
            ]
            
            matched = False
            for pattern in json_patterns:
                json_match = re.search(pattern, json_str, re.DOTALL | re.MULTILINE)
                if json_match:
                    json_str = json_match.group()
                    matched = True
                    break
            
            if not matched:
                # Enhanced: Try to find JSON object even if it has text before/after
                # Look for { followed by "decision_atoms" anywhere in response
                start_idx = json_str.find('{"decision_atoms')
                if start_idx == -1:
                    start_idx = json_str.find("{'decision_atoms")
                if start_idx == -1:
                    start_idx = json_str.find('{\n"decision_atoms')
                if start_idx == -1:
                    start_idx = json_str.find('{\r\n"decision_atoms')
                
                if start_idx >= 0:
                    # Find the matching closing brace
                    brace_count = 0
                    end_idx = start_idx
                    for i in range(start_idx, len(json_str)):
                        if json_str[i] == '{':
                            brace_count += 1
                        elif json_str[i] == '}':
                            brace_count -= 1
                            if brace_count == 0:
                                end_idx = i + 1
                                break
                    if end_idx > start_idx:
                        json_str = json_str[start_idx:end_idx]
                        matched = True
                
                if not matched:
                    # Last resort: use entire response if it starts with {
                    if not json_str.startswith('{'):
                        logger.warning(f"LLM response doesn't contain valid JSON")
                        logger.warning(f"Full response ({len(response)} chars):\n{response}")
                        logger.warning(f"Response (first 1000 chars): {response[:1000]}")
                        # Try fallback parsing instead of returning empty
                        return self._fallback_parse(response, clause, document_id, matter_id)
            
            # Step 3: Additional cleanup (ENHANCED)
            json_str = json_str.strip()
            
            # Remove any leading/trailing text that's not JSON
            # Remove text before first {
            first_brace = json_str.find('{')
            if first_brace > 0:
                json_str = json_str[first_brace:]
            # Remove text after last }
            last_brace = json_str.rfind('}')
            if last_brace >= 0 and last_brace < len(json_str) - 1:
                json_str = json_str[:last_brace + 1]
            
            # Fix common JSON issues
            # Replace smart quotes
            json_str = json_str.replace('"', '"').replace('"', '"')
            json_str = json_str.replace(''', "'").replace(''', "'")
            
            # CRITICAL FIX: Handle unescaped quotes inside JSON string values
            # The LLM sometimes returns: "context": ""Accounts Date" means..."
            # We need: "context": "\"Accounts Date\" means..."
            # Simple approach: Use regex to find and fix string values with unescaped quotes
            import json as json_module
            # Try parsing first - if it works, great!
            try:
                test_parse = json_module.loads(json_str)
                # If we get here, JSON is valid, skip fixing
            except json_module.JSONDecodeError:
                # JSON is invalid, try to fix quotes in string values
                # Pattern: ": "value with "quotes" inside"
                # Fix: Escape quotes that are inside string values (between : " and ", or , or })
                def fix_string_value_quotes(match):
                    # Match pattern like: ": "text with "quotes""
                    prefix = match.group(1)  # Everything before the value
                    value = match.group(2)   # The string value content
                    suffix = match.group(3)   # Closing quote and what follows
                    
                    # Escape unescaped quotes in the value
                    # But preserve already-escaped quotes
                    fixed_value = re.sub(r'(?<!\\)"', r'\\"', value)
                    return f'{prefix}"{fixed_value}"{suffix}'
                
                # Match: ": "anything" followed by , or } or ]
                json_str = re.sub(r'(:\s*")([^"]*(?:"[^",}\]]*)*)("(?:\s*[,}\]])?)', fix_string_value_quotes, json_str)
            
            # Remove trailing commas before } or ]
            json_str = re.sub(r',\s*([}\]])', r'\1', json_str)
            
            # Fix unescaped newlines in strings (replace with \n)
            json_str = re.sub(r':\s*"([^"]*)\n([^"]*)"', r': "\1\\n\2"', json_str)
            
            # Try to parse with better error handling
            try:
                data = json.loads(json_str)
            except json.JSONDecodeError as json_err:
                # If still failing, try using ast.literal_eval as last resort for simple cases
                logger.warning(f"JSON parse failed after quote fixing: {json_err} at position {json_err.pos if hasattr(json_err, 'pos') else 'unknown'}")
                # Try one more time with even more aggressive fixing
                # Replace all " inside string values with \"
                # Simple approach: find ": "pattern and escape quotes until next ",
                def escape_quotes_in_value(m):
                    value = m.group(1)
                    escaped = value.replace('"', '\\"')
                    return f': "{escaped}"'
                json_str_fixed = re.sub(r':\s*"((?:[^"\\]|\\.)*)"', escape_quotes_in_value, json_str)
                try:
                    data = json.loads(json_str_fixed)
                except:
                    # Last resort: return empty and log
                    logger.error(f"Could not parse JSON even after aggressive fixing. Response length: {len(response)}")
                    return []
            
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
                    context = atom_data.get("context", clause.content[:500])  # Use provided context or clause content
                    
                    # Normalize value based on type (with enhanced monetary extraction)
                    normalized_value = self._normalize_value(value, value_type, atom_name, context)
                    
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
            logger.warning(f"Full response ({len(response)} chars):\n{response}")
            logger.warning(f"JSON string attempted ({len(json_str) if 'json_str' in locals() else 0} chars): {json_str[:1000] if 'json_str' in locals() else 'N/A'}")
            logger.warning(f"JSON decode error at position: {e.pos if hasattr(e, 'pos') else 'unknown'}")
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
    
    def _extract_monetary_value(self, value: Any, context: str = "") -> Dict[str, Any]:
        """
        Extract monetary value from LLM response, handling various formats.
        
        Returns: Dict with value (float), currency (str), original_text (str)
        """
        if value is None:
            return {"value": None, "currency": None}
        
        # If already a number, return as-is
        if isinstance(value, (int, float)):
            return {"value": float(value), "currency": None}
        
        value_str = str(value)
        combined_text = f"{value_str} {context}"  # Combine value and context for better matching
        
        # Pattern 1: "EUR 107,500,000.00" or "EUR 107500000"
        money_patterns = [
            r'(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
            r'(EUR|USD|GBP|CHF)\s+(\d{6,}(?:\.\d{2})?)',
            r'€\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
            r'\$\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
            r'£\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
        ]
        
        for pattern in money_patterns:
            match = re.search(pattern, combined_text, re.IGNORECASE)
            if match:
                currency = match.group(1).upper() if len(match.groups()) >= 2 else None
                if not currency and '€' in pattern:
                    currency = "EUR"
                elif not currency and '$' in pattern:
                    currency = "USD"
                elif not currency and '£' in pattern:
                    currency = "GBP"
                amount_str = match.group(2 if len(match.groups()) >= 2 else 1).replace(',', '')
                try:
                    amount = float(amount_str)
                    if amount >= 1000000:  # At least 1 million
                        return {"value": amount, "currency": currency}
                except ValueError:
                    pass
        
        # Pattern 2: "Enterprise Value EUR X" format
        enterprise_pattern = r'Enterprise\s+Value\s+(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)'
        match = re.search(enterprise_pattern, combined_text, re.IGNORECASE)
        if match:
            currency = match.group(1).upper()
            amount_str = match.group(2).replace(',', '')
            try:
                amount = float(amount_str)
                if amount >= 1000000:
                    return {"value": amount, "currency": currency}
            except ValueError:
                pass
        
        # Pattern 3: "107.5 million" or "107,500,000"
        million_pattern = r'(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(?:million|Million|M\b)'
        match = re.search(million_pattern, combined_text, re.IGNORECASE)
        if match:
            amount_str = match.group(1).replace(',', '')
            try:
                amount = float(amount_str) * 1000000
                return {"value": amount, "currency": None}
            except ValueError:
                pass
        
        # Pattern 4: Simple large number with commas
        large_number = r'(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)'
        match = re.search(large_number, value_str)
        if match:
            amount_str = match.group(1).replace(',', '')
            try:
                amount = float(amount_str)
                if amount >= 1000000:
                    return {"value": amount, "currency": None}
            except ValueError:
                pass
        
        return {"value": None, "currency": None}
    
    def _normalize_value(self, value: Any, value_type: str, atom_name: str = "", context: str = "") -> Any:
        """Normalize value based on type, with enhanced monetary extraction"""
        if value is None:
            return None
        
        # Special handling for purchase_price and monetary terms
        monetary_terms = ['purchase_price', 'basket_amount', 'de_minimis']
        if atom_name.lower() in monetary_terms:
            monetary_result = self._extract_monetary_value(value, context)
            if monetary_result["value"] is not None:
                logger.debug(f"Extracted monetary value for {atom_name}: {monetary_result['value']} {monetary_result.get('currency', '')}")
                return monetary_result["value"]
        
        try:
            if value_type == "float":
                if isinstance(value, str):
                    # Enhanced: Extract number from string (e.g., "15%" -> 15.0, "EUR 107M" -> 107000000)
                    monetary_result = self._extract_monetary_value(value, context)
                    if monetary_result["value"] is not None:
                        return monetary_result["value"]
                    # Fallback to simple number extraction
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
- purchase_price: Purchase price amount - return as float. Look for formats like "EUR 107,500,000.00", "Enterprise Value EUR 107,500,000", or "107.5 million EUR". Extract the numeric value and currency if present.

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
            
            # Increase max_tokens for GPT-5/o1 models
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=2000  # Increased from 500 to handle GPT-5 reasoning tokens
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
    
    def _enhance_extracted_atoms(self, atoms: List[DecisionAtom], clause: Clause) -> List[DecisionAtom]:
        """
        Post-process extracted atoms to enhance values, especially monetary ones.
        
        Args:
            atoms: List of extracted DecisionAtom objects
            clause: Source clause for context
        
        Returns:
            Enhanced list of DecisionAtom objects
        """
        enhanced_atoms = []
        
        for atom in atoms:
            # If value is missing or seems incomplete, try to extract from context
            if atom.value is None and atom.metadata.get("context"):
                if atom.name in ['purchase_price', 'basket_amount', 'de_minimis']:
                    monetary_result = self._extract_monetary_value(
                        atom.metadata.get("context", ""), 
                        clause.content
                    )
                    if monetary_result["value"]:
                        atom.value = monetary_result["value"]
                        if monetary_result["currency"]:
                            atom.metadata["currency"] = monetary_result["currency"]
                        logger.debug(f"Enhanced {atom.name} value from context: {monetary_result['value']}")
            
            # Also try to enhance if value is a string that looks like monetary
            elif isinstance(atom.value, str) and atom.name in ['purchase_price', 'basket_amount', 'de_minimis']:
                monetary_result = self._extract_monetary_value(atom.value, clause.content)
                if monetary_result["value"]:
                    atom.value = monetary_result["value"]
                    if monetary_result["currency"]:
                        atom.metadata["currency"] = monetary_result["currency"]
                    logger.debug(f"Enhanced {atom.name} value from string: {monetary_result['value']}")
            
            enhanced_atoms.append(atom)
        
        return enhanced_atoms

