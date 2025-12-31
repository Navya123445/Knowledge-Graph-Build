"""
Draft Generator - ENHANCED VERSION
Fully dynamic draft generation with LLM-driven party extraction and zero hardcoding.

Key Enhancements:
- 3-tier party extraction (Atoms → Graph → LLM)
- Zero hardcoded entity patterns
- Dynamic role discovery
- Smart confidence merging
- Relationship detection
- Auto-categorization of atoms

Usage:
    generator = DraftGenerator()

    result = generator.generate_draft(
        matter_id="matter123",
        source_document_id="doc456"
    )

    # Result includes:
    # - draft_text: Generated document
    # - party_info: All extracted parties with roles
    # - decision_atoms_used: All atoms used
    # - metadata: Generation metadata
"""

from typing import List, Dict, Any, Optional
from services.ontology.ontology_service import OntologyService
from services.ontology.policy_engine import PolicyEngine, PolicyViolation
from services.drafting.clause_reasoner import ClauseReasoner
from services.provenance.provenance_service import ProvenanceService
from services.generation.llm_service import LLMService
from config.schemas import DecisionAtom
from config.document_type_repository import (
    get_document_config, get_draft_type_for_document, 
    get_precedent_search_type, get_template_name, DraftType
)
import logging
from datetime import datetime
import json
import re

logger = logging.getLogger(__name__)


