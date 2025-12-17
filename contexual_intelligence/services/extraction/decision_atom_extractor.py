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
from config.document_type_repository import get_document_config, DocumentCategory
from services.generation.llm_service import LLMService
import logging
import uuid
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from config.settings import PARALLEL_EXTRACTION, EXTRACTION_MAX_WORKERS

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
        matter_id: Optional[str] = None,
        document_type: Optional[str] = None,
        document_title: Optional[str] = None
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
        
        # OPTIMIZATION: Early exit for clauses that are too short or don't contain decision atom indicators
        # Skip clauses that are very short (< 100 chars) - too short to contain meaningful decision atoms
        clause_content = clause.content if hasattr(clause, 'content') else str(clause)
        if len(clause_content) < 100:  # Increased from 50 to 100 for better filtering
            logger.debug(f"Skipping very short clause {clause.id} (< 100 chars) - unlikely to contain decision atoms")
            return []
        
        # ENHANCED heuristic: skip clauses without numbers, percentages, dates, or key decision terms
        # This filters out purely descriptive clauses that rarely contain decision atoms
        has_numbers = bool(re.search(r'\d+', clause_content))
        has_key_terms = bool(re.search(r'\b(?:percent|%|amount|price|date|days|months|years|cap|basket|survival|escrow|indemnity|warranty|representation|purchase|closing|payment|fee|cost|value|threshold|limit|maximum|minimum)\b', clause_content, re.IGNORECASE))
        
        # Additional check: skip very short clauses or clauses that are just definitions/descriptions
        # Clauses with decision atoms typically have actionable language
        has_action_terms = bool(re.search(r'\b(?:shall|must|will|may|should|required|obligated|entitled|permitted|prohibited)\b', clause_content, re.IGNORECASE))
        
        if not (has_numbers or has_key_terms or has_action_terms):
            logger.debug(f"Skipping clause {clause.id} - no decision atom indicators detected")
            return []
        
        # Build extraction prompt based on clause type and document type
        prompt = self._build_extraction_prompt(clause, document_type, document_title)
        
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
            # OPTIMIZATION: Reduced max_tokens for faster responses, but ensure it's enough for reasonable responses
            # Limit to prevent extremely long responses that cause parsing issues
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=1500  # Reduced to prevent overly long responses that cause parsing issues
            )
            
            # OPTIMIZATION: Truncate response if it's suspiciously long (likely contains errors or too many atoms)
            # But preserve JSON structure when truncating
            if len(response) > 5000:
                logger.warning(f"LLM response very long ({len(response)} chars), may contain errors. Truncating intelligently.")
                # Try to extract just the JSON part and truncate at a valid JSON boundary
                json_start = response.find('{"decision_atoms')
                if json_start >= 0:
                    json_part = response[json_start:]
                    # Find a good truncation point: end of a complete decision atom object
                    # Look for "}" followed by "," or "]" within first 5000 chars
                    truncate_pos = 5000
                    for i in range(4000, min(5000, len(json_part))):
                        # Look for pattern: },\n or },\r\n (end of atom object)
                        if json_part[i:i+2] == '},' or (json_part[i] == '}' and i+1 < len(json_part) and json_part[i+1] in [',', '\n', '\r']):
                            truncate_pos = i + 1
                            break
                    # If we found a good truncation point, close the array and object
                    if truncate_pos < len(json_part):
                        truncated = json_part[:truncate_pos]
                        # Close the decision_atoms array and the main object
                        if truncated.rstrip().endswith(','):
                            truncated = truncated.rstrip()[:-1]  # Remove trailing comma
                        truncated += ']}'  # Close array and object
                        response = truncated
                    else:
                        response = json_part[:5000]  # Fallback: just truncate
                else:
                    response = response[:5000]  # Fallback: just truncate
            
            # Debug: Log LLM response (only first 1000 chars to reduce log noise)
            logger.debug(f"LLM response (first 1000 chars): {response[:1000]}")
            
            # Parse LLM response
            decision_atoms = self._parse_llm_response(
                response=response,
                clause=clause,
                document_id=document_id,
                matter_id=matter_id,
                document_type=document_type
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
        matter_id: Optional[str] = None,
        document_type: Optional[str] = None,
        document_title: Optional[str] = None,
        parallel: Optional[bool] = None,
        max_workers: Optional[int] = None
    ) -> List[DecisionAtom]:
        """
        TWO-PHASE AUTONOMOUS EXTRACTION with optional parallel processing:
        
        Phase 1: Comprehensive Extraction - Extract ALL structured data from document
        Phase 2: Template-Based Filtering - Filter/map based on document type repository
        
        This method is fully autonomous and extracts everything first, then filters.
        
        Args:
            document_content: Full document text
            clauses: List of extracted clauses
            document_id: Document identifier
            matter_id: Optional matter identifier
            document_type: Optional document type (used for Phase 2 filtering)
            document_title: Optional document title (used for Phase 2 filtering and metadata extraction)
            parallel: If True, process clauses in parallel (default: from PARALLEL_EXTRACTION config)
            max_workers: Number of parallel workers (default: from EXTRACTION_MAX_WORKERS config)
        
        Returns:
            List of DecisionAtom objects (filtered and mapped based on document type)
        """
        # Use config defaults if not specified
        if parallel is None:
            parallel = PARALLEL_EXTRACTION
        if max_workers is None:
            max_workers = EXTRACTION_MAX_WORKERS
        
        logger.info(f"Starting TWO-PHASE extraction from document: {document_id} (processing {len(clauses)} clauses)")
        
        # PHASE 1: COMPREHENSIVE EXTRACTION - Extract ALL structured data
        logger.info("PHASE 1: Comprehensive extraction (extracting ALL structured data)")
        all_atoms = []
        
        # Extract metadata from document title/filename first
        metadata_atoms = self._extract_metadata_from_title(document_title, document_id, matter_id)
        all_atoms.extend(metadata_atoms)
        if metadata_atoms:
            logger.info(f"Extracted {len(metadata_atoms)} Decision Atoms from document metadata")
        
        # Extract from each clause - PARALLEL or SEQUENTIAL
        if parallel and len(clauses) > 1:
            logger.info(f"Processing {len(clauses)} clauses in parallel (max_workers={max_workers})")
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_clause = {
                    executor.submit(
                        self.extract_from_clause,
                        clause, document_id, matter_id, document_type, document_title
                    ): clause for clause in clauses
                }
                
                completed = 0
                for future in as_completed(future_to_clause):
                    clause = future_to_clause[future]
                    completed += 1
                    try:
                        atoms = future.result()
                        all_atoms.extend(atoms)
                        if completed % 10 == 0:  # Log every 10 clauses instead of 5 to reduce overhead
                            logger.debug(f"Completed {completed}/{len(clauses)} clauses")
                    except Exception as e:
                        logger.warning(f"Error extracting from clause {clause.id}, continuing: {e}")
                        continue
            logger.info(f"Parallel extraction complete: {len(clauses)} clauses processed")
        else:
            # Sequential processing (original behavior)
            logger.info(f"Processing {len(clauses)} clauses sequentially")
            for clause in clauses:
                try:
                    atoms = self.extract_from_clause(clause, document_id, matter_id, document_type, document_title)
                    all_atoms.extend(atoms)
                except Exception as e:
                    # Never fail on individual clause - continue processing
                    logger.warning(f"Error extracting from clause {clause.id}, continuing: {e}")
                    continue
        
        # OPTIMIZATION: Skip document-level extraction for speed (clause-level extraction is more important)
        # Document-level atoms are less critical and add significant processing time
        # Uncomment below if document-level extraction is needed
        # try:
        #     document_atoms = self._extract_document_level_atoms(
        #         document_content, document_id, matter_id, document_type, document_title
        #     )
        #     all_atoms.extend(document_atoms)
        # except Exception as e:
        #     logger.warning(f"Error extracting document-level atoms, continuing: {e}")
        
        logger.info(f"PHASE 1 Complete: Extracted {len(all_atoms)} Decision Atoms (comprehensive, unfiltered)")
        
        # Filter out atoms with None/null values (prevents Pydantic validation errors)
        atoms_before_filter = len(all_atoms)
        all_atoms = [atom for atom in all_atoms if atom.value is not None]
        if atoms_before_filter != len(all_atoms):
            logger.info(f"Filtered out {atoms_before_filter - len(all_atoms)} Decision Atoms with null values")
        
        # PHASE 2: TEMPLATE-BASED FILTERING - Filter/map based on document type
        if document_type or document_title:
            logger.info("PHASE 2: Template-based filtering (using document type repository)")
            filtered_atoms = self._filter_and_map_atoms(all_atoms, document_type, document_title)
            # Final filter after template filtering (in case mapping introduced nulls)
            filtered_atoms = [atom for atom in filtered_atoms if atom.value is not None]
            logger.info(f"PHASE 2 Complete: Filtered to {len(filtered_atoms)} relevant Decision Atoms")
            return filtered_atoms
        
        # If no document type info, return all extracted atoms (already filtered for nulls)
        logger.info("No document type info available - returning all extracted atoms (no filtering)")
        return all_atoms
    
    def _build_extraction_prompt(self, clause: Clause, document_type: Optional[str] = None, document_title: Optional[str] = None) -> str:
        """
        Build comprehensive LLM prompt for Decision Atom extraction.
        
        PHASE 1: COMPREHENSIVE EXTRACTION - Extract ALL structured data without filtering.
        This prompt is document-type agnostic and extracts everything, then filtering happens later.
        
        Args:
            clause: Clause to extract from
            document_type: Optional document type (for logging only, not used in prompt)
            document_title: Optional document title (for logging only, not used in prompt)
        
        Returns:
            Comprehensive extraction prompt string
        """
        # Limit clause content for prompt to reduce token usage and prevent long responses
        clause_content = clause.content[:2000]  # Reduced from 3000 to 2000 chars for faster processing
        
        # OPTIMIZED: Ultra-concise prompt to minimize token usage and response time
        prompt = f"""Extract structured data from clause. Return JSON only.

Clause: {clause_content[:1200]}

Extract: dates, amounts, percentages, periods, types, counts, booleans.
Format: {{"decision_atoms": [{{"name": "...", "value": ..., "value_type": "float|int|string|boolean", "confidence": 0.95, "context": "..."}}]}}
If none found: {{"decision_atoms": []}}"""
        
        return prompt
    
    def _get_document_type_context(self, document_type: Optional[str] = None, document_title: Optional[str] = None) -> str:
        """
        Get document-type specific context for Decision Atom extraction using repository.
        
        Args:
            document_type: Document type (LOI, SPA, Term Sheet, etc.)
            document_title: Optional document title for better detection
        
        Returns:
            Context string with examples for the document type
        """
        # Use repository to detect document category
        doc_config = get_document_config(document_title=document_title, document_type=document_type)
        
        if doc_config:
            category = doc_config.category
            if category == DocumentCategory.VENTURE_CAPITAL:
                return """This appears to be a VENTURE CAPITAL TERM SHEET. Extract Decision Atoms such as:
- pre_money_valuation: Pre-money valuation amount (float)
- investment_amount: Total investment amount (float)
- post_money_ownership_percent: Investor ownership percentage post-money (float)
- liquidation_preference_multiple: Liquidation preference multiple (e.g., 1.0, 1.5) (float)
- option_pool_percent: Option pool percentage (float)
- vesting_cliff_months: Vesting cliff period in months (int)
- vesting_period_months: Total vesting period in months (int)
- board_seats: Number of board seats (int)
- conversion_ratio: Conversion ratio (float)
- anti_dilution_type: Type of anti-dilution protection (string)
- governing_law: Governing law jurisdiction (string)
- exclusivity_days: Exclusivity period in days (int)
- And ANY other typed legal terms with specific values"""
            
            elif category == DocumentCategory.MA:
                return """This appears to be a LETTER OF INTENT (LOI) or STOCK PURCHASE AGREEMENT (SPA). Extract Decision Atoms such as:

PRICING & ECONOMIC TERMS:
- base_purchase_price: Base purchase price amount (float) - prefer this over purchase_price
- purchase_price: Purchase price amount (float) - use if base_purchase_price not found
- enterprise_value: Enterprise value amount (float)
- price_adjustment: Description of price adjustment mechanism (string) - e.g., "Post-closing true-up based on Actual Closing Net Debt and Actual Closing Working Capital"
- payment_terms: Payment terms description (string) - e.g., "Wire transfer on Closing Date to Seller's designated account"
- currency: Currency code (string) - e.g., "EUR", "USD", "GBP"

INDEMNIFICATION TERMS (if specified in LOI):
- cap_percent: Indemnification cap percentage (float)
- cap_basis: Cap basis - "purchase_price" or "deal_value" (string)
- basket_type: Basket type - "first_dollar", "deductible", or "tipping" (string)
- basket_amount: Basket threshold amount (float)
- de_minimis: De minimis threshold amount (float)
- survival_general_months: General representations survival period in months (int)
- survival_fundamental_months: Fundamental representations survival period in months (int)
- escrow_percent: Escrow holdback percentage (float)
- escrow_duration: Escrow duration in months (int)
- escrow_amount: Escrow amount (float)

WARRANTIES & REPRESENTATIONS:
- seller_warranties: Description of seller warranties (string) - e.g., "customary business, tax, and fundamental warranties"
- buyer_warranties: Description of buyer warranties (string) - e.g., "standard capacity and authority representations"
- indemnities: Description of indemnification scope (string) - e.g., "pre-Closing tax liabilities and specified identified risks"
- limitations: Description of limitations (string) - e.g., "monetary caps, de minimis/basket thresholds, and time-limits"

CONDITIONS & TERMS:
- closing_date: Closing date or target date (string) - e.g., "February 2025"
- regulatory_approvals_condition: Whether regulatory approvals are required (boolean)
- works_council_consultation_condition: Whether works council consultation is required (boolean)
- carve_out_actions_condition: Whether carve-out actions are required (boolean)
- accuracy_of_warranties_condition: Whether accuracy of warranties is a condition (boolean)

PARTIES:
- seller: Seller name or description (string)
- buyer: Buyer name or description (string)
- seller_name: Specific seller name if mentioned (string)
- buyer_name: Specific buyer name if mentioned (string)
- sellers_guarantor_name: Seller's guarantor name (string)
- buyers_guarantor_name: Buyer's guarantor name (string)
- guarantors: Description of guarantors (string) - e.g., "Seller's and Buyer's Guarantors"
- target_company: Target company name (string)

LEGAL PROVISIONS:
- governing_law: Governing law jurisdiction (string) - e.g., "Swedish law"
- dispute_resolution: Dispute resolution method (string) - e.g., "Arbitration in Stockholm under the SCC Arbitration Institute Rules"
- location: Location for dispute resolution (string) - e.g., "Stockholm"
- arbitration_institute: Arbitration institute name (string) - e.g., "SCC Arbitration Institute"
- notice_period: Notice period in days (int)

BINDING/NON-BINDING:
- binding_provisions: Which provisions are binding (string) - e.g., "Exclusivity and Confidentiality provisions"
- non_binding_provisions: Which provisions are non-binding (string) - e.g., "Sections 9 and 12 of this LOI"
- And ANY other typed legal terms with specific values"""
            
            elif category == DocumentCategory.IMMIGRATION:
                return """This appears to be an IMMIGRATION DOCUMENT. Extract Decision Atoms such as:
- respondent_name: Name of respondent (string)
- a_number: Alien registration number (string)
- nationality: Country of nationality (string)
- date_of_birth: Date of birth (string)
- entry_location: Location of entry into US (string)
- entry_date: Date of entry (string)
- apprehension_location: Location of apprehension (string)
- apprehension_date: Date of apprehension (string)
- removal_grounds: Grounds for removal (string)
- hearing_date: Date of hearing (string)
- in_absentia_order_date: Date of in absentia order (string)
- ineffective_assistance: Whether ineffective assistance of counsel is claimed (boolean)
- And ANY other typed legal terms with specific values"""
        
        # Fallback to old logic if repository doesn't match
        if not document_type:
            return """COMMON DECISION ATOMS (extract if found - but extract ANY typed terms you find):
- Monetary amounts: purchase_price, investment_amount, valuation, escrow_amount, etc.
- Percentages: cap_percent, escrow_percent, ownership_percent, etc.
- Time periods: survival_months, vesting_period_months, notice_period_days, etc.
- Jurisdictions: governing_law, jurisdiction, venue
- Types/categories: basket_type, dispute_resolution, industry, etc.
- Counts: number_of_shares, number_of_directors, etc."""
        
        doc_type_lower = document_type.lower()
        
        if "term sheet" in doc_type_lower or "venture" in doc_type_lower:
            return """Extract ANY typed legal terms (Decision Atoms) with specific values, such as:
- Monetary amounts: prices, fees, amounts, thresholds
- Percentages: ownership, caps, holdbacks, discounts
- Time periods: durations, deadlines, periods (in months, days, or years)
- Jurisdictions: governing law, venue, jurisdiction
- Types/categories: payment methods, resolution types, qualification types
- Counts: numbers of items, seats, shares, etc.
- Flags: boolean values for yes/no conditions

Use descriptive names based on the actual terms in the document."""
    
    def _parse_llm_response(
        self,
        response: str,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str],
        document_type: Optional[str] = None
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
                        return self._fallback_parse(response, clause, document_id, matter_id, document_type)
            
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
                except json.JSONDecodeError as final_err:
                    # ENHANCED: Try to extract partial JSON from truncated responses
                    # If JSON is truncated, try to extract valid atoms from what we have
                    logger.warning(f"JSON parse failed after all fixes. Attempting partial extraction. Error: {final_err}")
                    
                    # Strategy: Extract individual decision atom objects from the string
                    # Look for patterns like {"name": "...", "value": ...}
                    atom_pattern = r'\{\s*"name"\s*:\s*"([^"]+)"\s*,\s*"value"\s*:\s*([^,}]+)\s*(?:,\s*"value_type"\s*:\s*"([^"]+)"\s*)?(?:,\s*"confidence"\s*:\s*([\d.]+)\s*)?[^}]*\}'
                    atom_matches = re.finditer(atom_pattern, json_str_fixed, re.DOTALL)
                    
                    partial_atoms = []
                    for match in atom_matches:
                        try:
                            atom_obj_str = match.group(0)
                            # Try to parse this individual atom object
                            atom_obj = json.loads(atom_obj_str)
                            if atom_obj.get("name") and atom_obj.get("value") is not None:
                                partial_atoms.append(atom_obj)
                        except:
                            continue
                    
                    if partial_atoms:
                        logger.info(f"Extracted {len(partial_atoms)} decision atoms from partial JSON (response was truncated)")
                        # Create a valid JSON structure with the partial atoms
                        data = {"decision_atoms": partial_atoms}
                    else:
                        # Last resort: try fallback parser
                        logger.warning(f"Could not extract partial JSON. Response length: {len(response)}. Trying fallback parser.")
                        return self._fallback_parse(response, clause, document_id, matter_id, document_type)
            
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
                    
                    # Skip atoms with null/None values to avoid Pydantic validation errors
                    if value is None:
                        logger.debug(f"Skipping Decision Atom '{atom_name}' with null value")
                        continue
                    
                    value_type = atom_data.get("value_type", self._infer_value_type(value))
                    confidence = float(atom_data.get("confidence", 0.8))
                    context = atom_data.get("context", clause.content[:500])  # Use provided context or clause content
                    
                    # Normalize value based on type (with enhanced monetary extraction)
                    normalized_value = self._normalize_value(value, value_type, atom_name, context)
                    
                    # Skip atoms where normalized value is None (normalization may have failed or value was invalid)
                    if normalized_value is None:
                        logger.debug(f"Skipping Decision Atom '{atom_name}' - normalized value is None (original value: {value})")
                        continue
                    
                    # VALIDATION: Ensure all required fields are present before creating DecisionAtom
                    if not atom_name or atom_name.strip() == "":
                        logger.warning(f"Skipping Decision Atom with empty name. Data: {atom_data}")
                        continue
                    
                    if normalized_value is None:
                        logger.warning(f"Skipping Decision Atom '{atom_name}' with None value. Data: {atom_data}")
                        continue
                    
                    # Ensure value_type is valid
                    if value_type not in ["string", "float", "int", "boolean", "date", "list"]:
                        value_type = "string"  # Default fallback
                    
                    # Ensure confidence is valid (0.0-1.0)
                    if confidence < 0.0 or confidence > 1.0:
                        confidence = 0.95  # Default confidence
                    
                    # Create DecisionAtom
                    try:
                        decision_atom = DecisionAtom(
                            atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                            name=atom_name.strip(),  # Ensure no leading/trailing whitespace
                            value=normalized_value,
                            value_type=value_type,
                            source_type=document_type or ("LOI" if "LOI" in document_id.upper() else "SPA"),
                            source_ref=clause.id,
                            confidence_score=confidence,
                            matter_id=matter_id,
                            clause_id=clause.id,
                            tenant_id="default",
                            metadata={
                                "context": str(atom_data.get("context", ""))[:500],  # Limit context length
                                "extracted_from": clause.clause_type if hasattr(clause, 'clause_type') else "unknown"
                            }
                        )
                    except Exception as validation_err:
                        logger.warning(f"Error creating DecisionAtom (validation error): {validation_err}. Name: {atom_name}, Value: {normalized_value}, Type: {value_type}")
                        continue
                    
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
            decision_atoms = self._fallback_parse(response, clause, document_id, matter_id, document_type)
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
        matter_id: Optional[str],
        document_type: Optional[str] = None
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
        matter_id: Optional[str],
        document_type: Optional[str] = None,
        document_title: Optional[str] = None
    ) -> List[DecisionAtom]:
        """
        Extract document-level Decision Atoms (comprehensive extraction - no filtering).
        
        PHASE 1: Extract ALL document-level structured data without filtering.
        Examples: industry, governing_law, purchase_price, respondent_name, a_number, etc.
        """
        logger.debug(f"Extracting document-level Decision Atoms (comprehensive extraction)")
        
        prompt = f"""Extract ALL document-level structured data and Decision Atoms from this legal document.

Document Content (first 3000 chars):
{document_content[:3000]}

COMPREHENSIVE EXTRACTION INSTRUCTIONS:
Extract EVERY structured piece of information you can find at the document level. Do NOT filter.

Extract ALL of the following types of data if present:
1. **DATES**: Any dates mentioned (entry_date, filing_date, service_date, hearing_date, etc.)
2. **NAMES**: Any person names, entity names, respondent names (respondent_name, party_name, etc.)
3. **IDENTIFIERS**: Any IDs, numbers, case numbers (a_number, case_number, document_id, etc.)
4. **LOCATIONS**: Any locations, jurisdictions, venues (jurisdiction, venue, governing_law, etc.)
5. **MONETARY AMOUNTS**: Any monetary values, prices, amounts (purchase_price, investment_amount, etc.)
6. **PERCENTAGES**: Any percentages, ratios (cap_percent, escrow_percent, etc.)
7. **TIME PERIODS**: Any durations, deadlines (survival_months, escrow_duration, etc.)
8. **CATEGORIES/TYPES**: Any types, categories (basket_type, dispute_resolution, industry, etc.)
9. **COUNTS**: Any numbers, counts (board_seats, number_of_shares, etc.)
10. **BOOLEAN FLAGS**: Any yes/no conditions (ineffective_assistance, etc.)
11. **ANY OTHER STRUCTURED DATA**: Extract anything else with a clear value

CRITICAL RULES:
- Extract EVERYTHING - do not filter based on document type
- Use descriptive names based on actual terms in the document
- Extract the EXACT value mentioned
- If NO structured data found, return: {{"decision_atoms": []}}
- Return ONLY valid JSON, no explanatory text

VALUE TYPES:
- float: For percentages, monetary amounts, ratios
- int: For counts, months, days, years
- string: For jurisdictions, types, categories, names, dates, locations, IDs
- boolean: For yes/no flags

Return ONLY a valid JSON object:
{{
    "decision_atoms": [
        {{
            "name": "governing_law",
            "value": "Delaware",
            "value_type": "string",
            "confidence": 0.9,
            "context": "Governing Law: Delaware"
        }},
        {{
            "name": "purchase_price",
            "value": 107500000.0,
            "value_type": "float",
            "confidence": 0.95,
            "context": "Purchase Price: EUR 107,500,000.00"
        }}
    ]
}}

Return ONLY the JSON object, no other text."""
        
        try:
            system_prompt = """You are a legal document analyst. You must respond with valid JSON only. Do not include any explanatory text, markdown formatting, or code blocks. Return only the JSON object."""
            
            # Call LLM for extraction
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=2000  # Increased from 500 to handle GPT-5 reasoning tokens
            )
            atoms = self._parse_llm_response(
                response=response,
                clause=Clause(id="document_level", title="Document", content=document_content, clause_type="document"),
                document_id=document_id,
                matter_id=matter_id,
                document_type=document_type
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
            
            # Only add atom if value is not None after enhancement attempts
            if atom.value is not None:
                enhanced_atoms.append(atom)
            else:
                logger.debug(f"Skipping Decision Atom '{atom.name}' - value is None after enhancement attempts")
        
        return enhanced_atoms
    
    def _extract_metadata_from_title(
        self,
        document_title: Optional[str],
        document_id: str,
        matter_id: Optional[str]
    ) -> List[DecisionAtom]:
        """
        Extract metadata from document title/filename automatically.
        
        Examples:
        - "(María Isabel Ramos-Lopez) Form I-862" -> respondent_name: "María Isabel Ramos-Lopez"
        - "A-123-456-789" -> a_number: "A-123-456-789"
        - Extract names, IDs, case numbers, etc. from filename
        
        Args:
            document_title: Document title/filename
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            List of DecisionAtom objects extracted from metadata
        """
        if not document_title:
            return []
        
        metadata_atoms = []
        
        # Extract respondent name from filename patterns like "(Name) Document Title"
        name_pattern = r'\(([^)]+)\)'
        name_match = re.search(name_pattern, document_title)
        if name_match:
            respondent_name = name_match.group(1).strip()
            if respondent_name and len(respondent_name) > 2:  # Valid name
                atom = DecisionAtom(
                    atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                    name="respondent_name",
                    value=respondent_name,
                    value_type="string",
                    source_type="Metadata",
                    source_ref=document_id,
                    confidence_score=0.95,
                    matter_id=matter_id,
                    tenant_id="default",
                    metadata={
                        "context": f"Extracted from document title: {document_title}",
                        "extracted_from": "document_title"
                    }
                )
                metadata_atoms.append(atom)
                logger.info(f"Extracted respondent_name from title: {respondent_name}")
        
        # Extract A-number patterns like "A-123-456-789" or "A 123 456 789"
        a_number_patterns = [
            r'A[-\s]?(\d{3}[-\s]?\d{3}[-\s]?\d{3})',
            r'A[-\s]?(\d{9})',
            r'A[-\s]?(\d{3}-\d{3}-\d{3})'
        ]
        for pattern in a_number_patterns:
            a_match = re.search(pattern, document_title, re.IGNORECASE)
            if a_match:
                a_number = f"A-{a_match.group(1).replace(' ', '-').replace('_', '-')}"
                # Format as A-XXX-XXX-XXX
                if len(a_number) > 3:
                    atom = DecisionAtom(
                        atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                        name="a_number",
                        value=a_number,
                        value_type="string",
                        source_type="Metadata",
                        source_ref=document_id,
                        confidence_score=0.90,
                        matter_id=matter_id,
                        tenant_id="default",
                        metadata={
                            "context": f"Extracted from document title: {document_title}",
                            "extracted_from": "document_title"
                        }
                    )
                    metadata_atoms.append(atom)
                    logger.info(f"Extracted a_number from title: {a_number}")
                    break
        
        # Extract case number patterns (more specific to avoid matching "Notice")
        case_patterns = [
            r'Case[-\s]?[#No]?[:\s]?([A-Z0-9-]{3,})',  # At least 3 chars, avoids "tice" from "Notice"
            r'Case[-\s]?Number[:\s]?([A-Z0-9-]{3,})',  # At least 3 chars
            r'\bNo[.\s]?([A-Z0-9-]{3,})\b'  # Word boundary, at least 3 chars
        ]
        for pattern in case_patterns:
            case_match = re.search(pattern, document_title, re.IGNORECASE)
            if case_match:
                case_number = case_match.group(1).strip()
                # Additional validation: ensure it's not just part of another word
                if len(case_number) >= 3 and case_number.lower() not in ['tice', 'notice', 'appear']:
                    atom = DecisionAtom(
                        atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                        name="case_number",
                        value=case_number,
                        value_type="string",
                        source_type="Metadata",
                        source_ref=document_id,
                        confidence_score=0.85,
                        matter_id=matter_id,
                        tenant_id="default",
                        metadata={
                            "context": f"Extracted from document title: {document_title}",
                            "extracted_from": "document_title"
                        }
                    )
                    metadata_atoms.append(atom)
                    logger.info(f"Extracted case_number from title: {case_number}")
                    break
        
        return metadata_atoms
    
    def _filter_and_map_atoms(
        self,
        all_atoms: List[DecisionAtom],
        document_type: Optional[str],
        document_title: Optional[str]
    ) -> List[DecisionAtom]:
        """
        PHASE 2: Filter and map extracted Decision Atoms based on document type repository.
        
        Uses document_type_repository to:
        1. Identify which Decision Atoms are relevant for this document type
        2. Map generic extracted names to expected Decision Atom names
        3. Prioritize atoms that match key_facts_extractor configuration
        
        Args:
            all_atoms: All extracted Decision Atoms from Phase 1
            document_type: Document type for repository lookup
            document_title: Document title for repository lookup
        
        Returns:
            Filtered and mapped list of DecisionAtom objects
        """
        if not all_atoms:
            return []
        
        # Get document configuration from repository
        doc_config = get_document_config(document_title=document_title, document_type=document_type)
        
        if not doc_config:
            # No config found - return all atoms (no filtering)
            logger.debug("No document config found - returning all extracted atoms (no filtering)")
            return all_atoms
        
        # Get key facts extractor to identify priority atoms
        key_facts = doc_config.key_facts_extractor or {}
        priority_atom_names = set(key_facts.keys())
        
        filtered_atoms = []
        seen_atom_names = set()
        
        # First pass: Add priority atoms (from key_facts_extractor)
        for atom in all_atoms:
            atom_name_lower = atom.name.lower()
            
            # Check if this atom matches a priority name (exact or fuzzy match)
            for priority_name in priority_atom_names:
                priority_lower = priority_name.lower()
                
                # Exact match
                if atom_name_lower == priority_lower:
                    if atom.name not in seen_atom_names:
                        filtered_atoms.append(atom)
                        seen_atom_names.add(atom.name)
                        logger.debug(f"Priority atom matched: {atom.name} -> {priority_name}")
                    break
                
                # Fuzzy match (e.g., "entry_date" matches "entry_date", "entrydate", etc.)
                if (priority_lower in atom_name_lower or 
                    atom_name_lower in priority_lower or
                    atom_name_lower.replace('_', '') == priority_lower.replace('_', '')):
                    if priority_name not in seen_atom_names:
                        # Map to expected name
                        atom.name = priority_name
                        filtered_atoms.append(atom)
                        seen_atom_names.add(priority_name)
                        logger.debug(f"Fuzzy matched and mapped: {atom.name} -> {priority_name}")
                    break
        
        # Second pass: Add all other atoms (comprehensive - don't filter out)
        # This ensures we capture everything, not just priority atoms
        for atom in all_atoms:
            if atom.name not in seen_atom_names:
                filtered_atoms.append(atom)
                seen_atom_names.add(atom.name)
        
        # DEDUPLICATION: Handle purchase_price and base_purchase_price
        # If both exist, prefer base_purchase_price and remove purchase_price
        base_price_atom = next((a for a in filtered_atoms if a.name == "base_purchase_price"), None)
        purchase_price_atom = next((a for a in filtered_atoms if a.name == "purchase_price"), None)
        
        if base_price_atom and purchase_price_atom:
            # Both exist - remove purchase_price, keep base_purchase_price
            filtered_atoms = [a for a in filtered_atoms if a.name != "purchase_price"]
            logger.info(f"Deduplicated: Removed purchase_price (kept base_purchase_price)")
        elif purchase_price_atom and not base_price_atom:
            # Only purchase_price exists - rename it to base_purchase_price
            purchase_price_atom.name = "base_purchase_price"
            logger.info(f"Renamed purchase_price to base_purchase_price for consistency")
        
        logger.info(f"Filtered {len(all_atoms)} atoms to {len(filtered_atoms)} atoms (kept all, mapped {len(priority_atom_names)} priority names)")
        return filtered_atoms

