"""
Decision Atom Extractor - ENHANCED VERSION
LLM-powered extraction with dynamic party/entity extraction and zero hardcoding.

Key Enhancements:
- Zero hardcoded patterns for entity names
- LLM-driven party/company extraction
- Multi-tier extraction with fallback
- Entity caching for performance
- Confidence-based validation
- Works with ANY document type

Usage:
    extractor = DecisionAtomExtractor()

    # Extract all entities first
    entities = extractor.extract_parties_and_entities(
        document_content=text,
        document_id="doc123"
    )

    # Then extract decision atoms
    atoms = extractor.extract_from_document(
        document_content=text,
        clauses=clauses,
        document_id="doc123",
        parallel=True
    )
"""

import json
import re
from typing import List, Dict, Any, Optional
from config.schemas import DecisionAtom, Clause
from config.document_type_repository import get_document_config
from services.generation.llm_service import LLMService
import logging
import uuid
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from config.settings import PARALLEL_EXTRACTION, EXTRACTION_MAX_WORKERS

logger = logging.getLogger(__name__)


class DecisionAtomExtractor:
    """
    ENHANCED: Fully dynamic Decision Atom extraction with:
    - Zero hardcoding of entity patterns
    - LLM-driven party/entity identification
    - Document-agnostic extraction
    - Smart confidence scoring
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None):
        self.llm_service = llm_service or LLMService()
        self._entity_cache = {}  # Cache extracted entities per document
    
    def extract_parties_and_entities(
        self,
        document_content: str,
        document_id: str,
        matter_id: Optional[str] = None,
        document_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        ENHANCED: Extract ALL parties and entities from document using LLM.
        No hardcoded patterns - fully dynamic.
        
        Returns:
            Dictionary with:
            - parties: List of party entities (Seller, Buyer, etc.)
            - companies: List of company entities (target companies, subsidiaries)
            - individuals: List of individual entities
            - metadata: Extraction metadata
        """
        # Check cache first
        cache_key = f"{document_id}_entities"
        if cache_key in self._entity_cache:
            logger.debug(f"Using cached entities for document {document_id}")
            return self._entity_cache[cache_key]

        logger.info(f"Extracting parties and entities from document {document_id} using LLM")

        # Build dynamic extraction prompt
        prompt = self._build_entity_extraction_prompt(document_content, document_type)

        system_prompt = """You are a legal entity extraction expert. Extract ALL entities from legal documents.

CRITICAL RULES:
1. Return ONLY valid JSON, no explanatory text
2. Extract actual entity names, NOT roles or descriptions
3. Distinguish between:
   - Transaction parties (Seller, Buyer, their roles)
   - Company entities (target companies, subsidiaries, operating entities)
   - Individual persons
4. Extract FULL entity names as they appear
5. Capture entity relationships and roles
6. Handle placeholders (e.g., [●]) by noting them but not treating as real names"""

        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=3000
            )

            entities = self._parse_entity_response(response, document_id, matter_id)

            # Cache result
            self._entity_cache[cache_key] = entities

            logger.info(f"Extracted {len(entities.get('parties', []))} parties, "
                       f"{len(entities.get('companies', []))} companies, "
                       f"{len(entities.get('individuals', []))} individuals")

            return entities

        except Exception as e:
            logger.error(f"Error extracting entities: {e}", exc_info=True)
            return {
                "parties": [], 
                "companies": [], 
                "individuals": [], 
                "metadata": {"error": str(e)}
            }

    def _build_entity_extraction_prompt(
        self, 
        document_content: str, 
        document_type: Optional[str]
    ) -> str:
        """Build dynamic entity extraction prompt based on document content."""

        # Limit content length
        content_preview = document_content[:4000]

        prompt = f"""Extract ALL parties, companies, and individual entities from this legal document.

DOCUMENT CONTENT:
{content_preview}

EXTRACTION INSTRUCTIONS:

1. **TRANSACTION PARTIES**: Identify parties to the transaction
   - Extract the ACTUAL NAME (not just "Seller" or "Buyer")
   - Include their role (seller, buyer, guarantor, etc.)
   - Include jurisdiction if mentioned
   - Handle placeholders (e.g., [●]) by noting them

2. **COMPANY ENTITIES**: Extract all company/corporate entities
   - Target companies being acquired
   - Subsidiaries and operating entities
   - Holding companies (HoldCo, NewCo, etc.)
   - Business names and trade names
   - Extract ALL mentions, including:
     * "shares in [Company Name]"
     * "acquire [Company Name]"
     * "Business (\"[Name] Entities\")"
     * Multiple entities listed together

3. **INDIVIDUAL PERSONS**: Extract individual names
   - Respondents, applicants, signatories
   - Include any identification numbers (A-numbers, etc.)

4. **CONTEXT**: For each entity, capture:
   - How it's referenced in the document
   - Its role/relationship to the transaction
   - Any qualifiers (jurisdiction, corporate form, etc.)

VALIDATION RULES:
- Extract entity NAMES, not clauses or descriptions
- Skip terms like "shall", "will", "indemnify", "pursuant to", "subject to"
- Skip long multi-sentence text (likely clauses, not names)
- Company names are typically 1-8 words
- Mark placeholders like [●] with is_placeholder: true

REQUIRED JSON FORMAT:
{{
  "parties": [
    {{
      "name": "Actual Company Name or [●] if placeholder",
      "role": "seller|buyer|guarantor|respondent|etc",
      "entity_type": "corporation|individual|partnership|trust|etc",
      "jurisdiction": "jurisdiction if mentioned",
      "confidence": 0.95,
      "context": "How this party is referenced",
      "is_placeholder": true/false
    }}
  ],
  "companies": [
    {{
      "name": "Exact Company Name",
      "company_type": "target|subsidiary|holdco|newco|operating_entity|business",
      "relationship": "being acquired|subsidiary of|parent of|etc",
      "confidence": 0.90,
      "context": "Where/how mentioned",
      "alternate_names": ["other names if any"]
    }}
  ],
  "individuals": [
    {{
      "name": "Full Name",
      "role": "respondent|signatory|director|etc",
      "identifiers": {{"a_number": "...", "case_number": "..."}},
      "confidence": 0.95,
      "context": "How mentioned"
    }}
  ]
}}

CRITICAL: 
- Extract ACTUAL NAMES, not descriptions or clauses
- Do NOT extract legal terms as entity names
- If a placeholder like [●] is used, note it but try to find the actual name elsewhere
- Return ONLY the JSON object, no other text
"""
        return prompt

    def _parse_entity_response(
        self, 
        response: str, 
        document_id: str,
        matter_id: Optional[str]
    ) -> Dict[str, Any]:
        """Parse LLM entity extraction response."""

        try:
            # Clean response
            json_str = response.strip()

            # Remove markdown
            json_str = re.sub(r'```json\s*', '', json_str)
            json_str = re.sub(r'```\s*$', '', json_str)

            # Find JSON object
            start = json_str.find('{')
            end = json_str.rfind('}') + 1
            if start >= 0 and end > start:
                json_str = json_str[start:end]

            data = json.loads(json_str)

            # Validate and enhance
            entities = {
                "parties": self._validate_entities(data.get("parties", []), "party"),
                "companies": self._validate_entities(data.get("companies", []), "company"),
                "individuals": self._validate_entities(data.get("individuals", []), "individual"),
                "metadata": {
                    "document_id": document_id,
                    "matter_id": matter_id,
                    "extracted_at": datetime.now().isoformat()
                }
            }

            return entities

        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse entity extraction response: {e}")
            logger.debug(f"Response: {response[:500]}")
            return {
                "parties": [], 
                "companies": [], 
                "individuals": [], 
                "metadata": {"error": str(e)}
            }

    def _validate_entities(self, entities: List[Dict], entity_type: str) -> List[Dict]:
        """Validate and clean extracted entities."""

        validated = []
        seen_names = set()

        for entity in entities:
            if not isinstance(entity, dict):
                continue

            name = entity.get("name", "").strip()

            # Skip invalid names
            if not name or len(name) < 2:
                continue

            # Skip duplicates (case-insensitive)
            name_lower = name.lower()
            if name_lower in seen_names:
                continue

            # Skip placeholders for actual extraction
            if entity.get("is_placeholder", False) and name in ["[●]", "[•]", "[...]"]:
                logger.debug(f"Skipping placeholder: {name}")
                continue

            # Validate it's not a clause or description
            invalid_indicators = [
                "shall", "will", "must", "may", "should",
                "indemnify", "liability", "warranty", "agreement",
                "clause", "section", "pursuant", "subject to",
                "customary", "standard", "reasonable",
                "as set forth", "in accordance with"
            ]

            if any(indicator in name_lower for indicator in invalid_indicators):
                # If it has many invalid terms, it's likely a clause
                word_count = len(name.split())
                invalid_count = sum(1 for ind in invalid_indicators if ind in name_lower)
                if word_count > 5 and invalid_count > 1:
                    logger.debug(f"Skipping invalid {entity_type} name: {name}")
                    continue

            # Validate confidence
            confidence = entity.get("confidence", 0.8)
            if not 0.0 <= confidence <= 1.0:
                confidence = 0.8
            entity["confidence"] = confidence

            seen_names.add(name_lower)
            validated.append(entity)

        return validated
    
    def extract_from_document(
        self,
        document_content: str,
        clauses: List[Clause],
        document_id: str,
        matter_id: Optional[str] = None,
        document_type: Optional[str] = None,
        document_title: Optional[str] = None,
        parallel: Optional[bool] = None,
        max_workers: Optional[int] = None,
        extraction_schema: Optional[Any] = None
    ) -> List[DecisionAtom]:
        """
        ENHANCED: Two-phase extraction with entity-aware processing and schema-guided extraction.

        Phase 0: Extract entities/parties first (LLM-driven, no hardcoding)
        Phase 1: Extract all decision atoms from clauses
        Phase 2: Filter and enrich with entity information
        Phase 3: Schema-guided extraction for missing required terms (if schema provided)
        """
        if parallel is None:
            parallel = PARALLEL_EXTRACTION
        if max_workers is None:
            max_workers = EXTRACTION_MAX_WORKERS
        
        logger.info(f"Starting ENHANCED extraction from document: {document_id}")

        # PHASE 0: Extract entities first
        logger.info("PHASE 0: Extracting parties and entities (LLM-driven)")
        entities = self.extract_parties_and_entities(
            document_content, document_id, matter_id, document_type
        )

        # PHASE 1: Extract decision atoms from clauses
        logger.info(f"PHASE 1: Extracting decision atoms from {len(clauses)} clauses")
        all_atoms = []
        
        # Extract from clauses (parallel or sequential)
        if parallel and len(clauses) > 1:
            logger.info(f"Processing {len(clauses)} clauses in parallel (max_workers={max_workers})")
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(
                        self.extract_from_clause,
                        clause, document_id, matter_id, document_type, document_title
                    ): clause for clause in clauses
                }
                
                for future in as_completed(futures):
                    try:
                        atoms = future.result()
                        all_atoms.extend(atoms)
                    except Exception as e:
                        logger.warning(f"Error extracting from clause: {e}")
        else:
            for clause in clauses:
                try:
                    atoms = self.extract_from_clause(
                        clause, document_id, matter_id, document_type, document_title
                    )
                    all_atoms.extend(atoms)
                except Exception as e:
                    logger.warning(f"Error extracting from clause: {e}")

        # PHASE 2: Enrich atoms with entity information
        logger.info("PHASE 2: Enriching atoms with entity information")
        enriched_atoms = self._enrich_atoms_with_entities(all_atoms, entities)

        # Convert entities to Decision Atoms
        entity_atoms = self._convert_entities_to_atoms(
            entities, document_id, matter_id, document_type
        )

        # Combine and deduplicate
        all_enriched = enriched_atoms + entity_atoms
        final_atoms = self._deduplicate_atoms(all_enriched)

        # PHASE 3: Schema-guided extraction for missing required terms
        if extraction_schema and document_type and document_type.upper() in ["LOI", "LETTER OF INTENT"]:
            logger.info("PHASE 3: Schema-guided extraction for missing required terms")
            schema_atoms = self._extract_missing_schema_terms(
                document_content, clauses, extraction_schema, final_atoms,
                document_id, matter_id, document_type
            )
            if schema_atoms:
                logger.info(f"Extracted {len(schema_atoms)} additional atoms from schema-guided extraction")
                final_atoms.extend(schema_atoms)
                final_atoms = self._deduplicate_atoms(final_atoms)

        # Filter out null values
        final_atoms = [atom for atom in final_atoms if atom.value is not None]

        logger.info(f"Extraction complete: {len(final_atoms)} decision atoms "
                   f"({len(entity_atoms)} from entities)")

        return final_atoms
    
    def _extract_missing_schema_terms(
        self,
        document_content: str,
        clauses: List[Clause],
        extraction_schema: Any,
        existing_atoms: List[DecisionAtom],
        document_id: str,
        matter_id: Optional[str],
        document_type: Optional[str]
    ) -> List[DecisionAtom]:
        """
        Extract missing required terms from schema using LLM-guided extraction.
        
        Uses the extraction schema to identify required entity types that weren't
        extracted, then uses LLM to search for them in the document.
        """
        from services.learning.schema_service import ExtractionSchema
        
        if not isinstance(extraction_schema, ExtractionSchema):
            return []
        
        # Find required entities that are missing
        existing_atom_names = {atom.name.lower() for atom in existing_atoms}
        missing_required = [
            et for et in extraction_schema.entity_types
            if et.required and et.name.lower() not in existing_atom_names
        ]
        
        if not missing_required:
            return []
        
        logger.info(f"Found {len(missing_required)} missing required entities from schema")
        
        # Use LLM to search for missing terms in document
        missing_terms = [et.name for et in missing_required[:10]]  # Limit to 10 for prompt size
        
        prompt = f"""Search the following LOI document for specific indemnification and deal terms.

DOCUMENT CONTENT:
{document_content[:3000]}

MISSING TERMS TO FIND:
{', '.join(missing_terms)}

For each missing term, search the document and extract:
- The exact value if mentioned (numbers, percentages, amounts, time periods)
- The context where it's mentioned
- Any variations or synonyms used

Focus on these term types:
- cap_percent, cap_amount: Look for "cap", "maximum liability", "limited to X%", "shall not exceed"
- basket_amount, basket_type: Look for "basket", "deductible", "threshold", "first dollar", "tipping"
- survival_general_months, survival_fundamental_months: Look for "survival period", "survive for X months", "warranties survive"
- escrow_percent, escrow_amount, escrow_duration: Look for "escrow", "holdback", "hold back", "escrow amount"
- de_minimis: Look for "de minimis", "minimum threshold"

Return JSON:
{{"found_terms": [
  {{"name": "term_name", "value": extracted_value, "value_type": "float|int|string", "context": "where found", "confidence": 0.8}}
]}}

If a term is NOT found, do NOT include it. Only return terms that are actually mentioned in the document.
Return ONLY valid JSON."""

        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                max_tokens=1500
            )
            
            # Parse response
            import json
            json_str = response.strip()
            json_str = re.sub(r'```json\s*', '', json_str)
            json_str = re.sub(r'```\s*$', '', json_str)
            
            start = json_str.find('{')
            end = json_str.rfind('}') + 1
            if start >= 0 and end > start:
                json_str = json_str[start:end]
            
            data = json.loads(json_str)
            
            schema_atoms = []
            for term_data in data.get("found_terms", []):
                try:
                    atom_name = term_data.get("name", "").strip()
                    value = term_data.get("value")
                    value_type = term_data.get("value_type", "string")
                    confidence = float(term_data.get("confidence", 0.7))
                    
                    # Normalize value
                    normalized_value = self._normalize_value(
                        value, value_type, atom_name, term_data.get("context", "")
                    )
                    
                    if normalized_value is None:
                        continue
                    
                    atom = DecisionAtom(
                        atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                        name=atom_name,
                        value=normalized_value,
                        value_type=value_type,
                        source_type=document_type or "Document",
                        source_ref=document_id,
                        confidence_score=confidence,
                        matter_id=matter_id,
                        clause_id=None,
                        tenant_id="default",
                        metadata={
                            "extracted_via": "schema_guided_extraction",
                            "context": term_data.get("context", "")[:500],
                            "schema_required": True
                        }
                    )
                    schema_atoms.append(atom)
                except Exception as e:
                    logger.warning(f"Error creating schema-guided atom: {e}")
                    continue
            
            return schema_atoms
            
        except Exception as e:
            logger.warning(f"Schema-guided extraction failed: {e}")
            return []

    def _enrich_atoms_with_entities(
        self,
        atoms: List[DecisionAtom],
        entities: Dict[str, Any]
    ) -> List[DecisionAtom]:
        """Enrich decision atoms with entity context."""

        # Build entity lookup
        entity_lookup = {}
        for party in entities.get("parties", []):
            entity_lookup[party["name"].lower()] = party
        for company in entities.get("companies", []):
            entity_lookup[company["name"].lower()] = company

        enriched = []
        for atom in atoms:
            # Check if atom value references an entity
            if isinstance(atom.value, str):
                value_lower = atom.value.lower()
                for entity_name, entity_data in entity_lookup.items():
                    if entity_name in value_lower or value_lower in entity_name:
                        # Add entity context to metadata
                        if not atom.metadata:
                            atom.metadata = {}
                        atom.metadata["entity_reference"] = entity_data
                        break

            enriched.append(atom)

        return enriched

    def _convert_entities_to_atoms(
        self,
        entities: Dict[str, Any],
        document_id: str,
        matter_id: Optional[str],
        document_type: Optional[str]
    ) -> List[DecisionAtom]:
        """Convert extracted entities to Decision Atoms."""

        atoms = []

        # Convert parties
        for party in entities.get("parties", []):
            if party.get("is_placeholder"):
                continue  # Skip placeholders

            role = party.get("role", "").lower()
            name = party.get("name")

            # Create atom based on role
            atom_name = f"{role}_name" if role else "party_name"

            atom = DecisionAtom(
                atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                name=atom_name,
                value=name,
                value_type="string",
                source_type=document_type or "Document",
                source_ref=document_id,
                confidence_score=party.get("confidence", 0.9),
                matter_id=matter_id,
                tenant_id="default",
                metadata={
                    "entity_type": "party",
                    "role": party.get("role"),
                    "jurisdiction": party.get("jurisdiction"),
                    "context": party.get("context"),
                    "extracted_from": "entity_extraction"
                }
            )
            atoms.append(atom)

        # Convert companies with deduplication
        companies_list = entities.get("companies", [])
        logger.info(f"[DEBUG] Converting {len(companies_list)} companies to Decision Atoms")
        for i, c in enumerate(companies_list):
            logger.info(f"[DEBUG] Company {i+1}: name='{c.get('name')}', type='{c.get('company_type')}', confidence={c.get('confidence', 0)}")
        
        # Deduplicate: Group by normalized name, keep highest confidence
        company_map = {}
        for company in companies_list:
            normalized_name = self._normalize_company_name(company.get("name", ""))
            if not normalized_name:
                continue
            
            existing = company_map.get(normalized_name)
            if not existing or company.get("confidence", 0) > existing.get("confidence", 0):
                company_map[normalized_name] = company
        
        # Use deduplicated companies
        companies_list = list(company_map.values())
        logger.info(f"[DEBUG] After deduplication: {len(companies_list)} unique companies")
        
        # Target companies include: target, holdco, newco, acquired companies
        target_companies = [
            c for c in companies_list 
            if c.get("company_type") in ["target", "holdco", "newco", "acquired_company"] 
            or "holdco" in c.get("name", "").lower() 
            or "newco" in c.get("name", "").lower()
        ]
        
        # ADD: Filter out invalid company names
        target_companies = [
            c for c in target_companies
            if self._is_valid_company_name(c.get("name", ""))
        ]
        
        logger.info(f"[DEBUG] Found {len(target_companies)} target companies after filtering")

        if target_companies:
            # Create target_company atom
            if len(target_companies) == 1:
                target_name = target_companies[0]["name"]
            else:
                target_name = " and ".join([c["name"] for c in target_companies])
            
            logger.info(f"[DEBUG] Creating target_company DecisionAtom with value='{target_name}'")

            atom = DecisionAtom(
                atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                name="target_company",
                value=target_name,
                value_type="string",
                source_type=document_type or "Document",
                source_ref=document_id,
                confidence_score=min([c.get("confidence", 0.9) for c in target_companies]),
                matter_id=matter_id,
                tenant_id="default",
                metadata={
                    "entity_type": "company",
                    "company_type": "target",
                    "count": len(target_companies),
                    "extracted_from": "entity_extraction",
                    "all_targets": [c["name"] for c in target_companies]
                }
            )
            atoms.append(atom)
            logger.info(f"[DEBUG] ✓ Created target_company atom: {atom.atom_id}, value='{atom.value}'")
        else:
            logger.warning(f"[DEBUG] ✗ No target companies found! Companies list: {[c.get('name') for c in companies_list]}")

        # Business entities (exclude asset-related names)
        asset_keywords = ["assets", "asset", "liabilities", "liability"]
        business_entities = [
            c for c in companies_list 
            if c.get("company_type") in ["business", "operating_entity"]
            and not any(keyword in c.get("name", "").lower() for keyword in asset_keywords)
        ]
        logger.info(f"[DEBUG] Found {len(business_entities)} business entities after filtering (excluding assets)")
        
        if business_entities:
            business_name = business_entities[0]["name"]
            logger.info(f"[DEBUG] Creating business_name DecisionAtom with value='{business_name}'")

            atom = DecisionAtom(
                atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                name="business_name",
                value=business_name,
                value_type="string",
                source_type=document_type or "Document",
                source_ref=document_id,
                confidence_score=business_entities[0].get("confidence", 0.85),
                matter_id=matter_id,
                tenant_id="default",
                metadata={
                    "entity_type": "company",
                    "company_type": "business",
                    "extracted_from": "entity_extraction"
                }
            )
            atoms.append(atom)
            logger.info(f"[DEBUG] ✓ Created business_name atom: {atom.atom_id}, value='{atom.value}'")
        else:
            logger.warning(f"[DEBUG] ✗ No business entities found! Companies list: {[c.get('name') for c in companies_list]}")
        
        logger.info(f"[DEBUG] Total atoms created from entities: {len(atoms)}")

        return atoms

    def _normalize_company_name(self, name: str) -> str:
        """Normalize company name for deduplication."""
        if not name:
            return ""
        
        # Remove extra whitespace
        normalized = " ".join(name.split())
        
        # Remove trailing punctuation
        normalized = normalized.rstrip(".,;:")
        
        # Case-insensitive comparison
        return normalized.strip()

    def _is_valid_company_name(self, name: str) -> bool:
        """Validate company name before creating Decision Atom."""
        if not name or len(name.strip()) < 3:
            return False
        
        name_lower = name.lower().strip()
        
        # Reject common words
        invalid = {"transferred", "stock", "shares", "company", "business", "target"}
        if name_lower in invalid:
            return False
        
        # Reject all-caps single words (unless it's a known acronym)
        if len(name.split()) == 1 and name.isupper() and len(name) <= 5:
            return False
        
        # Reject sentence-like patterns
        if name.endswith('.') or len(name.split()) > 10:
            return False
        
        return True

    def _deduplicate_atoms(self, atoms: List[DecisionAtom]) -> List[DecisionAtom]:
        """Deduplicate atoms, keeping highest confidence."""

        atom_dict = {}
        for atom in atoms:
            key = (atom.name, str(atom.value))
            if key not in atom_dict or atom.confidence_score > atom_dict[key].confidence_score:
                atom_dict[key] = atom

        return list(atom_dict.values())

    def extract_from_clause(
        self,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str] = None,
        document_type: Optional[str] = None,
        document_title: Optional[str] = None
    ) -> List[DecisionAtom]:
        """Extract decision atoms from clause using DYNAMIC prompt."""

        clause_content = clause.content if hasattr(clause, 'content') else str(clause)

        # Skip very short clauses
        if len(clause_content) < 50:
            return []

        # Skip clauses without decision atom indicators
        has_numbers = bool(re.search(r'\d+', clause_content))
        has_key_terms = bool(re.search(
            r'\b(?:percent|%|amount|price|date|days|months|years|cap|basket|'
            r'survival|escrow|indemnity|warranty|representation|purchase|closing|'
            r'payment|fee|cost|value|threshold|limit|maximum|minimum)\b',
            clause_content, re.IGNORECASE
        ))

        if not (has_numbers or has_key_terms):
            return []

        prompt = self._build_dynamic_extraction_prompt(clause, document_type)

        system_prompt = """You are a legal data extraction expert. Extract ALL structured data as JSON.
Return ONLY valid JSON with no explanatory text."""

        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=1500
            )

            atoms = self._parse_llm_response(
                response, clause, document_id, matter_id, document_type
            )

            return [a for a in atoms if a.value is not None]

        except Exception as e:
            logger.warning(f"Error extracting from clause {clause.id}: {e}")
            return []

    def _build_dynamic_extraction_prompt(
        self, 
        clause: Clause, 
        document_type: Optional[str]
    ) -> str:
        """Build fully dynamic extraction prompt without hardcoding."""

        clause_content = clause.content[:2000]
        
        # Add specific guidance for LOI documents to extract indemnification terms
        indemnity_guidance = ""
        if document_type and document_type.upper() in ["LOI", "LETTER OF INTENT"]:
            indemnity_guidance = """
CRITICAL - INDEMNIFICATION TERMS (for LOI documents):
Extract these specific terms if mentioned (even implicitly):
- **cap_percent**: Indemnification cap as percentage (e.g., "10%", "10 percent", "ten percent")
- **cap_amount**: Indemnification cap as absolute amount (e.g., "EUR 10,000,000")
- **basket_amount**: Basket/deductible threshold amount (e.g., "EUR 500,000", "€500,000")
- **basket_type**: Basket type - "first_dollar", "deductible", or "tipping"
- **survival_general_months**: General warranty survival period in months (e.g., "18 months", "24 months")
- **survival_fundamental_months**: Fundamental warranty survival in months (e.g., "36 months", "indefinite" = -1)
- **escrow_percent**: Escrow holdback percentage (e.g., "10%", "15 percent")
- **escrow_amount**: Escrow holdback absolute amount
- **escrow_duration**: Escrow duration in months
- **de_minimis**: De minimis threshold amount

Look for phrases like:
- "cap on liability", "maximum liability", "limited to X%", "shall not exceed X%"
- "basket", "deductible", "threshold", "first dollar", "tipping basket"
- "survival period", "survive for X months", "warranties survive"
- "escrow", "holdback", "hold back", "escrow amount", "escrow percentage"
- "de minimis", "minimum threshold"

If terms are referenced as "customary" or "standard", note that but still extract any specific values mentioned."""

        prompt = f"""Extract ALL structured data from this clause. Be comprehensive and adaptive.

CLAUSE: {clause_content}

EXTRACT ALL:
- Monetary amounts (prices, fees, payments, thresholds)
- Percentages and ratios
- Time periods (days, months, years, deadlines)
- Dates
- Counts and quantities
- Categories and types
- Jurisdictions and locations
- Names and identifiers
- Boolean conditions (yes/no)
- Any other structured data with clear values{indemnity_guidance}

DYNAMIC NAMING:
- Use descriptive names based on the actual content
- Examples: "purchase_price", "closing_date", "cap_percent", "survival_general_months", "basket_amount", "escrow_percent"
- For indemnification terms, use exact names: "cap_percent", "basket_amount", "basket_type", "survival_general_months", "survival_fundamental_months", "escrow_percent", "escrow_duration", "de_minimis"
- For unfamiliar terms, create logical names from the context

VALUE EXTRACTION:
- Extract actual numeric values, not placeholders
- For percentages: extract the number (e.g., "10%" → 10.0, not "10%")
- For amounts: extract the number with currency if available (e.g., "EUR 500,000" → 500000.0)
- For time periods: extract months as integer (e.g., "18 months" → 18)
- For "indefinite" survival, use -1

JSON FORMAT:
{{"decision_atoms": [{{"name": "descriptive_name", "value": actual_value, "value_type": "float|int|string|boolean", "confidence": 0.90, "context": "relevant context"}}]}}

If no structured data found: {{"decision_atoms": []}}

Return ONLY the JSON object."""

        return prompt

    def _parse_llm_response(
        self,
        response: str,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str],
        document_type: Optional[str]
    ) -> List[DecisionAtom]:
        """Parse LLM response with robust error handling."""

        decision_atoms = []

        try:
            # Clean response
            json_str = response.strip()

            # Remove markdown
            json_str = re.sub(r'```json\s*', '', json_str)
            json_str = re.sub(r'```\s*$', '', json_str)

            # Find JSON object
            start = json_str.find('{')
            end = json_str.rfind('}') + 1
            if start >= 0 and end > start:
                json_str = json_str[start:end]

            data = json.loads(json_str)

            for atom_data in data.get("decision_atoms", []):
                try:
                    atom_name = atom_data.get("name", "unknown")
                    value = atom_data.get("value")
                    value_type = atom_data.get("value_type", "string")
                    confidence = float(atom_data.get("confidence", 0.8))

                    # Normalize value_type to valid types
                    if value_type == "string_array":
                        value_type = "list"
                    elif value_type not in ["float", "int", "string", "boolean", "list"]:
                        # Default to string if unknown type
                        value_type = "string"

                    if confidence > 1.0:
                        confidence = 0.95

                    # Normalize value
                    normalized_value = self._normalize_value(
                        value, value_type, atom_name,
                        atom_data.get("context", "")
                    )
                    
                    if normalized_value is None:
                        continue
                    
                    decision_atom = DecisionAtom(
                        atom_id=f"atom_{uuid.uuid4().hex[:12]}",
                        name=atom_name.strip(),
                        value=normalized_value,
                        value_type=value_type,
                        source_type=document_type or "Document",
                        source_ref=clause.id,
                        confidence_score=confidence,
                        matter_id=matter_id,
                        clause_id=clause.id,
                        tenant_id="default",
                        metadata={
                            "context": str(atom_data.get("context", ""))[:500],
                            "extracted_from": clause.clause_type if hasattr(clause, 'clause_type') else "unknown"
                        }
                    )
                    
                    decision_atoms.append(decision_atom)
                    
                except Exception as e:
                    logger.warning(f"Error creating DecisionAtom: {e}")
                    continue
            
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse LLM response: {e}")
            logger.debug(f"Response: {response[:500]}")
        
        return decision_atoms

    def _normalize_value(
        self, 
        value: Any, 
        value_type: str, 
        atom_name: str = "", 
        context: str = ""
    ) -> Any:
        """Normalize value based on type with special handling for indemnification terms."""

        if value is None:
            return None

        try:
            if value_type == "float":
                if isinstance(value, str):
                    # Remove commas, currency symbols, and percentage signs
                    cleaned = re.sub(r'[,\s€$£¥]', '', str(value))
                    # Extract number (handles percentages like "10%" -> 10.0)
                    number = re.search(r'[\d.]+', cleaned)
                    if number:
                        return float(number.group())
                    return None
                return float(value)
            elif value_type == "int":
                if isinstance(value, str):
                    # For survival periods, handle "indefinite" as -1
                    if "indefinite" in value.lower() and "survival" in atom_name.lower():
                        return -1
                    # Extract number
                    number = re.search(r'\d+', str(value))
                    if number:
                        num = int(number.group())
                        # Normalize years to months for survival periods
                        if "survival" in atom_name.lower() or "escrow_duration" in atom_name.lower():
                            if "year" in value.lower() and num > 0:
                                num = num * 12
                        return num
                    return None
                return int(value)
            elif value_type == "boolean":
                if isinstance(value, str):
                    return value.lower() in ["true", "yes", "1"]
                return bool(value)
            else:
                # For string values, normalize basket_type
                if atom_name == "basket_type" and isinstance(value, str):
                    value_lower = value.lower()
                    if "first dollar" in value_lower or "first_dollar" in value_lower:
                        return "first_dollar"
                    elif "deductible" in value_lower:
                        return "deductible"
                    elif "tipping" in value_lower:
                        return "tipping"
                return str(value)
        except (ValueError, TypeError):
            return value