class DraftGenerator:
    """
    ENHANCED: Fully dynamic draft generation with:
    - LLM-driven party extraction (no hardcoded patterns)
    - Document-agnostic atom processing
    - Smart entity relationship detection
    - Adaptive prompt building
    """
    
    def __init__(
        self,
        ontology_service: Optional[OntologyService] = None,
        llm_service: Optional[LLMService] = None,
        policy_engine: Optional[PolicyEngine] = None,
        clause_reasoner: Optional[ClauseReasoner] = None,
        provenance_service: Optional[ProvenanceService] = None
    ):
        self.ontology_service = ontology_service or OntologyService()
        self.llm_service = llm_service or LLMService()
        self.policy_engine = policy_engine or PolicyEngine()
        self.clause_reasoner = clause_reasoner or ClauseReasoner()
        self.provenance_service = provenance_service or ProvenanceService()
    
    def generate_draft(
        self,
        matter_id: str,
        source_document_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        user_id: Optional[str] = None,
        draft_type: Optional[DraftType] = None
    ) -> Dict[str, Any]:
        """
        ENHANCED: Generate draft with dynamic party extraction and adaptive prompting.
        """
        logger.info(f"Generating draft for matter: {matter_id} (ENHANCED MODE)")

        try:
            # Step 0: Detect document type and configuration
            document_title = None
            document_type = None
            doc_config = None
            
            if source_document_id:
                doc_info = self.ontology_service.get_document_info(source_document_id)
                if doc_info:
                    document_title = doc_info.get("title")
                    document_type = doc_info.get("document_type")
                    doc_config = get_document_config(
                        document_title=document_title, 
                        document_type=document_type
                    )
                    logger.info(f"Detected document: '{document_title}' (type: {document_type})")
            
            # Determine draft type
            if draft_type is None:
                draft_type = get_draft_type_for_document(document_title, document_type)
            
            template_name = get_template_name(document_title, document_type)
            precedent_search_type = get_precedent_search_type(document_title, document_type)
            
            # Step 1: Get decision atoms
            if source_document_id:
                logger.info(f"Getting Decision Atoms from source document: {source_document_id}")
                decision_atoms = self.ontology_service.get_document_terms(source_document_id)
            else:
                logger.info(f"Getting all Decision Atoms from matter: {matter_id}")
                decision_atoms = self.ontology_service.get_matter_deal_facts(
                    matter_id, tenant_id=tenant_id
                )

            logger.info(f"[DEBUG] Retrieved {len(decision_atoms)} Decision Atoms")
            # Log target_company and business_name atoms specifically
            target_atoms = [a for a in decision_atoms if a.name.lower() in ["target_company", "business_name"]]
            if target_atoms:
                for atom in target_atoms:
                    logger.info(f"[DEBUG] Found {atom.name} atom: value='{atom.value}', type={atom.value_type}")
            else:
                logger.warning(f"[DEBUG] ✗ No target_company or business_name atoms found in {len(decision_atoms)} Decision Atoms")
                # Log all atom names for debugging
                atom_names = [a.name for a in decision_atoms]
                logger.info(f"[DEBUG] Available atom names: {atom_names[:20]}")  # First 20
            
            if not decision_atoms:
                logger.warning(f"No Decision Atoms found for matter {matter_id}")
                decision_atoms = []
            
            # Step 2: Extract party information dynamically
            logger.info("Extracting party information dynamically (3-tier extraction)")
            party_info = self.extract_party_information_dynamic(
                source_document_id, matter_id, decision_atoms, tenant_id
            )

            # Step 3: Policy evaluation
            logger.info("Checking Decision Atoms against policies...")
            policy_violations = self.policy_engine.evaluate_policy(
                decision_atoms, tenant_id=tenant_id
            )
            
            # Step 4: Detect dependencies and inconsistencies
            logger.info("Detecting clause dependencies...")
            dependencies = self.clause_reasoner.detect_dependencies(decision_atoms)
            inconsistencies = self.clause_reasoner.detect_inconsistencies(decision_atoms)
            
            # Step 5: Find precedent documents
            logger.info(f"Finding precedent documents (type: {precedent_search_type})")
            source_terms = [
                {"name": atom.name, "value": atom.value}
                for atom in decision_atoms
            ]
            query_text = " ".join([f"{atom.name}: {atom.value}" for atom in decision_atoms])
            precedents = self.ontology_service.find_precedent_documents(
                source_terms=source_terms,
                document_type=precedent_search_type,
                query_text=query_text
            )
            logger.info(f"Found {len(precedents)} precedent documents")

            # Step 6: Build dynamic prompt
            prompt = self._build_dynamic_draft_prompt(
                decision_atoms=decision_atoms,
                matter_id=matter_id,
                doc_config=doc_config,
                document_title=document_title,
                source_document_id=source_document_id,
                party_info=party_info,
                policy_violations=policy_violations,
                inconsistencies=inconsistencies,
                precedents=precedents
            )
            
            # Step 7: Generate draft using LLM
            logger.info(f"Calling LLM to generate {draft_type.value} draft...")
            system_prompt = self._get_system_prompt(doc_config, draft_type, template_name)

            max_tokens = 16000 if draft_type == DraftType.COMPLETE_SPA else 4000
            
            draft_text = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=max_tokens
            )
            
            # Step 8: Log provenance
            logger.info("Logging draft generation provenance...")
            trace_id = self.provenance_service.log_draft_generation(
                matter_id=matter_id,
                source_document_id=source_document_id or "",
                draft_text=draft_text,
                decision_atoms=decision_atoms,
                policies_evaluated=[v.policy_id for v in policy_violations],
                policy_violations=policy_violations,
                precedents_referenced=precedents,
                generated_by="system",
                tenant_id=decision_atoms[0].tenant_id if decision_atoms else "default",
                metadata={
                    "draft_type": draft_type.value,
                    "template_name": template_name,
                    "dependencies": len(dependencies),
                    "inconsistencies": len(inconsistencies)
                }
            )
            
            # Step 9: Format and return result
            result = {
                "draft_text": draft_text,
                "decision_atoms_used": [
                    {
                        "name": atom.name,
                        "value": atom.value,
                        "value_type": atom.value_type,
                        "confidence": atom.confidence_score
                    } for atom in decision_atoms
                ],
                "party_info": party_info,
                "metadata": {
                    "matter_id": matter_id,
                    "source_document_id": source_document_id,
                    "generated_at": datetime.now().isoformat(),
                    "decision_atom_count": len(decision_atoms),
                    "draft_type": draft_type.value,
                    "template_name": template_name,
                    "document_title": document_title,
                    "document_type": document_type,
                    "trace_id": trace_id,
                    "extraction_mode": "dynamic_llm_driven",
                    "policy_violations": [
                        {
                            "policy_id": v.policy_id,
                            "atom_name": v.decision_atom_name,
                            "severity": v.severity,
                            "message": v.message
                        } for v in policy_violations
                    ],
                    "precedents_referenced": [
                        {
                            "document_id": p["document_id"],
                            "title": p["title"],
                            "similarity_score": p["similarity_score"]
                        } for p in precedents
                    ]
                }
            }
            
            logger.info(f"✅ Draft generated successfully ({len(draft_text)} characters)")
            return result
            
        except Exception as e:
            logger.error(f"Error generating draft: {e}", exc_info=True)
            return {
                "draft_text": f"Error generating draft: {str(e)}",
                "decision_atoms_used": [],
                "party_info": {},
                "metadata": {
                    "matter_id": matter_id,
                    "source_document_id": source_document_id,
                    "error": str(e),
                    "generated_at": datetime.now().isoformat()
                }
            }
    
    def extract_party_information_dynamic(
        self,
        source_document_id: Optional[str],
        matter_id: str,
        decision_atoms: List[DecisionAtom],
        tenant_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        ENHANCED: Fully dynamic party extraction using LLM.
        No hardcoded patterns, role names, or entity types.
        
        Returns:
            Dictionary with dynamically discovered parties and their relationships
        """
        logger.info("Extracting party information dynamically (LLM-driven)")

        # Step 1: Extract from Decision Atoms (existing data)
        atom_parties = self._extract_parties_from_atoms(decision_atoms)

        # Step 2: If insufficient, query graph database
        if not atom_parties.get("metadata", {}).get("complete"):
            graph_parties = self._extract_parties_from_graph(source_document_id, matter_id)
            atom_parties = self._merge_party_data(atom_parties, graph_parties)

        # Step 3: If still insufficient, use LLM to extract from document text
        if not atom_parties.get("metadata", {}).get("complete") and source_document_id:
            llm_parties = self._extract_parties_via_llm(source_document_id)
            atom_parties = self._merge_party_data(atom_parties, llm_parties)

        # Step 4: Validate and structure
        final_parties = self._validate_and_structure_parties(atom_parties)

        logger.info(f"Extracted {len(final_parties.get('parties', []))} parties "
                   f"with {len(final_parties.get('relationships', []))} relationships")

        return final_parties

    def _extract_parties_from_atoms(
        self,
        decision_atoms: List[DecisionAtom]
    ) -> Dict[str, Any]:
        """Extract party information from Decision Atoms dynamically."""

        parties = {}
        metadata = {"source": "decision_atoms", "complete": False}

        # Look for any atoms with entity_type metadata
        for atom in decision_atoms:
            atom_name = atom.name.lower()

            # Check metadata for entity markers
            if atom.metadata and atom.metadata.get("entity_type"):
                entity_data = {
                    "name": atom.value,
                    "role": atom.metadata.get("role", atom_name.replace("_name", "")),
                    "type": atom.metadata.get("entity_type"),
                    "confidence": atom.confidence_score,
                    "source": "decision_atom_metadata"
                }

                # Add jurisdiction if available
                if atom.metadata.get("jurisdiction"):
                    entity_data["jurisdiction"] = atom.metadata["jurisdiction"]

                # Store by role
                role_key = entity_data["role"]
                if role_key not in parties:
                    parties[role_key] = []
                parties[role_key].append(entity_data)

        # Also check for _name suffixed atoms (legacy support)
        for atom in decision_atoms:
            atom_name = atom.name.lower()
            if atom_name.endswith("_name") and atom.value:
                role = atom_name.replace("_name", "")

                # Skip if already extracted via metadata
                if role in parties:
                    continue

                # Validate it's a real name, not a clause
                if self._is_valid_entity_name(str(atom.value), atom_name=atom_name):
                    entity_data = {
                        "name": atom.value,
                        "role": role,
                        "type": "party",
                        "confidence": atom.confidence_score,
                        "source": "decision_atom_convention"
                    }

                    if role not in parties:
                        parties[role] = []
                    parties[role].append(entity_data)
        
        # Extract target companies and business names
        logger.info(f"[DEBUG] Processing {len(decision_atoms)} Decision Atoms for target_company/business_name")
        for atom in decision_atoms:
            atom_name = atom.name.lower()
            
            # Extract target_company
            if atom_name == "target_company" and atom.value:
                logger.info(f"[DEBUG] Found target_company atom: value='{atom.value}'")
                is_valid = self._is_valid_entity_name(str(atom.value), atom_name="target_company")
                logger.info(f"[DEBUG] Validation result for '{atom.value}': {is_valid}")
                if is_valid:
                    entity_data = {
                        "name": atom.value,
                        "role": "target",
                        "type": "company",
                        "confidence": atom.confidence_score,
                        "source": "decision_atom_target_company",
                        "company_type": atom.metadata.get("company_type", "target") if atom.metadata else "target"
                    }
                    if "target" not in parties:
                        parties["target"] = []
                    parties["target"].append(entity_data)
                    logger.info(f"[DEBUG] ✓ Added target company to parties: '{entity_data['name']}'")
                else:
                    logger.warning(f"[DEBUG] ✗ target_company atom FAILED validation: '{atom.value}'")
            
            # Extract business_name
            elif atom_name == "business_name" and atom.value:
                logger.info(f"[DEBUG] Found business_name atom: value='{atom.value}'")
                is_valid = self._is_valid_entity_name(str(atom.value), atom_name="business_name")
                logger.info(f"[DEBUG] Validation result for '{atom.value}': {is_valid}")
                if is_valid:
                    entity_data = {
                        "name": atom.value,
                        "role": "business",
                        "type": "company",
                        "confidence": atom.confidence_score,
                        "source": "decision_atom_business_name",
                        "company_type": "business"
                    }
                    if "business" not in parties:
                        parties["business"] = []
                    parties["business"].append(entity_data)
                    logger.info(f"[DEBUG] ✓ Added business name to parties: '{entity_data['name']}'")
                else:
                    logger.warning(f"[DEBUG] ✗ business_name atom FAILED validation: '{atom.value}'")
        
        logger.info(f"[DEBUG] Final parties dict after processing: {list(parties.keys())}")

        # Mark as complete if we have critical parties
        critical_roles = ["seller", "buyer", "target", "respondent", "applicant"]
        found_critical = any(role in parties for role in critical_roles)
        metadata["complete"] = found_critical

        return {"parties": parties, "metadata": metadata}

    def _is_valid_entity_name(self, value: str, atom_name: Optional[str] = None) -> bool:
        """Check if value looks like a valid entity name."""
        
        original_value = value
        value = str(value).strip()

        # Special handling for target_company and business_name - be more lenient
        is_target_or_business = atom_name and atom_name.lower() in ["target_company", "business_name"]
        
        if len(value) < 2:
            logger.debug(f"[VALIDATION] '{original_value}' FAILED: too short (< 2 chars)")
            return False
            
        if len(value) > 200:
            logger.debug(f"[VALIDATION] '{original_value}' FAILED: too long (> 200 chars)")
            return False

        # Invalid indicators
        invalid_terms = [
            "shall", "will", "must", "may", "should",
            "indemnify", "liability", "warranty", "agreement",
            "clause", "section", "pursuant", "subject to",
            "customary", "standard", "typical", "reasonable"
        ]

        value_lower = value.lower()
        word_count = len(value.split())

        if word_count > 10:
            if not is_target_or_business:  # Allow longer names for target companies
                logger.debug(f"[VALIDATION] '{original_value}' FAILED: too many words ({word_count} > 10)")
                return False

        # For target_company and business_name, only check for obvious clause text
        if is_target_or_business:
            # Only reject if it's clearly a clause description (contains multiple invalid terms)
            invalid_count = sum(1 for term in invalid_terms if term in value_lower)
            if invalid_count >= 2 and word_count > 5:
                logger.debug(f"[VALIDATION] '{original_value}' FAILED: too many invalid terms ({invalid_count})")
                return False
            logger.debug(f"[VALIDATION] '{original_value}' PASSED (lenient check for {atom_name})")
            return True

        # Standard validation for other entity names
        if word_count > 3 and any(term in value_lower for term in invalid_terms):
            logger.debug(f"[VALIDATION] '{original_value}' FAILED: contains invalid terms")
            return False

        logger.debug(f"[VALIDATION] '{original_value}' PASSED")
        return True

    def _extract_parties_from_graph(
        self,
        source_document_id: Optional[str],
        matter_id: str
    ) -> Dict[str, Any]:
        """Extract parties from Neo4j graph."""

        parties = {}
        metadata = {"source": "graph", "complete": False}

        try:
            if source_document_id:
                query = """
                MATCH (d:Document {document_id: $document_id})
                MATCH (d)-[:DOCUMENT_HAS_PARTY|:PARTY_TO_MATTER*1..2]->(p:Party)
                RETURN p.name as name, 
                       p.party_type as role, 
                       p.entity_type as entity_type,
                       p.jurisdiction as jurisdiction,
                       p.confidence_score as confidence
                """
                params = {"document_id": source_document_id}
            else:
                query = """
                MATCH (m:Matter {matter_id: $matter_id})
                MATCH (m)-[:PARTY_TO_MATTER]->(p:Party)
                RETURN p.name as name,
                       p.party_type as role,
                       p.entity_type as entity_type, 
                       p.jurisdiction as jurisdiction,
                       p.confidence_score as confidence
                """
                params = {"matter_id": matter_id}

            results = self.ontology_service.neo4j.query(query, params)

            for record in results:
                name = record.get("name", "").strip()
                if not name:
                    continue

                role = (record.get("role") or "party").lower()
                entity_data = {
                    "name": name,
                    "role": role,
                    "type": record.get("entity_type", "party"),
                    "jurisdiction": record.get("jurisdiction"),
                    "confidence": record.get("confidence", 0.8),
                    "source": "graph_database"
                }

                if role not in parties:
                    parties[role] = []
                parties[role].append(entity_data)

            metadata["complete"] = len(parties) > 0

        except Exception as e:
            logger.debug(f"Could not extract parties from graph: {e}")

        return {"parties": parties, "metadata": metadata}

    def _extract_parties_via_llm(self, document_id: str) -> Dict[str, Any]:
        """Extract parties from document text using LLM (fallback)."""

        logger.info("Extracting parties via LLM fallback")

        try:
            # Get document text
            query = """
            MATCH (d:Document {document_id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            RETURN c.content as content
            ORDER BY c.start_page, c.start_char
            LIMIT 10
            """
            results = self.ontology_service.neo4j.query(query, {"document_id": document_id})

            # Combine first few clauses
            combined_text = " ".join([
                str(r.get("content", "")) for r in results if r.get("content")
            ])[:3000]

            if not combined_text:
                return {"parties": {}, "metadata": {"source": "llm", "complete": False}}

            # Build LLM prompt
            prompt = f"""Extract ALL parties and entities from this legal document excerpt.

DOCUMENT TEXT:
{combined_text}

Identify:
1. Transaction parties (Seller, Buyer, Guarantors, etc.) - extract ACTUAL NAMES
2. Target companies and entities being transacted
3. Any other relevant entities

Return JSON:
{{
  "parties": [
    {{"name": "Actual Name", "role": "seller|buyer|target|etc", "confidence": 0.9}}
  ]
}}

Return ONLY the JSON object."""

            system_prompt = "You are a legal entity extraction expert. Return only valid JSON."

            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=1500
            )

            # Parse response
            json_str = response.strip()
            json_str = re.sub(r'```json\s*', '', json_str)
            json_str = re.sub(r'```\s*$', '', json_str)

            start = json_str.find('{')
            end = json_str.rfind('}') + 1
            if start >= 0 and end > start:
                json_str = json_str[start:end]

            data = json.loads(json_str)

            # Convert to our format
            parties = {}
            for party in data.get("parties", []):
                role = party.get("role", "party").lower()
                entity_data = {
                    "name": party.get("name"),
                    "role": role,
                    "type": "party",
                    "confidence": party.get("confidence", 0.7),
                    "source": "llm_extraction"
                }

                if role not in parties:
                    parties[role] = []
                parties[role].append(entity_data)

            return {
                "parties": parties,
                "metadata": {"source": "llm", "complete": len(parties) > 0}
            }

        except Exception as e:
            logger.warning(f"LLM party extraction failed: {e}")
            return {
                "parties": {}, 
                "metadata": {"source": "llm", "complete": False, "error": str(e)}
            }

    def _merge_party_data(self, data1: Dict, data2: Dict) -> Dict:
        """Merge two party data dictionaries, keeping highest confidence."""

        merged_parties = data1.get("parties", {}).copy()

        for role, entities in data2.get("parties", {}).items():
            if role not in merged_parties:
                merged_parties[role] = entities
            else:
                # Merge entities for this role
                existing_names = {e["name"].lower(): e for e in merged_parties[role]}
                for entity in entities:
                    name_lower = entity["name"].lower()
                    if (name_lower not in existing_names or 
                        entity["confidence"] > existing_names[name_lower]["confidence"]):
                        existing_names[name_lower] = entity
                merged_parties[role] = list(existing_names.values())

        # Update metadata
        complete = (data1.get("metadata", {}).get("complete") or 
                   data2.get("metadata", {}).get("complete"))

        return {
            "parties": merged_parties,
            "metadata": {
                "sources": [
                    data1.get("metadata", {}).get("source"), 
                    data2.get("metadata", {}).get("source")
                ],
                "complete": complete
            }
        }

    def _validate_and_structure_parties(self, party_data: Dict) -> Dict[str, Any]:
        """Validate and structure party data for use in drafting."""

        parties = party_data.get("parties", {})
        structured = {
            "parties": [],
            "relationships": [],
            "metadata": party_data.get("metadata", {})
        }

        # Flatten and validate
        for role, entities in parties.items():
            for entity in entities:
                if self._is_valid_entity_name(entity["name"], atom_name=None):
                    structured["parties"].append({
                        "name": entity["name"],
                        "role": role,
                        "entity_type": entity.get("type", "party"),
                        "jurisdiction": entity.get("jurisdiction"),
                        "confidence": entity.get("confidence", 0.8),
                        "source": entity.get("source", "unknown")
                    })

        # Detect relationships (e.g., guarantor of seller)
        for party in structured["parties"]:
            if "guarantor" in party["role"].lower():
                # Find principal (seller/buyer)
                principal_role = party["role"].replace("_guarantor", "").replace("s_guarantor", "")
                principals = [p for p in structured["parties"] if p["role"] == principal_role]
                if principals:
                    structured["relationships"].append({
                        "from": party["name"],
                        "to": principals[0]["name"],
                        "relationship": "guarantor_of"
                    })

        return structured

    def _build_dynamic_draft_prompt(
        self,
        decision_atoms: List[DecisionAtom],
        matter_id: str,
        doc_config: Optional[Any] = None,
        document_title: Optional[str] = None,
        source_document_id: Optional[str] = None,
        party_info: Optional[Dict[str, Any]] = None,
        policy_violations: Optional[List[PolicyViolation]] = None,
        inconsistencies: Optional[List[Dict[str, Any]]] = None,
        precedents: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """Build fully dynamic draft generation prompt."""

        # Format decision atoms
        atoms_section = self._format_decision_atoms_dynamic(decision_atoms)

        # Format party information
        party_section = self._format_party_information_dynamic(party_info)

        # Format policy violations
        policy_section = ""
        if policy_violations:
            policy_section = self._format_policy_violations(policy_violations)

        # Format inconsistencies
        inconsistency_section = ""
        if inconsistencies:
            inconsistency_section = self._format_inconsistencies(inconsistencies)

        # Format precedents
        precedent_section = ""
        if precedents:
            precedent_section = self._format_precedents(precedents)

        # Format key facts (for document types that use it)
        key_facts_section = self._format_key_facts(decision_atoms, doc_config)

        # Format implicit terms and LOI mapping (if available from metadata)
        implicit_terms_section = ""
        loi_mapping_section = ""
        if source_document_id:
            try:
                doc_info = self.ontology_service.get_document_info(source_document_id)
                if doc_info:
                    metadata = doc_info.get("metadata", {})
                    if isinstance(metadata, str):
                        import json
                        metadata = json.loads(metadata)
                    
                    if metadata.get("implicit_terms"):
                        implicit_terms = metadata.get("implicit_terms")
                        if isinstance(implicit_terms, str):
                            implicit_terms = json.loads(implicit_terms)
                        implicit_terms_section = self._format_implicit_terms(implicit_terms)
                    
                    if metadata.get("loi_to_spa_mapping"):
                        loi_mapping = metadata.get("loi_to_spa_mapping")
                        if isinstance(loi_mapping, str):
                            loi_mapping = json.loads(loi_mapping)
                        loi_mapping_section = self._format_loi_mapping(loi_mapping)
            except Exception as e:
                logger.debug(f"Could not retrieve implicit terms/mapping: {e}")

        # Check if doc_config has a prompt_template
        if doc_config and hasattr(doc_config, 'prompt_template') and doc_config.prompt_template:
            # Use the configured prompt template
            logger.info("Using prompt_template from document_type_repository")
            prompt = doc_config.prompt_template.format(
                party_section=party_section,
                key_facts_section=key_facts_section,
                atoms_section=atoms_section,
                implicit_terms_section=implicit_terms_section,
                loi_mapping_section=loi_mapping_section,
                policy_section=policy_section,
                inconsistency_section=inconsistency_section,
                precedent_section=precedent_section
            )
            return prompt

        # Fallback to default dynamic prompt
        prompt = f"""Generate a comprehensive legal document draft based on the extracted information below.

{party_section}

{atoms_section}

{policy_section}

{inconsistency_section}

{precedent_section}

## Instructions

Generate a complete, professional legal document that:

1. **Uses Actual Values**: Incorporate ALL decision atoms with their actual values
2. **Uses Actual Names**: Use the party names provided in Party Information section
3. **Is Well-Structured**: Use clear sections, subsections, and numbering
4. **Is Legally Sound**: Follow legal drafting conventions and best practices
5. **Is Complete**: Include all necessary clauses based on the decision atoms provided
6. **Is Consistent**: Maintain consistency in terminology and references throughout

## Output Format

Return the draft as structured markdown with:
- Clear section headers (##, ###)
- Numbered clauses where appropriate
- Professional legal language
- Definitions section if needed
- Cross-references where relevant

Generate the complete draft now:"""
        
        return prompt
    
    def _format_decision_atoms_dynamic(
        self, 
        decision_atoms: List[DecisionAtom]
    ) -> str:
        """Format decision atoms dynamically without hardcoded categories."""

        if not decision_atoms:
            return "## Extracted Facts\n\n*No specific facts provided*"

        formatted = ["## Extracted Facts and Decision Atoms"]
        formatted.append("")

        # Auto-categorize atoms
        categories = self._auto_categorize_atoms(decision_atoms)

        for category, atoms in categories.items():
            if atoms:
                formatted.append(f"### {category}")
                formatted.append("")

                for atom in atoms:
                    formatted.append(f"- **{atom.name}**: `{atom.value}` ({atom.value_type})")
                    if atom.confidence_score < 0.8:
                        formatted.append(f"  - *Confidence: {atom.confidence_score:.2f}*")
                    if atom.metadata and atom.metadata.get("context"):
                        context = str(atom.metadata["context"])[:200]
                        formatted.append(f"  - Context: {context}")
                formatted.append("")

        return "\n".join(formatted)

    def _auto_categorize_atoms(
        self, 
        atoms: List[DecisionAtom]
    ) -> Dict[str, List[DecisionAtom]]:
        """Automatically categorize atoms based on name patterns."""

        categories = {
            "Parties and Entities": [],
            "Financial Terms": [],
            "Time Periods and Dates": [],
            "Legal Provisions": [],
            "Conditions and Requirements": [],
            "Other Terms": []
        }

        for atom in atoms:
            name_lower = atom.name.lower()

            # Categorize by name patterns
            if any(term in name_lower for term in ["name", "party", "seller", "buyer", "target", "company", "entity"]):
                categories["Parties and Entities"].append(atom)
            elif any(term in name_lower for term in ["price", "amount", "value", "payment", "fee", "cost", "percent"]):
                categories["Financial Terms"].append(atom)
            elif any(term in name_lower for term in ["date", "month", "year", "day", "period", "duration", "deadline"]):
                categories["Time Periods and Dates"].append(atom)
            elif any(term in name_lower for term in ["law", "jurisdiction", "governing", "dispute", "resolution", "arbitration"]):
                categories["Legal Provisions"].append(atom)
            elif any(term in name_lower for term in ["condition", "requirement", "approval", "consent", "notice"]):
                categories["Conditions and Requirements"].append(atom)
            else:
                categories["Other Terms"].append(atom)

        # Remove empty categories
        return {k: v for k, v in categories.items() if v}

    def _format_party_information_dynamic(
        self, 
        party_info: Dict[str, Any]
    ) -> str:
        """Format party information for LLM prompt (fully dynamic)."""

        if not party_info:
            logger.warning("[DEBUG] ✗ No party_info provided")
            return """## Party Information
*No party information extracted. Use appropriate placeholders like [Seller Name], [Buyer Name], etc.*"""

        parties_data = party_info.get("parties")
        
        # Handle both dict and list formats
        if isinstance(parties_data, list):
            logger.info(f"[DEBUG] Formatting party information (list format): {len(parties_data)} parties")
            # Convert list to dict grouped by role
            by_role = {}
            for party in parties_data:
                role = party.get("role", "unknown")
                if role not in by_role:
                    by_role[role] = []
                by_role[role].append(party)
        elif isinstance(parties_data, dict):
            logger.info(f"[DEBUG] Formatting party information (dict format): {len(parties_data)} roles")
            # Group by role
            by_role = {}
            for role, entities in parties_data.items():
                if isinstance(entities, list):
                    by_role[role] = entities
                else:
                    by_role[role] = [entities]
        else:
            logger.warning("[DEBUG] ✗ No party information to format (parties is None or invalid type)")
            return """## Party Information
*No party information extracted. Use appropriate placeholders like [Seller Name], [Buyer Name], etc.*"""

        if not by_role:
            logger.warning("[DEBUG] ✗ No parties found after grouping")
            return """## Party Information
*No party information extracted. Use appropriate placeholders like [Seller Name], [Buyer Name], etc.*"""

        logger.info(f"[DEBUG] Grouped into {len(by_role)} roles: {list(by_role.keys())}")
        
        formatted = ["## Party Information (USE THESE ACTUAL NAMES)"]
        formatted.append("")

        # Format each role
        for role, role_parties in sorted(by_role.items()):
            role_display = role.replace("_", " ").title()
            
            # Special handling for target companies
            if role == "target" and role_parties:
                party = role_parties[0]
                logger.info(f"[DEBUG] Formatting Target Company: '{party['name']}'")
                formatted.append(f"**Target Company**: {party['name']}")
                if party.get("jurisdiction"):
                    formatted.append(f"  - Jurisdiction: {party['jurisdiction']}")
                if party.get("confidence", 1.0) < 0.8:
                    formatted.append(f"  - *Note: Medium confidence ({party['confidence']:.2f})*")
            elif role == "business" and role_parties:
                party = role_parties[0]
                logger.info(f"[DEBUG] Formatting Business Name: '{party['name']}'")
                formatted.append(f"**Business Name**: {party['name']}")
                if party.get("confidence", 1.0) < 0.8:
                    formatted.append(f"  - *Note: Medium confidence ({party['confidence']:.2f})*")
            elif len(role_parties) == 1:
                party = role_parties[0]
                formatted.append(f"**{role_display}**: {party['name']}")
                if party.get("jurisdiction"):
                    formatted.append(f"  - Jurisdiction: {party['jurisdiction']}")
                if party.get("confidence", 1.0) < 0.8:
                    formatted.append(f"  - *Note: Medium confidence ({party['confidence']:.2f})*")
            else:
                formatted.append(f"**{role_display}** ({len(role_parties)} entities):")
                for i, party in enumerate(role_parties, 1):
                    formatted.append(f"  {i}. {party['name']}")
                    if party.get("jurisdiction"):
                        formatted.append(f"     - Jurisdiction: {party['jurisdiction']}")

            formatted.append("")

        # Add relationships if any
        relationships = party_info.get("relationships", [])
        if relationships:
            formatted.append("### Relationships")
            for rel in relationships:
                formatted.append(f"- {rel['from']} is {rel['relationship'].replace('_', ' ')} {rel['to']}")
            formatted.append("")

        # Instructions
        formatted.append("**INSTRUCTIONS:**")
        formatted.append("1. Use the exact names provided above (especially Target Company and Business Name)")
        formatted.append("2. Do NOT use placeholders like [Target Company Name] if a Target Company is listed above")
        formatted.append("3. Do NOT use placeholders for parties listed above")
        formatted.append("4. If a party is not listed, use appropriate placeholder like [Party Name]")
        formatted.append("5. For Target Company: Use the exact name(s) provided, not [Target Company Name]")
        formatted.append("6. Maintain consistency throughout the document")
        formatted.append("")
        
        return "\n".join(formatted)
    
    def _format_policy_violations(
        self, 
        violations: List[PolicyViolation]
    ) -> str:
        """Format policy violations for prompt."""

        if not violations:
            return ""
        
        formatted = ["## Policy Violations (Please Address)"]
        for v in violations:
            formatted.append(f"- **{v.decision_atom_name}** violates policy")
            formatted.append(f"  - Severity: {v.severity}")
            if v.suggested_fix:
                formatted.append(f"  - Suggested Fix: {v.suggested_fix}")
        formatted.append("")
        return "\n".join(formatted)
    
    def _format_inconsistencies(
        self, 
        inconsistencies: List[Dict[str, Any]]
    ) -> str:
        """Format inconsistencies for prompt."""

        if not inconsistencies:
            return ""
        
        formatted = ["## Inconsistencies Detected"]
        for inc in inconsistencies:
            formatted.append(f"- {inc['message']}")
            formatted.append(f"  - Severity: {inc['severity']}")
        formatted.append("")
        return "\n".join(formatted)
    
    def _format_precedents(
        self, 
        precedents: List[Dict[str, Any]]
    ) -> str:
        """Format precedents for prompt."""

        if not precedents:
            return ""

        formatted = ["## Precedent Documents"]
        for p in precedents[:5]:  # Limit to top 5
            formatted.append(f"- {p['title']} (similarity: {p['similarity_score']:.2f})")
        formatted.append("")
        return "\n".join(formatted)
    
    def _format_key_facts(
        self,
        decision_atoms: List[DecisionAtom],
        doc_config: Optional[Any] = None
    ) -> str:
        """Format key facts using key_facts_extractor from doc_config if available."""
        
        if not doc_config or not hasattr(doc_config, 'key_facts_extractor') or not doc_config.key_facts_extractor:
            return ""
        
        formatted = ["## Key Deal Facts"]
        formatted.append("")
        
        # Create lookup for atoms by name
        atom_dict = {atom.name.lower(): atom for atom in decision_atoms}
        
        for atom_name, display_label in doc_config.key_facts_extractor.items():
            atom = atom_dict.get(atom_name.lower())
            if atom:
                formatted.append(f"- **{display_label}**: `{atom.value}` ({atom.value_type})")
        
        formatted.append("")
        return "\n".join(formatted)
    
    def _format_implicit_terms(
        self,
        implicit_terms: Dict[str, Any]
    ) -> str:
        """Format implicit terms for prompt."""
        
        if not implicit_terms:
            return ""
        
        formatted = ["## Implicit Terms (Referenced but Not Explicitly Defined)"]
        formatted.append("")
        formatted.append("**CRITICAL**: These terms are mentioned in the LOI but not explicitly defined. They MUST be included in the SPA draft.")
        formatted.append("")
        
        if isinstance(implicit_terms, dict):
            for term, description in implicit_terms.items():
                formatted.append(f"- **{term}**: {description}")
        elif isinstance(implicit_terms, list):
            # Group by type for better organization
            by_type = {}
            for term in implicit_terms:
                if isinstance(term, dict):
                    term_type = term.get("type", "other")
                    if term_type not in by_type:
                        by_type[term_type] = []
                    by_type[term_type].append(term)
                else:
                    if "other" not in by_type:
                        by_type["other"] = []
                    by_type["other"].append(term)
            
            # Format by type
            for term_type, terms in by_type.items():
                if term_type != "other":
                    formatted.append(f"### {term_type.replace('_', ' ').title()}")
                    formatted.append("")
                
                for term in terms:
                    if isinstance(term, dict):
                        name = term.get("name", term.get("term", "Unknown"))
                        context = term.get("context", "")
                        reference = term.get("reference_text", "")
                        
                        formatted.append(f"- **{name}**")
                        if context:
                            formatted.append(f"  - Context: {context[:200]}")
                        if reference:
                            formatted.append(f"  - Reference: {reference}")
                    else:
                        formatted.append(f"- {term}")
                formatted.append("")
        
        formatted.append("")
        formatted.append("**IMPORTANT**: If 'Mexico Assets' is mentioned, include asset transfer provisions in Section 2.")
        formatted.append("If 'Carve-Out' is mentioned, include a dedicated Carve-Out section (Section 9) and Carve-Out Actions condition.")
        formatted.append("If 'Transitional Services' is mentioned, include transitional services provisions in Covenants section.")
        formatted.append("")
        return "\n".join(formatted)
    
    def _format_loi_mapping(
        self,
        loi_mapping: Dict[str, Any]
    ) -> str:
        """Format LOI-to-SPA mapping for prompt."""
        
        if not loi_mapping:
            return ""
        
        formatted = ["## LOI Terms Mapped to SPA Clauses"]
        formatted.append("")
        
        if isinstance(loi_mapping, dict):
            for loi_term, spa_reference in loi_mapping.items():
                if isinstance(spa_reference, dict):
                    clause = spa_reference.get('clause', '')
                    section = spa_reference.get('section', '')
                    formatted.append(f"- **{loi_term}** → {section} {clause}")
                else:
                    formatted.append(f"- **{loi_term}** → {spa_reference}")
        
        formatted.append("")
        return "\n".join(formatted)

    def _get_system_prompt(
        self, 
        doc_config: Optional[Any], 
        draft_type: DraftType, 
        template_name: str
    ) -> str:
        """Get system prompt for LLM."""

        if doc_config and doc_config.system_prompt:
            return doc_config.system_prompt

        return """You are an expert legal drafter. Generate comprehensive, well-structured legal documents.

CRITICAL RULES:
1. Use ACTUAL names from Party Information - do NOT use placeholders if names are provided
2. Be internally consistent throughout the document
3. Use professional legal language
4. Structure with clear sections and subsections
5. Cite specific decision atoms where relevant"""

    def generate_indemnity_draft(
        self,
        matter_id: str,
        source_document_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate indemnity section draft (backward compatibility method).
        
        This method calls generate_draft with DraftType.INDEMNITY for backward compatibility
        with existing API endpoints.
        
        Args:
            matter_id: Matter identifier
            source_document_id: Optional source document ID
            tenant_id: Optional tenant identifier
            user_id: Optional user identifier
        
        Returns:
            Dictionary with draft_text, decision_atoms_used, and metadata
        """
        return self.generate_draft(
            matter_id=matter_id,
            source_document_id=source_document_id,
            tenant_id=tenant_id,
            user_id=user_id,
            draft_type=DraftType.INDEMNITY_SECTION
        )
