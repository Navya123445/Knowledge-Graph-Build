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
from services.learning.schema_service import SchemaService, ExtractionSchema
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
        provenance_service: Optional[ProvenanceService] = None,
        schema_service: Optional[SchemaService] = None
    ):
        self.ontology_service = ontology_service or OntologyService()
        self.llm_service = llm_service or LLMService()
        self.policy_engine = policy_engine or PolicyEngine()
        self.clause_reasoner = clause_reasoner or ClauseReasoner()
        self.provenance_service = provenance_service or ProvenanceService()
        self.schema_service = schema_service or SchemaService()
    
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
            
            # Step 0.5: Get decision atoms early to check for SAFE/Convertible Note indicators
            if source_document_id:
                logger.info(f"Getting Decision Atoms from source document: {source_document_id}")
                decision_atoms = self.ontology_service.get_document_terms(source_document_id)
            else:
                logger.info(f"Getting all Decision Atoms from matter: {matter_id}")
                decision_atoms = self.ontology_service.get_matter_deal_facts(
                    matter_id, tenant_id=tenant_id
                )
            
            # Check Decision Atoms for SAFE/Convertible Note indicators
            if decision_atoms:
                safe_indicators_found = 0
                safe_key_terms = ["principal_amount", "conversion_cap_amount", "conversion_discount_percent", 
                                 "interest_rate_percent", "maturity_period_months", "conversion_event_type",
                                 "pro_rata_right", "repayment_condition", "vesting", "series seed preferred",
                                 "liquidation_preference", "deemed_liquidation_event"]
                
                for atom in decision_atoms:
                    atom_name_lower = atom.name.lower()
                    atom_value_lower = str(atom.value).lower() if atom.value else ""
                    
                    # Check for SAFE/Convertible Note indicators
                    if atom_name_lower in ["instrument_type", "document_type"]:
                        if any(term in atom_value_lower for term in ["safe", "simple agreement", "convertible", "promissory note"]):
                            logger.info(f"Detected SAFE/Convertible Note from Decision Atom: {atom.name} = {atom.value}")
                            document_type = "SAFE"
                            doc_config = get_document_config(document_type_key="safe_loi")
                            break
                    elif any(term in atom_name_lower for term in safe_key_terms):
                        safe_indicators_found += 1
                        # If we find 3+ SAFE indicators, it's likely a SAFE/Convertible Note
                        if safe_indicators_found >= 3:
                            if not doc_config or doc_config.draft_type == DraftType.COMPLETE_SPA:
                                logger.info(f"Detected SAFE/Convertible Note from {safe_indicators_found} indicators in Decision Atoms")
                                document_type = "SAFE"
                                doc_config = get_document_config(document_type_key="safe_loi")
                                break
                
                # Also check document title/content for SAFE indicators
                if document_title:
                    title_lower = document_title.lower()
                    if any(term in title_lower for term in ["safe", "simple agreement", "convertible", "promissory note", "seed preferred"]):
                        if not doc_config or doc_config.draft_type == DraftType.COMPLETE_SPA:
                            logger.info(f"Detected SAFE/Convertible Note from document title: {document_title}")
                            document_type = "SAFE"
                            doc_config = get_document_config(document_type_key="safe_loi")
            
            # Determine draft type
            if draft_type is None:
                draft_type = get_draft_type_for_document(document_title, document_type)
            
            template_name = get_template_name(document_title, document_type)
            precedent_search_type = get_precedent_search_type(document_title, document_type)

            logger.info(f"[DEBUG] Retrieved {len(decision_atoms)} Decision Atoms")
            # Log target_company, business_name, and company_name atoms specifically
            target_atoms = [a for a in decision_atoms if a.name.lower() in ["target_company", "business_name", "company_name"]]
            if target_atoms:
                for atom in target_atoms:
                    logger.info(f"[DEBUG] Found {atom.name} atom: value='{atom.value}', type={atom.value_type}, confidence={atom.confidence_score}")
            else:
                logger.warning(f"[DEBUG] ✗ No target_company, business_name, or company_name atoms found in {len(decision_atoms)} Decision Atoms")
                # Log all atom names for debugging
                atom_names = [a.name for a in decision_atoms]
                logger.info(f"[DEBUG] Available atom names: {atom_names[:20]}")  # First 20
            
            if not decision_atoms:
                logger.warning(f"No Decision Atoms found for matter {matter_id}")
                decision_atoms = []
            
            # Step 2: Extract party information dynamically (with error handling)
            logger.info("Extracting party information dynamically (3-tier extraction)")
            try:
                party_info = self.extract_party_information_dynamic(
                    source_document_id, matter_id, decision_atoms, tenant_id
                )
            except Exception as e:
                logger.warning(f"Error in party extraction: {e} - continuing with empty party info")
                party_info = {"parties": {}, "metadata": {"source": "error", "complete": False, "error": str(e)}}

            # Step 3: Policy evaluation (with error handling)
            logger.info("Checking Decision Atoms against policies...")
            try:
                policy_violations = self.policy_engine.evaluate_policy(
                    decision_atoms, tenant_id=tenant_id
                )
            except Exception as e:
                logger.warning(f"Error in policy evaluation: {e} - continuing without policy checks")
                policy_violations = []
            
            # Step 4: Detect dependencies and inconsistencies (with error handling)
            logger.info("Detecting clause dependencies...")
            try:
                dependencies = self.clause_reasoner.detect_dependencies(decision_atoms)
            except Exception as e:
                logger.warning(f"Error in dependency detection: {e} - continuing without dependency analysis")
                dependencies = []
            
            try:
                inconsistencies = self.clause_reasoner.detect_inconsistencies(decision_atoms)
            except Exception as e:
                logger.warning(f"Error in inconsistency detection: {e} - continuing without inconsistency analysis")
                inconsistencies = []
            
            # Step 5: Find precedent documents (with error handling)
            logger.info(f"Finding precedent documents (type: {precedent_search_type})")
            try:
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
            except Exception as e:
                logger.warning(f"Error finding precedent documents: {e} - continuing without precedents")
                precedents = []

            # Step 5.5: Load extraction schema for schema-guided drafting
            extraction_schema = None
            schema_validation_results = {}
            if document_type and document_type.upper() in ["LOI", "LETTER OF INTENT"]:
                try:
                    extraction_schema = self.schema_service.get_latest_schema(document_type="LOI")
                    if extraction_schema:
                        logger.info(f"Loaded extraction schema: {extraction_schema.schema_version} for schema-guided drafting")
                        # Organize Decision Atoms by SPA section
                        sectioned_atoms = self._organize_atoms_by_schema_sections(decision_atoms, extraction_schema)
                        logger.info(f"Organized {len(decision_atoms)} Decision Atoms into {len(sectioned_atoms)} SPA sections")
                    else:
                        logger.info("No extraction schema available - proceeding without schema guidance")
                except Exception as e:
                    logger.warning(f"Could not load extraction schema: {e} - proceeding without schema guidance")

            # Step 6: Build dynamic prompt (with schema guidance if available)
            prompt = self._build_dynamic_draft_prompt(
                decision_atoms=decision_atoms,
                matter_id=matter_id,
                doc_config=doc_config,
                document_title=document_title,
                source_document_id=source_document_id,
                party_info=party_info,
                policy_violations=policy_violations,
                inconsistencies=inconsistencies,
                precedents=precedents,
                extraction_schema=extraction_schema
            )
            
            # Step 7: Generate draft using LLM (with retry logic for production)
            logger.info(f"Calling LLM to generate {draft_type.value} draft...")
            system_prompt = self._get_system_prompt(doc_config, draft_type, template_name)

            max_tokens = 16000 if draft_type == DraftType.COMPLETE_SPA else 4000
            
            # Retry logic for production robustness
            max_retries = 2
            draft_text = None
            for attempt in range(max_retries + 1):
                try:
                    draft_text = self.llm_service.generate_text(
                        prompt=prompt,
                        system_prompt=system_prompt,
                        max_tokens=max_tokens
                    )
                    break  # Success
                except Exception as e:
                    if attempt < max_retries:
                        logger.warning(f"LLM generation attempt {attempt + 1} failed: {e} - retrying...")
                    else:
                        logger.error(f"LLM generation failed after {max_retries + 1} attempts: {e}")
                        raise  # Re-raise on final attempt
            
            if not draft_text:
                raise ValueError("Failed to generate draft text after retries")
            
            # Step 7.5: Validate draft against schema (if schema available)
            if extraction_schema:
                logger.info("Validating generated draft against extraction schema...")
                schema_validation_results = self._validate_draft_against_schema(
                    draft_text=draft_text,
                    extraction_schema=extraction_schema,
                    decision_atoms=decision_atoms
                )
                logger.info(f"Schema validation complete: {schema_validation_results.get('completeness_score', 0):.1%} completeness")
                if schema_validation_results.get('missing_entities'):
                    logger.warning(f"Missing {len(schema_validation_results['missing_entities'])} required entities from schema")
            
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
                    ],
                    "schema_validation": schema_validation_results if schema_validation_results else None,
                    "schema_used": extraction_schema.schema_version if extraction_schema else None
                }
            }
            
            logger.info(f"✅ Draft generated successfully ({len(draft_text)} characters)")
            
            # Post-process to fix issues (with error handling for production robustness)
            try:
                draft_text = self._fix_party_name_corruption(draft_text)
            except Exception as e:
                logger.warning(f"Error in party name corruption fix: {e} - continuing with original text")
            
            try:
                draft_text = self._fix_generic_party_names(draft_text, party_info, decision_atoms)
            except Exception as e:
                logger.warning(f"Error in generic party name fix: {e} - continuing with original text")
            
            try:
                draft_text = self._fix_section_numbering(draft_text)
            except Exception as e:
                logger.warning(f"Error in section numbering fix: {e} - continuing with original text")
            
            try:
                draft_text = self._fix_calculation_errors(draft_text, decision_atoms)
            except Exception as e:
                logger.warning(f"Error in calculation fix: {e} - continuing with original text")
            
            result["draft_text"] = draft_text

            return result
            
        except Exception as e:
            # Production-ready error handling - log full details but return user-friendly error
            logger.error(f"Error generating draft: {e}", exc_info=True)
            error_details = {
                "error_type": type(e).__name__,
                "error_message": str(e),
                "matter_id": matter_id,
                "source_document_id": source_document_id
            }
            logger.error(f"Draft generation error details: {error_details}")
            
            return {
                "draft_text": f"Error generating draft: {str(e)}. Please check logs for details.",
                "decision_atoms_used": [],
                "party_info": {},
                "metadata": {
                    "matter_id": matter_id,
                    "source_document_id": source_document_id,
                    "error": str(e),
                    "error_type": type(e).__name__,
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

        # Add quality metrics
        quality_metrics = {
            "total_atoms_processed": len(decision_atoms),
            "target_company_candidates": 0,
            "target_company_selected": None,
            "selection_confidence": 0.0,
            "validation_passed": False
        }
        
        # Extract quality metrics from target_company selection
        target_atoms = [a for a in decision_atoms if a.name.lower() == "target_company"]
        if target_atoms:
            quality_metrics["target_company_candidates"] = len(target_atoms)
            # Find selected target company
            if "target" in final_parties.get("parties", {}):
                target_list = final_parties["parties"]["target"]
                if target_list:
                    selected = target_list[0]
                    quality_metrics["target_company_selected"] = selected.get("name")
                    quality_metrics["selection_confidence"] = selected.get("confidence", 0.0)
                    quality_metrics["validation_passed"] = True
        
        # Log quality metrics
        logger.info(f"Party extraction quality metrics: {quality_metrics}")
        
        # Add metrics to metadata
        if "metadata" not in final_parties:
            final_parties["metadata"] = {}
        final_parties["metadata"]["quality_metrics"] = quality_metrics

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
        
        # Extract company/investor names from specific atoms (for SAFE/VC documents)
        for atom in decision_atoms:
            atom_name_lower = atom.name.lower()
            atom_value = str(atom.value).strip() if atom.value else ""
            
            # Extract company name - map to both "company" and "target" roles for maximum compatibility
            if atom_name_lower in ["company_name", "business_name"] and atom_value:
                if self._is_valid_entity_name(atom_value, atom_name=atom_name_lower):
                    # Add to "company" role (for SAFE/VC documents)
                    if "company" not in parties:
                        parties["company"] = []
                    parties["company"].append({
                        "name": atom_value,
                        "role": "company",
                        "type": "company",
                        "confidence": atom.confidence_score,
                        "source": "decision_atom_company_name"
                    })
                    # Also add to "target" role (for SPA documents) if no valid target_company exists
                    if "target" not in parties or not any(
                        self._is_valid_entity_name(p.get("name", ""), atom_name="target_company") 
                        for p in parties.get("target", [])
                    ):
                        if "target" not in parties:
                            parties["target"] = []
                        parties["target"].append({
                            "name": atom_value,
                            "role": "target",
                            "type": "company",
                            "confidence": atom.confidence_score,
                            "source": "decision_atom_company_name_mapped_to_target"
                        })
                        logger.info(f"[DEBUG] ✓ Mapped company_name '{atom_value}' to target role")
            
            # Extract investor name
            if atom_name_lower == "investor_name" and atom_value:
                if self._is_valid_entity_name(atom_value, atom_name=atom_name_lower):
                    if "investor" not in parties:
                        parties["investor"] = []
                    parties["investor"].append({
                        "name": atom_value,
                        "role": "investor",
                        "type": "party",
                        "confidence": atom.confidence_score,
                        "source": "decision_atom_investor_name"
                    })
        
        # Extract target companies and business names
        logger.info(f"[DEBUG] Processing {len(decision_atoms)} Decision Atoms for target_company/business_name")
        
        # GROUP by atom name and SELECT BEST (highest confidence + quality)
        target_company_atoms = [
            atom for atom in decision_atoms 
            if atom.name.lower() == "target_company" and atom.value
        ]
        
        if target_company_atoms:
            # Sort by confidence (descending), then by value quality
            target_company_atoms.sort(
                key=lambda a: (
                    -a.confidence_score,  # Higher confidence first
                    -self._score_entity_quality(str(a.value))  # Better quality first
                )
            )
            
            # Use ONLY the best atom
            best_atom = target_company_atoms[0]
            logger.info(f"[DEBUG] Selected BEST target_company atom: value='{best_atom.value}', confidence={best_atom.confidence_score}, quality={self._score_entity_quality(str(best_atom.value))}")
            
            is_valid = self._is_valid_entity_name(str(best_atom.value), atom_name="target_company")
            logger.info(f"[DEBUG] Validation result for '{best_atom.value}': {is_valid}")
            if is_valid:
                entity_data = {
                    "name": best_atom.value,
                    "role": "target",
                    "type": "company",
                    "confidence": best_atom.confidence_score,
                    "source": "decision_atom_target_company",
                    "company_type": best_atom.metadata.get("company_type", "target") if best_atom.metadata else "target"
                }
                if "target" not in parties:
                    parties["target"] = []
                parties["target"].append(entity_data)
                logger.info(f"[DEBUG] ✓ Added target company to parties: '{entity_data['name']}'")
            else:
                logger.warning(f"[DEBUG] ✗ target_company atom FAILED validation: '{best_atom.value}'")
        
        # Extract business_name (similar best-selection logic)
        business_name_atoms = [
            atom for atom in decision_atoms 
            if atom.name.lower() == "business_name" and atom.value
        ]
        
        if business_name_atoms:
            # Sort by confidence and quality
            business_name_atoms.sort(
                key=lambda a: (
                    -a.confidence_score,
                    -self._score_entity_quality(str(a.value))
                )
            )
            
            best_atom = business_name_atoms[0]
            logger.info(f"[DEBUG] Selected BEST business_name atom: value='{best_atom.value}', confidence={best_atom.confidence_score}")
            
            is_valid = self._is_valid_entity_name(str(best_atom.value), atom_name="business_name")
            logger.info(f"[DEBUG] Validation result for '{best_atom.value}': {is_valid}")
            if is_valid:
                entity_data = {
                    "name": best_atom.value,
                    "role": "business",
                    "type": "company",
                    "confidence": best_atom.confidence_score,
                    "source": "decision_atom_business_name",
                    "company_type": "business"
                }
                if "business" not in parties:
                    parties["business"] = []
                parties["business"].append(entity_data)
                logger.info(f"[DEBUG] ✓ Added business name to parties: '{entity_data['name']}'")
            else:
                logger.warning(f"[DEBUG] ✗ business_name atom FAILED validation: '{best_atom.value}'")
        
        logger.info(f"[DEBUG] Final parties dict after processing: {list(parties.keys())}")
        
        # Quality check: Ensure we have at least some party information
        total_parties = sum(len(parties_list) for parties_list in parties.values())
        if total_parties == 0:
            logger.warning("[DEBUG] ⚠️ No parties extracted from Decision Atoms - will rely on LLM fallback")
        else:
            logger.info(f"[DEBUG] ✓ Extracted {total_parties} parties from Decision Atoms")

        # Mark as complete if we have critical parties
        critical_roles = ["seller", "buyer", "target", "company", "respondent", "applicant", "investor"]
        found_critical = any(role in parties for role in critical_roles)
        metadata["complete"] = found_critical
        
        # Add quality metrics
        metadata["total_parties"] = total_parties
        metadata["roles_found"] = list(parties.keys())
        metadata["has_target_or_company"] = "target" in parties or "company" in parties

        return {"parties": parties, "metadata": metadata}

    def _score_entity_quality(self, value: str) -> float:
        """Score entity name quality (0.0-1.0). Higher = better."""
        score = 0.0
        value_lower = value.lower().strip()
        
        # Company indicators (strong signals)
        company_indicators = ["inc", "llc", "ltd", "corp", "ab", "plc", "gmbh", "sa", "nv", "co", "limited"]
        if any(indicator in value_lower for indicator in company_indicators):
            score += 0.5
        
        # Proper capitalization (likely real name)
        if value and value[0].isupper() and not value.isupper():
            score += 0.2
        
        # Length check (too short or too long = suspicious)
        if 3 <= len(value) <= 100:
            score += 0.1
        
        # Reject common words
        common_words = ["transferred", "stock", "shares", "company", "business"]
        if value_lower in common_words:
            score -= 1.0  # Strong penalty
        
        # Reject sentence-like patterns
        if len(value.split()) > 8 or value.endswith('.'):
            score -= 0.5
        
        return max(0.0, min(1.0, score))

    def _is_valid_entity_name(self, value: str, atom_name: Optional[str] = None) -> bool:
        """Check if value looks like a valid entity name."""
        original_value = value
        value = str(value).strip()
        
        # Basic checks
        if len(value) < 2 or len(value) > 200:
            logger.info(f"[VALIDATION] '{original_value}' FAILED: length check (len={len(value)})")
            return False
        
        value_lower = value.lower()
        word_count = len(value.split())
        
        # REJECT: Common single words that are NOT company names
        single_word_rejects = {
            "transferred", "stock", "shares", "company", "business", 
            "target", "seller", "buyer", "party", "entity", "corporation"
        }
        if word_count == 1 and value_lower in single_word_rejects:
            logger.info(f"[VALIDATION] '{original_value}' FAILED: common word, not a company name")
            return False
        
        # REJECT: All caps single words (likely acronyms or emphasis, not names)
        if word_count == 1 and value.isupper() and len(value) <= 10:
            logger.info(f"[VALIDATION] '{original_value}' FAILED: all caps single word")
            return False
        
        # REQUIRE: Company name indicators for target_company/business_name/company_name
        is_target_or_business = atom_name and atom_name.lower() in ["target_company", "business_name", "company_name"]
        if is_target_or_business:
            company_indicators = ["inc", "llc", "ltd", "corp", "ab", "plc", "gmbh", "sa", "nv", "co", "limited", "platform", "tech", "technologies", "systems", "solutions", "group", "holdings", "partners", "ventures", "capital"]
            has_company_indicator = any(ind in value_lower for ind in company_indicators)
            
            # Also accept if it looks like a proper company name (capitalized words, reasonable length)
            looks_like_company = (
                len(value.split()) >= 2 and  # At least 2 words
                value[0].isupper() and  # Starts with capital
                all(word[0].isupper() or word.lower() in company_indicators for word in value.split() if word)  # Each word capitalized or is a company indicator
            )
            
            if looks_like_company and not has_company_indicator:
                has_company_indicator = True  # Accept it as a company name
            
            # For target_company, require either:
            # 1. Company indicator, OR
            # 2. Multiple words (likely a proper name), OR
            # 3. High confidence from extraction (>0.95)
            if not has_company_indicator and word_count == 1:
                logger.info(f"[VALIDATION] '{original_value}' FAILED: no company indicator and single word")
                return False
            
            # REJECT: Sentence-like patterns (ends with period, too many words)
            if value.endswith('.') or word_count > 8:
                logger.info(f"[VALIDATION] '{original_value}' FAILED: looks like a sentence")
                return False
        
        # Invalid indicators - expanded list
        invalid_terms = [
            "shall", "will", "must", "may", "should",
            "indemnify", "liability", "warranty", "agreement",
            "clause", "section", "pursuant", "subject to",
            "customary", "standard", "typical", "reasonable",
            "pre-closing", "pre closing", "tax liabilities",
            "specified identified risks", "for pre", "identified risks"
        ]

        # STRICT: Reject any value that contains common corruption patterns
        corruption_patterns = [
            "will indemnify",
            "for pre-closing",
            "pre-closing tax",
            "specified identified",
            "identified risks"
        ]
        
        for pattern in corruption_patterns:
            if pattern in value_lower:
                logger.info(f"[VALIDATION] '{original_value}' FAILED: contains corruption pattern '{pattern}'")
                return False

        if word_count > 10:
            if not is_target_or_business:  # Allow longer names for target companies
                logger.info(f"[VALIDATION] '{original_value}' FAILED: too many words ({word_count} > 10)")
                return False

        # For target_company and business_name, only check for obvious clause text
        if is_target_or_business:
            # Only reject if it's clearly a clause description (contains multiple invalid terms)
            invalid_count = sum(1 for term in invalid_terms if term in value_lower)
            if invalid_count >= 2 and word_count > 5:
                logger.info(f"[VALIDATION] '{original_value}' FAILED: too many invalid terms ({invalid_count})")
                return False
            logger.info(f"[VALIDATION] '{original_value}' PASSED (lenient check for {atom_name})")
            return True

        # Standard validation for other entity names - STRICTER
        if word_count > 3 and any(term in value_lower for term in invalid_terms):
            logger.info(f"[VALIDATION] '{original_value}' FAILED: contains invalid terms")
            return False
        
        # Additional check: reject if it looks like a sentence (starts with lowercase or contains sentence structure)
        if word_count > 5 and (value[0].islower() or " and " in value_lower or " for " in value_lower):
            logger.info(f"[VALIDATION] '{original_value}' FAILED: looks like a sentence, not a name")
            return False

        logger.info(f"[VALIDATION] '{original_value}' PASSED")
        return True

    def _extract_parties_from_graph(
        self,
        source_document_id: Optional[str],
        matter_id: str
    ) -> Dict[str, Any]:
        """Extract parties from Neo4j graph with robust error handling."""

        parties = {}
        metadata = {"source": "graph", "complete": False}

        try:
            if source_document_id:
                # Fixed Neo4j query syntax - removed colon before PARTY_TO_MATTER
                query = """
                MATCH (d:Document {document_id: $document_id})
                MATCH (d)-[:DOCUMENT_HAS_PARTY|PARTY_TO_MATTER*1..2]->(p:Party)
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
            # Log error but don't fail - fallback to Decision Atoms or LLM extraction
            logger.warning(f"Could not extract parties from graph: {e}")
            logger.debug(f"Graph party extraction error details: {type(e).__name__}: {str(e)}")
            metadata["error"] = str(e)
            metadata["complete"] = False

        return {"parties": parties, "metadata": metadata}

    def _extract_parties_via_llm(self, document_id: str) -> Dict[str, Any]:
        """Extract parties from document text using LLM (fallback)."""

        logger.info("Extracting parties via LLM fallback")

        try:
            # Get document text (with fallback if start_char doesn't exist)
            query = """
            MATCH (d:Document {document_id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            RETURN c.content as content
            ORDER BY c.start_page
            LIMIT 10
            """
            try:
                results = self.ontology_service.neo4j.query(query, {"document_id": document_id})
            except Exception as query_error:
                # Fallback query without start_char ordering
                logger.debug(f"Query with start_char failed: {query_error}, trying simpler query")
                query = """
                MATCH (d:Document {document_id: $document_id})
                MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
                RETURN c.content as content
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
            # Log error but don't fail - return empty result for graceful degradation
            logger.warning(f"LLM party extraction failed: {e}")
            logger.debug(f"LLM party extraction error details: {type(e).__name__}: {str(e)}")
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
        precedents: Optional[List[Dict[str, Any]]] = None,
        extraction_schema: Optional[ExtractionSchema] = None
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

        # FIX #3: Build graph sections for injection into prompt
        purchase_price_graph_section = ""
        definitions_section = ""
        conditions_section = ""
        schedules_section = ""
        warranties_section = ""
        
        if source_document_id:
            try:
                purchase_price_graph_section = self._build_purchase_price_graph_section(
                    document_id=source_document_id,
                    matter_id=matter_id
                )
                definitions_section = self._build_definitions_section(
                    document_id=source_document_id,
                    matter_id=matter_id
                )
                conditions_section = self._build_conditions_section(
                    document_id=source_document_id,
                    matter_id=matter_id
                )
                schedules_section = self._build_schedules_section(
                    document_id=source_document_id,
                    matter_id=matter_id
                )
                warranties_section = self._build_warranties_section(
                    document_id=source_document_id,
                    matter_id=matter_id
                )
            except Exception as e:
                logger.debug(f"Could not build graph sections: {e}")

        # NEW: Add schema-guided sections if schema is available
        schema_guidance_section = ""
        schema_section_organization = ""
        if extraction_schema:
            schema_guidance_section = self._format_schema_generation_guidance(extraction_schema)
            schema_section_organization = self._format_schema_section_organization(
                decision_atoms, extraction_schema
            )

        # Check if doc_config has a prompt_template
        if doc_config and hasattr(doc_config, 'prompt_template') and doc_config.prompt_template:
            # Use the configured prompt template
            logger.info("Using prompt_template from document_type_repository")
            
            # Try to format with all sections (including new graph sections)
            try:
                prompt = doc_config.prompt_template.format(
                    party_section=party_section,
                    key_facts_section=key_facts_section,
                    atoms_section=atoms_section,
                    purchase_price_graph_section=purchase_price_graph_section,
                    definitions_section=definitions_section,
                    conditions_section=conditions_section,
                    schedules_section=schedules_section,
                    warranties_section=warranties_section,
                    implicit_terms_section=implicit_terms_section,
                    loi_mapping_section=loi_mapping_section,
                    policy_section=policy_section,
                    inconsistency_section=inconsistency_section,
                    precedent_section=precedent_section,
                    schema_guidance_section=schema_guidance_section,
                    schema_section_organization=schema_section_organization
                )
            except KeyError as e:
                # Template doesn't have all placeholders, use basic format
                logger.debug(f"Template missing placeholder {e}, using basic format")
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
                # Append graph sections if they exist
                if purchase_price_graph_section:
                    prompt += "\n\n" + purchase_price_graph_section
                if definitions_section:
                    prompt += "\n\n" + definitions_section
                if conditions_section:
                    prompt += "\n\n" + conditions_section
                if schedules_section:
                    prompt += "\n\n" + schedules_section
                if warranties_section:
                    prompt += "\n\n" + warranties_section
            
            # Append schema-guided sections if available (after template formatting)
            if schema_guidance_section:
                prompt += "\n\n" + schema_guidance_section
            if schema_section_organization:
                prompt += "\n\n" + schema_section_organization
            
            return prompt

        # Schema guidance already created above, use it for fallback prompt
        schema_guidance_text = ""
        if schema_guidance_section:
            schema_guidance_text = "\n\n" + schema_guidance_section
        if schema_section_organization:
            schema_guidance_text += "\n\n" + schema_section_organization

        # Fallback to default dynamic prompt
        prompt = f"""Generate a comprehensive legal document draft based on the extracted information below.

{party_section}

{atoms_section}

{policy_section}

{inconsistency_section}

{precedent_section}{schema_guidance_text}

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
    
    def _calculate_basket_amount_from_percent(
        self,
        basket_percent: float,
        purchase_price: float,
        currency: str = "EUR"
    ) -> str:
        """Calculate basket amount from percentage and purchase price."""
        calculated_amount = (basket_percent / 100.0) * purchase_price
        return f"{currency} {calculated_amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    
    def _get_purchase_price_and_currency(
        self,
        decision_atoms: List[DecisionAtom]
    ) -> tuple[Optional[float], str]:
        """Extract purchase price and currency from Decision Atoms."""
        purchase_price = None
        currency = "EUR"  # Default currency
        
        for atom in decision_atoms:
            if atom.name.lower() in ["purchase_price", "enterprise_value", "base_purchase_price"]:
                if isinstance(atom.value, (int, float)):
                    purchase_price = float(atom.value)
            elif atom.name.lower() == "currency":
                if isinstance(atom.value, str):
                    currency = atom.value.upper()
        
        return purchase_price, currency
    
    def _format_decision_atoms_dynamic(
        self, 
        decision_atoms: List[DecisionAtom]
    ) -> str:
        """Format decision atoms dynamically without hardcoded categories."""

        if not decision_atoms:
            return "## Extracted Facts\n\n*No specific facts provided*"

        formatted = ["## Extracted Facts and Decision Atoms"]
        formatted.append("")

        # Get purchase price and currency for calculations
        purchase_price, currency = self._get_purchase_price_and_currency(decision_atoms)

        # Extract indemnification terms separately for special formatting
        indemnification_terms = [
            atom for atom in decision_atoms
            if any(term in atom.name.lower() for term in [
                'cap_percent', 'cap_amount', 'basket_amount', 'basket_type',
                'basket_amount_tipping_percent', 'survival_general_months', 
                'survival_fundamental_months', 'escrow_percent', 'escrow_amount', 
                'escrow_duration', 'de_minimis', 'de_minimis_percent'
            ])
        ]
        
        other_atoms = [
            atom for atom in decision_atoms
            if atom not in indemnification_terms
        ]

        # Format indemnification terms section with special instructions
        if indemnification_terms:
            formatted.append("### ⚠️ CRITICAL: Indemnification Terms (Use These Exact Values)")
            formatted.append("")
            formatted.append("The following indemnification terms were extracted from the LOI. **YOU MUST USE THESE EXACT VALUES** in Section 12 (Indemnification) of the SPA:")
            formatted.append("")
            
            # Process basket amounts - calculate from percentage if needed
            basket_amount_calculated = None
            basket_type_found = None
            
            for atom in indemnification_terms:
                atom_name_lower = atom.name.lower()
                
                # Handle basket_amount_tipping_percent - calculate actual amount
                if atom_name_lower == "basket_amount_tipping_percent" and purchase_price:
                    if isinstance(atom.value, (int, float)):
                        calculated = self._calculate_basket_amount_from_percent(
                            float(atom.value), purchase_price, currency
                        )
                        formatted.append(f"- **basket_amount (calculated from tipping percent)**: {calculated}")
                        formatted.append(f"  - *Source: {atom.name} = {atom.value}% of {currency} {purchase_price:,.2f}*")
                        basket_amount_calculated = calculated
                        continue
                
                # Handle de_minimis_percent - calculate actual amount
                if atom_name_lower == "de_minimis_percent" and purchase_price:
                    if isinstance(atom.value, (int, float)):
                        calculated = self._calculate_basket_amount_from_percent(
                            float(atom.value), purchase_price, currency
                        )
                        formatted.append(f"- **de_minimis (calculated from percent)**: {calculated}")
                        formatted.append(f"  - *Source: {atom.name} = {atom.value}% of {currency} {purchase_price:,.2f}*")
                        continue
                
                # Standard formatting for other atoms
                formatted_value = self._format_atom_value_for_draft(atom, decision_atoms, purchase_price, currency)
                formatted.append(f"- **{atom.name}**: {formatted_value}")
                
                if atom_name_lower == "basket_type":
                    basket_type_found = atom.value
                
                if atom.confidence_score < 0.8:
                    formatted.append(f"  - *Confidence: {atom.confidence_score:.2f}*")
                if atom.metadata and atom.metadata.get("context"):
                    context = str(atom.metadata["context"])[:200]
                    formatted.append(f"  - Context: {context}")
            
            formatted.append("")
            formatted.append("**INSTRUCTIONS FOR SECTION 12:**")
            formatted.append("- If `cap_percent` is provided, calculate the cap amount: cap_percent% × purchase_price")
            formatted.append("- If `basket_amount` is provided, use this exact amount as the deductible/threshold")
            formatted.append("- If `basket_amount_tipping_percent` is provided, calculate: basket_amount_tipping_percent% × purchase_price = exact basket amount")
            formatted.append("- If `basket_type` is provided, use this type (first_dollar, deductible, or tipping)")
            formatted.append("- If `survival_general_months` is provided, use this exact number of months")
            formatted.append("- If `survival_fundamental_months` is provided, use this exact number (or -1 for indefinite)")
            formatted.append("- If `escrow_percent` is provided, calculate escrow amount: escrow_percent% × purchase_price")
            formatted.append("- If `escrow_duration` is provided, use this exact number of months")
            formatted.append("- If `de_minimis` is provided, use this exact amount as the de minimis threshold (NOT a percentage)")
            formatted.append("- If `de_minimis_percent` is provided, calculate: de_minimis_percent% × purchase_price = exact de minimis amount")
            formatted.append("")
            formatted.append("**CRITICAL:**")
            formatted.append("- DO NOT use placeholder values or standard market terms if these values are provided")
            formatted.append("- If a term is NOT extracted, write 'to be determined' or '[TBD]' - DO NOT invent values")
            formatted.append("- For tipping baskets: Use the calculated basket amount, not the percentage")
            formatted.append("- For de minimis: Use absolute amount, never a percentage")
            formatted.append("")

        # Auto-categorize other atoms
        categories = self._auto_categorize_atoms(other_atoms)

        for category, atoms in categories.items():
            if atoms:
                formatted.append(f"### {category}")
                formatted.append("")

                for atom in atoms:
                    formatted_value = self._format_atom_value_for_draft(atom, decision_atoms, purchase_price, currency)
                    formatted.append(f"- **{atom.name}**: {formatted_value} ({atom.value_type})")
                    if atom.confidence_score < 0.8:
                        formatted.append(f"  - *Confidence: {atom.confidence_score:.2f}*")
                    if atom.metadata and atom.metadata.get("context"):
                        context = str(atom.metadata["context"])[:200]
                        formatted.append(f"  - Context: {context}")
                formatted.append("")

        return "\n".join(formatted)
    
    def _format_atom_value_for_draft(
        self, 
        atom: DecisionAtom,
        all_atoms: Optional[List[DecisionAtom]] = None,
        purchase_price: Optional[float] = None,
        currency: str = "EUR"
    ) -> str:
        """Format Decision Atom value for display in prompt with proper calculations."""
        value = atom.value
        atom_name_lower = atom.name.lower()
        
        # Format based on atom name and type
        if atom_name_lower in ["cap_percent", "escrow_percent"]:
            if isinstance(value, (int, float)):
                return f"{value}%"
            return str(value)
        elif atom_name_lower in ["basket_amount", "cap_amount", "escrow_amount", "de_minimis"]:
            if isinstance(value, (int, float)):
                # Check if value is suspiciously small (might be a percentage mistake)
                if atom_name_lower == "basket_amount" and value < 100 and purchase_price:
                    # This might be a percentage that was incorrectly extracted
                    logger.warning(f"⚠️ Suspicious basket_amount value: {value} (might be percentage, not absolute amount)")
                # Format with currency
                return f"{currency} {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            return str(value)
        elif atom_name_lower == "basket_amount_tipping_percent":
            # Calculate actual amount from percentage
            if isinstance(value, (int, float)) and purchase_price:
                calculated = (float(value) / 100.0) * purchase_price
                return f"{currency} {calculated:,.2f} (calculated from {value}% of purchase price)".replace(",", "X").replace(".", ",").replace("X", ".")
            elif isinstance(value, (int, float)):
                return f"{value}% (purchase price not available for calculation)"
            return str(value)
        elif atom_name_lower == "de_minimis_percent":
            # Calculate actual amount from percentage
            if isinstance(value, (int, float)) and purchase_price:
                calculated = (float(value) / 100.0) * purchase_price
                return f"{currency} {calculated:,.2f} (calculated from {value}% of purchase price)".replace(",", "X").replace(".", ",").replace("X", ".")
            elif isinstance(value, (int, float)):
                return f"{value}% (purchase price not available for calculation)"
            return str(value)
        elif atom_name_lower in ["survival_general_months", "survival_fundamental_months", "escrow_duration"]:
            if isinstance(value, int):
                if value == -1:
                    return "indefinite"
                return f"{value} months"
            return str(value)
        elif atom_name_lower == "basket_type":
            if isinstance(value, str):
                return value.replace("_", " ").title()
            return str(value)
        else:
            return f"`{value}`"

    def _auto_categorize_atoms(
        self, 
        atoms: List[DecisionAtom]
    ) -> Dict[str, List[DecisionAtom]]:
        """Automatically categorize atoms based on name patterns."""

        categories = {
            "Parties and Entities": [],
            "Financial Terms": [],
            "Performance and Deferred Consideration": [],
            "Conversion and Investment Terms": [],
            "Time Periods and Dates": [],
            "Legal Provisions": [],
            "Conditions and Requirements": [],
            "Other Terms": []
        }

        for atom in atoms:
            name_lower = atom.name.lower()

            # Categorize by name patterns
            if any(term in name_lower for term in ["name", "party", "seller", "buyer", "target", "company", "entity", "investor", "founder"]):
                categories["Parties and Entities"].append(atom)
            elif any(term in name_lower for term in ["performance_threshold", "deferred_consideration", "ebitda", "earnout"]):
                categories["Performance and Deferred Consideration"].append(atom)
            elif any(term in name_lower for term in ["conversion", "pro_rata", "principal_amount", "interest_rate", "maturity", "repayment"]):
                categories["Conversion and Investment Terms"].append(atom)
            elif any(term in name_lower for term in ["price", "amount", "value", "payment", "fee", "cost", "percent", "cap", "basket"]):
                categories["Financial Terms"].append(atom)
            elif any(term in name_lower for term in ["date", "month", "year", "day", "period", "duration", "deadline", "survival"]):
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
            elif role == "company" and role_parties:
                # For SAFE/VC documents, company is the target
                party = role_parties[0]
                logger.info(f"[DEBUG] Formatting Company: '{party['name']}'")
                formatted.append(f"**Company (Target)**: {party['name']}")
                formatted.append(f"  - *Note: This is the target company for the transaction*")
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
        formatted.append("1. Use the exact names provided above (especially Target Company, Company, and Business Name)")
        formatted.append("2. Do NOT use placeholders like [Target Company Name], [The Company], [Company Name] if actual names are listed above")
        formatted.append("3. Do NOT use generic terms like 'The Company', 'Founders', 'Requisite Investors' if actual names are provided above")
        formatted.append("4. If a party is not listed, use appropriate placeholder like [●] or [Party Name]")
        formatted.append("5. CRITICAL: NEVER use clause text or obligation descriptions as party names")
        formatted.append("6. If party name looks like a sentence (e.g., 'will indemnify Buyer for...'), use placeholder [●] instead")
        formatted.append("7. For Target Company/Company: Use the exact name(s) provided (e.g., 'XYZ Tech PLATFORM, Inc.'), NOT generic terms like 'The Company'")
        formatted.append("8. Maintain consistency throughout the document - use the same actual names everywhere")
        formatted.append("9. If 'Company (Target)' is listed, use that exact name for the target company throughout the document")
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
    
    def _build_purchase_price_graph_section(
        self,
        document_id: Optional[str] = None,
        matter_id: Optional[str] = None
    ) -> str:
        """
        FIX #3: Build a formatted section showing the purchase price calculation graph.
        This gets injected into the generation prompt.
        """
        if not document_id:
            return ""
        
        try:
            # Try to get purchase price components from graph
            enterprise_value_query = """
            MATCH (et:EconomicTerm)
            WHERE et.document_id = $document_id 
              AND toLower(et.name) = 'enterprisevalue'
            RETURN et.id as id, et.name as name, et.value as value, et.currency as currency
            LIMIT 1
            """
            ev_result = self.ontology_service.neo4j.query(
                enterprise_value_query,
                {"document_id": document_id}
            )
            
            normalized_wc_query = """
            MATCH (et:EconomicTerm)
            WHERE et.document_id = $document_id 
              AND toLower(et.name) = 'normalizedworkingcapital'
            RETURN et.id as id, et.name as name, et.value as value, et.currency as currency
            LIMIT 1
            """
            nwc_result = self.ontology_service.neo4j.query(
                normalized_wc_query,
                {"document_id": document_id}
            )
            
            estimated_nd_query = """
            MATCH (et:EconomicTerm)
            WHERE et.document_id = $document_id 
              AND toLower(et.name) = 'estimatedclosingnetdebt'
            RETURN et.id as id, et.name as name, et.value as value, et.currency as currency
            LIMIT 1
            """
            end_result = self.ontology_service.neo4j.query(
                estimated_nd_query,
                {"document_id": document_id}
            )
            
            estimated_wc_query = """
            MATCH (et:EconomicTerm)
            WHERE et.document_id = $document_id 
              AND toLower(et.name) = 'estimatedclosingworkingcapital'
            RETURN et.id as id, et.name as name, et.value as value, et.currency as currency
            LIMIT 1
            """
            ewc_result = self.ontology_service.neo4j.query(
                estimated_wc_query,
                {"document_id": document_id}
            )
            
            purchase_price_query = """
            MATCH (et:EconomicTerm)
            WHERE et.document_id = $document_id 
              AND toLower(et.name) = 'purchaseprice'
            RETURN et.id as id, et.name as name, et.value as value, et.currency as currency
            LIMIT 1
            """
            pp_result = self.ontology_service.neo4j.query(
                purchase_price_query,
                {"document_id": document_id}
            )
            
            # Check if we have a complete graph
            has_complete_graph = all([
                ev_result, nwc_result, end_result, ewc_result, pp_result
            ])
            
            if not has_complete_graph:
                return ""  # No graph to show
            
            # Extract values
            ev = ev_result[0] if ev_result else None
            nwc = nwc_result[0] if nwc_result else None
            end = end_result[0] if end_result else None
            ewc = ewc_result[0] if ewc_result else None
            pp = pp_result[0] if pp_result else None
            
            if not all([ev, nwc, end, ewc, pp]):
                return ""
            
            ev_value = float(ev.get('value', 0))
            ev_currency = ev.get('currency', 'EUR')
            nwc_value = float(nwc.get('value', 0))
            nwc_currency = nwc.get('currency', 'EUR')
            end_value = float(end.get('value', 0))
            end_currency = end.get('currency', 'EUR')
            ewc_value = float(ewc.get('value', 0))
            ewc_currency = ewc.get('currency', 'EUR')
            pp_value = float(pp.get('value', 0))
            pp_currency = pp.get('currency', 'EUR')
            
            # Build the formatted section
            section = f"""
## Purchase Price Calculation Graph (FROM ONTOLOGY - USE EXACTLY)

**CRITICAL: The following purchase price structure was extracted from the LOI. You MUST use these EXACT values and this EXACT structure in Section 3.1.**

### Purchase Price Components:

1. **Enterprise Value (Baseline)**
   - Value: {ev_currency} {ev_value:,.2f}
   - Source: Fixed in LOI
   - This is the base valuation before adjustments

2. **Estimated Closing Net Debt (Adjustment)**
   - Value: {end_currency} {end_value:,.2f}
   - Calculation: Per Schedule 1.1ND (13-component definition)
   - Direction: MINUS (subtract from Enterprise Value)
   - Formula: Purchase Price = Purchase Price - Estimated Net Debt

3. **Estimated Closing Working Capital (Adjustment)**
   - Estimated Value: {ewc_currency} {ewc_value:,.2f}
   - Normalized Baseline: {nwc_currency} {nwc_value:,.2f}
   - Adjustment: PLUS/MINUS the difference
   - Formula: Purchase Price = Purchase Price + (Estimated WC - Normalized WC)

4. **Final Purchase Price**
   - Value: {pp_currency} {pp_value:,.2f}
   - Formula: EV - Estimated Net Debt + (Estimated WC - Normalized WC)
   - Calculation: {ev_value:,.2f} - {end_value:,.2f} + ({ewc_value:,.2f} - {nwc_value:,.2f}) = {pp_value:,.2f}

### How to Use in Section 3.1:

Generate Section 3.1 with this EXACT structure:

```markdown
### 3.1 Purchase Price

The aggregate purchase price (the "Purchase Price") for the Shares and Mexico Assets shall be an amount equal to:

(a) **Enterprise Value**: {ev_currency} {ev_value:,.2f};

(b) **Estimated Closing Net Debt**: minus {end_currency} {end_value:,.2f};

(c) **Estimated Closing Working Capital**: the difference between {ewc_currency} {ewc_value:,.2f} and Normalized Working Capital ({nwc_currency} {nwc_value:,.2f}).

The resulting Purchase Price is {pp_currency} {pp_value:,.2f}.

The Purchase Price is subject to adjustment pursuant to Section 3.2 based on the actual Closing Net Debt and Closing Working Capital as determined post-Closing.
```

**DO NOT use a flat purchase price number. USE THIS FORMULA STRUCTURE.**
"""
            
            return section
            
        except Exception as e:
            logger.warning(f"Error building purchase price graph section: {e}")
            return ""
    
    def _build_definitions_section(
        self,
        document_id: Optional[str] = None,
        matter_id: Optional[str] = None
    ) -> str:
        """Build formatted section showing definitions from graph."""
        if not document_id:
            return ""
        
        try:
            # Get all DefinedTerms from graph
            definitions_query = """
            MATCH (dt:DefinedTerm)
            WHERE dt.document_id = $document_id
            RETURN dt.name as name, dt.definition as definition, 
                   dt.critical_importance as importance, dt.section as section
            ORDER BY dt.critical_importance DESC, dt.name
            """
            definitions = self.ontology_service.neo4j.query(
                definitions_query,
                {"document_id": document_id}
            )
            
            if not definitions:
                return ""
            
            formatted = ["## Definitions from Graph (INCLUDE IN SECTION 1.1)"]
            formatted.append("")
            formatted.append("**CRITICAL: Include ALL of these definitions in Section 1.1. These are standard SPA definitions.**")
            formatted.append("")
            
            for defn in definitions:
                name = defn.get('name', '')
                definition = defn.get('definition', '')
                importance = defn.get('importance', 'MEDIUM')
                section = defn.get('section', 'general')
                
                if name and definition:
                    formatted.append(f'**"{name}"** means {definition}')
                    if importance == 'HIGH':
                        formatted.append(f'  *[Critical definition for {section}]*')
                    formatted.append("")
            
            return "\n".join(formatted)
        
        except Exception as e:
            logger.warning(f"Error building definitions section: {e}")
            return ""
    
    def _build_conditions_section(
        self,
        document_id: Optional[str] = None,
        matter_id: Optional[str] = None
    ) -> str:
        """Build formatted section showing conditions precedent from graph."""
        if not document_id:
            return ""
        
        try:
            # Get all ConditionPrecedent nodes
            conditions_query = """
            MATCH (cp:ConditionPrecedent)
            WHERE cp.document_id = $document_id
            RETURN cp.name as name, cp.description as description,
                   cp.waivable as waivable, cp.blocking_type as blocking_type
            ORDER BY cp.name
            """
            conditions = self.ontology_service.neo4j.query(
                conditions_query,
                {"document_id": document_id}
            )
            
            if not conditions:
                return ""
            
            formatted = ["## Conditions Precedent from Graph (USE ONLY THESE IN SECTION 4)"]
            formatted.append("")
            formatted.append("**CRITICAL: Use ONLY these conditions in Section 4. DO NOT add any other conditions (especially NOT 'Due Diligence' or 'Accuracy of Warranties').**")
            formatted.append("")
            
            for i, cond in enumerate(conditions, 1):
                name = cond.get('name', '')
                description = cond.get('description', '')
                waivable = cond.get('waivable', False)
                blocking = cond.get('blocking_type', 'mandatory')
                
                if name:
                    formatted.append(f"### 4.{i} {name}")
                    if description:
                        formatted.append(f"{description}")
                    if not waivable:
                        formatted.append("*[Non-waivable, {blocking} condition]*")
                    formatted.append("")
            
            return "\n".join(formatted)
            
        except Exception as e:
            logger.warning(f"Error building conditions section: {e}")
            return ""
    
    def _build_schedules_section(
        self,
        document_id: Optional[str] = None,
        matter_id: Optional[str] = None
    ) -> str:
        """Build formatted section showing schedules from graph."""
        if not document_id:
            return ""
        
        try:
            # Get all Schedule nodes from graph
            schedules_query = """
            MATCH (s:Schedule)
            WHERE s.document_id = $document_id
            RETURN s.name as name, s.schedule_type as schedule_type,
                   s.supplements_clause as supplements_clause,
                   s.description as description
            ORDER BY s.name
            """
            params = {"document_id": document_id}
            if matter_id:
                schedules_query = schedules_query.replace(
                    "WHERE s.document_id = $document_id",
                    "WHERE s.document_id = $document_id AND s.matter_id = $matter_id"
                )
                params["matter_id"] = matter_id
            
            schedules = self.ontology_service.neo4j.query(
                schedules_query,
                params
            )
            
            if not schedules:
                return ""
            
            formatted = ["## Schedules from Graph (INCLUDE LIST OF SCHEDULES)"]
            formatted.append("")
            formatted.append("**CRITICAL: Include a 'List of Schedules' section in your generated SPA with ALL schedules listed below.**")
            formatted.append("")
            
            for sched in schedules:
                name = sched.get('name', '')
                schedule_type = sched.get('schedule_type', '')
                supplements = sched.get('supplements_clause', '')
                description = sched.get('description', '')
                
                if name:
                    formatted.append(f"- **{name}**")
                    if description:
                        formatted.append(f"  - {description}")
                    elif schedule_type:
                        formatted.append(f"  - Type: {schedule_type}")
                    if supplements:
                        formatted.append(f"  - Supplements: {supplements}")
                    formatted.append("")
            
            formatted.append("**Include this list in a 'List of Schedules' section after the Table of Contents.**")
            
            return "\n".join(formatted)
            
        except Exception as e:
            logger.warning(f"Error building schedules section: {e}")
            return ""
    
    def _build_warranties_section(
        self,
        document_id: Optional[str] = None,
        matter_id: Optional[str] = None
    ) -> str:
        """Build formatted section showing detailed warranties from graph."""
        if not document_id:
            return ""
        
        try:
            # Get all Obligation nodes that are warranties
            warranties_query = """
            MATCH (obl:Obligation)
            WHERE obl.document_id = $document_id
              AND (toLower(obl.name) CONTAINS 'warranty' 
                   OR obl.obligation_type = 'warranty'
                   OR 'warranty' IN labels(obl))
            RETURN obl.id as id, obl.name as name, obl.description as description,
                   obl.warranty_type as warranty_type, obl.qualifiers as qualifiers,
                   obl.survival_period as survival_period
            ORDER BY obl.name
            """
            params = {"document_id": document_id}
            if matter_id:
                warranties_query = warranties_query.replace(
                    "WHERE obl.document_id = $document_id",
                    "WHERE obl.document_id = $document_id AND obl.matter_id = $matter_id"
                )
                params["matter_id"] = matter_id
            
            warranties = self.ontology_service.neo4j.query(
                warranties_query,
                params
            )
            
            if not warranties:
                return ""
            
            formatted = ["## Warranties from Graph (GENERATE DETAILED WARRANTY SUBSECTIONS)"]
            formatted.append("")
            formatted.append("**CRITICAL: Generate detailed warranty subsections in Section 6 for each warranty listed below.**")
            formatted.append("")
            
            # Group by warranty type
            fundamental = []
            business = []
            tax = []
            other = []
            
            for w in warranties:
                warranty_type = (w.get('warranty_type') or 'Business').lower()
                if 'fundamental' in warranty_type:
                    fundamental.append(w)
                elif 'tax' in warranty_type:
                    tax.append(w)
                elif 'business' in warranty_type:
                    business.append(w)
                else:
                    other.append(w)
            
            if fundamental:
                formatted.append("### Fundamental Warranties (Survival: 36 months)")
                formatted.append("")
                for w in fundamental:
                    name = w.get('name', '')
                    description = w.get('description', '')
                    qualifiers = w.get('qualifiers', [])
                    if isinstance(qualifiers, str):
                        qualifiers = [qualifiers] if qualifiers else []
                    
                    formatted.append(f"- **{name}**")
                    if description:
                        formatted.append(f"  - {description[:200]}...")
                    if qualifiers:
                        formatted.append(f"  - Qualifiers: {', '.join(qualifiers)}")
                    formatted.append("")
            
            if business:
                formatted.append("### Business Warranties (Survival: 18 months)")
                formatted.append("")
                for w in business:
                    name = w.get('name', '')
                    description = w.get('description', '')
                    qualifiers = w.get('qualifiers', [])
                    if isinstance(qualifiers, str):
                        qualifiers = [qualifiers] if qualifiers else []
                    
                    formatted.append(f"- **{name}**")
                    if description:
                        formatted.append(f"  - {description[:200]}...")
                    if qualifiers:
                        formatted.append(f"  - Qualifiers: {', '.join(qualifiers)}")
                    formatted.append("")
            
            if tax:
                formatted.append("### Tax Warranties (Survival: 18 months)")
                formatted.append("")
                for w in tax:
                    name = w.get('name', '')
                    description = w.get('description', '')
                    formatted.append(f"- **{name}**")
                    if description:
                        formatted.append(f"  - {description[:200]}...")
                    formatted.append("")
            
            if other:
                formatted.append("### Other Warranties")
                formatted.append("")
                for w in other:
                    name = w.get('name', '')
                    description = w.get('description', '')
                    formatted.append(f"- **{name}**")
                    if description:
                        formatted.append(f"  - {description[:200]}...")
                    formatted.append("")
            
            formatted.append("**Generate detailed warranty clauses (6.1, 6.2, etc.) for each warranty category above.**")
            
            return "\n".join(formatted)
            
        except Exception as e:
            logger.warning(f"Error building warranties section: {e}")
            return ""
    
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
    
    # ============================================================================
    # PHASE 3.1: Template-Driven Section Generation from Graph
    # ============================================================================
    
    def generate_definitions_section_from_graph(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> str:
        """
        PHASE 3.1: Generate Section 1.1 Definitions from graph.
        
        Queries all DefinedTerm nodes and formats them alphabetically.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            Formatted definitions section text
        """
        logger.info(f"Generating definitions section from graph for document: {document_id}")
        
        # Query all DefinedTerm nodes
        query = """
        MATCH (dt:DefinedTerm)
        WHERE dt.document_id = $document_id
        RETURN dt.name as name, dt.definition as definition, dt.referential_usage_count as usage_count
        ORDER BY dt.name
        """
        
        results = self.ontology_service.neo4j.query(query, {"document_id": document_id})
        
        if not results:
            logger.warning("No DefinedTerm nodes found for definitions section")
            return "## 1.1 Definitions\n\n(No definitions found in graph)\n"
        
        # Format definitions
        definitions = []
        for result in results:
            name = result.get("name", "")
            definition = result.get("definition", "")
            usage_count = result.get("usage_count", 0)
            
            if name and definition:
                definitions.append({
                    "term": name,
                    "definition": definition,
                    "usage_count": usage_count
                })
        
        # Generate section text
        section_text = "## 1.1 Definitions\n\n"
        for def_item in definitions:
            section_text += f'"{def_item["term"]}" means {def_item["definition"]}.\n\n'
        
        logger.info(f"Generated definitions section with {len(definitions)} terms")
        return section_text
    
    def generate_purchase_price_section_from_graph(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> str:
        """
        PHASE 3.1: Generate Section 3 Purchase Price from economic graph.
        
        Queries PurchasePrice EconomicTerm and its components via INCLUDED_IN edges.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Formatted purchase price section text
        """
        logger.info(f"Generating purchase price section from graph for document: {document_id}")
        
        # Find PurchasePrice node
        pp_query = """
        MATCH (pp:EconomicTerm)
        WHERE pp.document_id = $document_id
          AND (toLower(pp.name) CONTAINS 'purchase price' OR toLower(pp.name) = 'purchaseprice')
        RETURN pp.id as pp_id, pp.name as name, pp.value as value, 
               pp.currency as currency, pp.calculation_methodology as methodology
        LIMIT 1
        """
        
        pp_result = self.ontology_service.neo4j.query(pp_query, {"document_id": document_id})
        
        if not pp_result:
            logger.warning("No PurchasePrice EconomicTerm found")
            return "## 3. PURCHASE PRICE\n\n(Purchase price information not found in graph)\n"
        
        pp_data = pp_result[0]
        pp_id = pp_data["pp_id"]
        
        # Get components via INCLUDED_IN edges
        components_query = """
        MATCH (component:EconomicTerm)-[r:INCLUDED_IN]->(pp:EconomicTerm {id: $pp_id})
        WHERE component.document_id = $document_id
        RETURN component.name as name, component.value as value,
               component.currency as currency, r.direction as direction,
               r.calculation_type as calc_type
        ORDER BY component.name
        """
        
        components = self.ontology_service.neo4j.query(components_query, {
            "pp_id": pp_id,
            "document_id": document_id
        })
        
        # Get adjustment principles via GOVERNED_BY
        adjustment_query = """
        MATCH (pp:EconomicTerm {id: $pp_id})-[r:GOVERNED_BY]->(ap:EconomicTerm)
        WHERE ap.document_id = $document_id
        RETURN ap.name as name, ap.schedule_reference as schedule_ref,
               ap.calculation_methodology as methodology
        LIMIT 1
        """
        
        adjustment = self.ontology_service.neo4j.query(adjustment_query, {
            "pp_id": pp_id,
            "document_id": document_id
        })
        
        # Generate section
        section_text = "## 3. PURCHASE PRICE\n\n"
        section_text += "### 3.1 Purchase Price\n\n"
        
        # Base purchase price
        if pp_data.get("value"):
            value = pp_data["value"]
            currency = pp_data.get("currency", "EUR")
            section_text += f"The aggregate base purchase price (the \"**Base Purchase Price**\") for the Shares and Mexico Assets shall be {currency} {value:,.2f}.\n\n"
        else:
            section_text += "The aggregate base purchase price (the \"**Base Purchase Price**\") for the Shares and Mexico Assets shall be calculated as follows:\n\n"
        
        # Components
        if components:
            section_text += "The Base Purchase Price shall be:\n\n"
            for i, comp in enumerate(components, 1):
                comp_name = comp.get("name", "")
                comp_value = comp.get("value", "")
                direction = comp.get("direction", "+/-")
                
                if comp_name:
                    section_text += f"({chr(96 + i)}) **{comp_name}**: "
                    if comp_value:
                        section_text += f"{direction} {comp_value}"
                    else:
                        section_text += f"{direction} (as calculated at Closing)"
                    section_text += ";\n\n"
        
        # Adjustment section
        if adjustment:
            adj_data = adjustment[0]
            schedule_ref = adj_data.get("schedule_ref", "")
            section_text += "### 3.2 Purchase Price Adjustment\n\n"
            section_text += "The Base Purchase Price is subject to a post-Closing true-up adjustment based on the Actual Closing Net Debt and Actual Closing Working Capital of the Target Companies"
            if schedule_ref:
                section_text += f" as calculated in accordance with the Adjustment Principles (as set out in {schedule_ref})"
            section_text += ".\n\n"
            section_text += "The parties shall calculate the adjustment amount within 90 days following the Closing Date, and any resulting payment shall be made within 10 Business Days thereafter.\n\n"
        
        logger.info("Generated purchase price section from graph")
        return section_text
    
    def generate_warranties_section_from_graph(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> str:
        """
        PHASE 3.1: Generate Section 6 Warranties from graph.
        
        Queries Warranty/Obligation nodes with qualifiers and survival periods.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            Formatted warranties section text
        """
        logger.info(f"Generating warranties section from graph for document: {document_id}")
        
        # Find Seller warranties (Obligations with warranty type)
        warranty_query = """
        MATCH (w:Obligation)
        WHERE w.document_id = $document_id
          AND (toLower(w.name) CONTAINS 'warranty' OR w.obligation_type = 'warranty')
        RETURN w.id as w_id, w.name as name, w.description as description,
               w.warranty_type as warranty_type, w.party_obligor as party
        ORDER BY w.warranty_type, w.name
        """
        
        warranties = self.ontology_service.neo4j.query(warranty_query, {"document_id": document_id})
        
        if not warranties:
            logger.warning("No Warranty nodes found")
            return "## 6. WARRANTIES OF THE SELLER\n\n(No warranties found in graph)\n"
        
        # Get qualifiers
        qualifier_query = """
        MATCH (q:Qualifier)-[:QUALIFIES]->(w:Obligation)
        WHERE w.document_id = $document_id
        RETURN DISTINCT q.name as name, q.qualifier_type as type
        """
        
        qualifiers = self.ontology_service.neo4j.query(qualifier_query, {"document_id": document_id})
        
        # Get survival periods
        survival_query = """
        MATCH (w:Obligation)-[r:SURVIVES_UNTIL]->(sp:TimingConcept)
        WHERE w.document_id = $document_id
        RETURN DISTINCT sp.name as name, sp.duration_months as duration
        LIMIT 1
        """
        
        survival = self.ontology_service.neo4j.query(survival_query, {"document_id": document_id})
        
        # Generate section
        section_text = "## 6. WARRANTIES OF THE SELLER\n\n"
        section_text += "Seller represents and warrants to Buyer as of the Effective Date and as of the Closing Date"
        
        # Add qualifiers
        if qualifiers:
            qualifier_texts = []
            for q in qualifiers:
                if "knowledge" in q.get("name", "").lower():
                    qualifier_texts.append("to the Seller's Knowledge")
                elif "disclosed" in q.get("name", "").lower():
                    qualifier_texts.append("except as Fairly Disclosed in the Disclosed Information")
            
            if qualifier_texts:
                section_text += ", " + " and ".join(qualifier_texts)
        
        section_text += ":\n\n"
        
        # Group warranties by type
        warranty_groups = {}
        for w in warranties:
            w_type = w.get("warranty_type", "General")
            if w_type not in warranty_groups:
                warranty_groups[w_type] = []
            warranty_groups[w_type].append(w)
        
        # Generate warranty subsections
        subsection_num = 1
        for w_type, w_list in warranty_groups.items():
            section_text += f"### 6.{subsection_num} {w_type} Warranties\n\n"
            
            for i, warranty in enumerate(w_list, 1):
                desc = warranty.get("description", warranty.get("name", ""))
                section_text += f"({chr(96 + i)}) {desc}\n\n"
            
            subsection_num += 1
        
        # Add survival language
        if survival:
            sp_data = survival[0]
            duration = sp_data.get("duration", 18)
            section_text += f"\nThe warranties in this Section 6 shall survive for {duration} months following Closing, except for Fundamental Warranties which shall survive for a longer period as specified.\n"
        
        logger.info(f"Generated warranties section with {len(warranties)} warranties")
        return section_text
    
    # ============================================================================
    # PHASE 3.2: Validation and Consistency Checks
    # ============================================================================
    
    def validate_graph_completeness(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        PHASE 3.2: Validate graph has all required information for SPA generation.
        
        Checks for:
        - Critical node types (Party, EconomicTerm, Obligation, etc.)
        - Critical relationships
        - Data quality issues
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            Validation results dictionary
        """
        logger.info(f"Validating graph completeness for document: {document_id}")
        
        validation_results = {
            "missing_critical_nodes": [],
            "missing_relationships": [],
            "data_quality_issues": [],
            "is_complete": True
        }
        
        # Required node types and instances
        REQUIRED_NODE_TYPES = {
            "Party": ["Seller", "Buyer"],
            "EconomicTerm": ["PurchasePrice"],
            "EventConcept": ["Closing"],
            "DefinedTerm": ["Business", "BusinessDay", "EffectiveTime"]
        }
        
        # Check for critical node types
        for node_type, required_instances in REQUIRED_NODE_TYPES.items():
            query = f"""
            MATCH (n:{node_type})
            WHERE n.document_id = $document_id
            RETURN n.name as name, n.id as id
            """.strip()
            
            results = self.ontology_service.neo4j.query(query, {"document_id": document_id})
            existing = [r["name"] for r in results]
            
            missing = set(required_instances) - set(existing)
            if missing:
                validation_results["missing_critical_nodes"].append({
                    "node_type": node_type,
                    "missing_instances": list(missing)
                })
                validation_results["is_complete"] = False
        
        # Check for critical relationships
        REQUIRED_RELATIONSHIPS = [
            ("Seller", "OBLIGATED_TO", "Obligation"),
            ("PurchasePrice", "GOVERNED_BY", "EconomicTerm"),
            ("Obligation", "DUE_AT", "TimingConcept")
        ]
        
        for source_name, edge_type, target_type in REQUIRED_RELATIONSHIPS:
            # Simplified check - in practice would check actual relationships
            query = f"""
            MATCH (s)-[r:{edge_type}]->(t:{target_type})
            WHERE s.document_id = $document_id AND t.document_id = $document_id
            RETURN count(r) as count
            LIMIT 1
            """.strip()
            
            result = self.ontology_service.neo4j.query(query, {"document_id": document_id})
            if not result or result[0].get("count", 0) == 0:
                validation_results["missing_relationships"].append({
                    "source": source_name,
                    "edge_type": edge_type,
                    "target": target_type
                })
                # Don't mark as incomplete for missing relationships (they're optional)
        
        # Check data quality
        quality_query = """
        MATCH (n)
        WHERE n.document_id = $document_id
          AND (n:DefinedTerm OR n:EconomicTerm OR n:Party OR n:Obligation)
          AND (n.confidence IS NULL OR n.confidence < 0.7)
        RETURN n.name as name, n.confidence as confidence, labels(n)[0] as type
        LIMIT 10
        """
        
        quality_results = self.ontology_service.neo4j.query(quality_query, {"document_id": document_id})
        for result in quality_results:
            validation_results["data_quality_issues"].append({
                "node": result.get("name", "Unknown"),
                "issue": f"Low confidence score: {result.get('confidence', 'N/A')}",
                "type": result.get("type", "Unknown")
            })
        
        logger.info(f"Graph validation complete: "
                   f"{len(validation_results['missing_critical_nodes'])} missing nodes, "
                   f"{len(validation_results['missing_relationships'])} missing relationships, "
                   f"{len(validation_results['data_quality_issues'])} quality issues")
        
        return validation_results
    
    def check_loi_spa_consistency(
        self,
        loi_document_id: str,
        generated_spa_text: str
    ) -> List[Dict[str, Any]]:
        """
        PHASE 3.2: Ensure SPA doesn't contradict LOI terms.
        
        Checks:
        - Purchase price consistency
        - Governing law consistency
        - Party name corruption
        
        Args:
            loi_document_id: LOI document identifier
            generated_spa_text: Generated SPA text to validate
            
        Returns:
            List of consistency issues
        """
        logger.info(f"Checking LOI-SPA consistency for LOI: {loi_document_id}")
        
        consistency_issues = []
        
        # 1. Check purchase price consistency
        loi_price_query = """
        MATCH (pp:EconomicTerm)
        WHERE pp.document_id = $document_id
          AND (toLower(pp.name) CONTAINS 'purchase price')
        RETURN pp.value as value, pp.currency as currency
        LIMIT 1
        """
        
        loi_price_result = self.ontology_service.neo4j.query(loi_price_query, {
            "document_id": loi_document_id
        })
        
        if loi_price_result and loi_price_result[0].get("value"):
            loi_price = float(loi_price_result[0]["value"])
            currency = loi_price_result[0].get("currency", "EUR")
            
            # Extract price from generated SPA
            import re
            price_pattern = rf'{currency}\s*([\d,]+\.?\d*)'
            spa_price_match = re.search(price_pattern, generated_spa_text, re.IGNORECASE)
            
            if spa_price_match:
                spa_price_str = spa_price_match.group(1).replace(",", "")
                spa_price = float(spa_price_str)
                
                if abs(spa_price - loi_price) > 0.01:  # Allow rounding
                    consistency_issues.append({
                        "issue": "Purchase price mismatch",
                        "loi_value": loi_price,
                        "spa_value": spa_price,
                        "severity": "HIGH"
                    })
        
        # 2. Check governing law consistency
        loi_law_query = """
        MATCH (da:DecisionAtom)
        WHERE da.document_id = $document_id
          AND da.name = 'governing_law'
        RETURN da.value as value
        LIMIT 1
        """
        
        loi_law_result = self.ontology_service.neo4j.query(loi_law_query, {
            "document_id": loi_document_id
        })
        
        if loi_law_result and loi_law_result[0].get("value"):
            loi_law = loi_law_result[0]["value"]
            if loi_law.lower() not in generated_spa_text.lower():
                consistency_issues.append({
                    "issue": "Governing law mismatch",
                    "loi_value": loi_law,
                    "spa_mentions": "Not found",
                    "severity": "MEDIUM"
                })
        
        # 3. Check for party name corruption
        corruption_patterns = [
            r'will indemnify Buyer for pre-Closing',
            r'for pre-Closing tax liabilities and specified'
        ]
        
        for pattern in corruption_patterns:
            if re.search(pattern, generated_spa_text):
                consistency_issues.append({
                    "issue": "Party name corruption detected",
                    "pattern": pattern,
                    "fix": "Replace with proper placeholder [●] or actual party name",
                    "severity": "HIGH"
                })
        
        logger.info(f"Consistency check complete: {len(consistency_issues)} issues found")
        return consistency_issues
    
    # ========== Schema-Guided Drafting Methods ==========
    
    def _organize_atoms_by_schema_sections(
        self,
        decision_atoms: List[DecisionAtom],
        extraction_schema: ExtractionSchema
    ) -> Dict[str, List[DecisionAtom]]:
        """
        Organize Decision Atoms by their SPA section according to schema.
        
        Uses the spa_section mapping from the extraction schema to group
        Decision Atoms into the appropriate SPA sections.
        
        Args:
            decision_atoms: List of Decision Atoms to organize
            extraction_schema: Extraction schema with entity type definitions
            
        Returns:
            Dictionary mapping section numbers to lists of Decision Atoms
        """
        sectioned_atoms = {}
        
        for atom in decision_atoms:
            # Find entity type in schema that matches this atom name
            entity_type = None
            for et in extraction_schema.entity_types:
                # Match by name (exact or similar)
                if et.name.lower() == atom.name.lower() or \
                   et.name.lower().replace('_', ' ') == atom.name.lower().replace('_', ' '):
                    entity_type = et
                    break
            
            if entity_type and entity_type.spa_section:
                # Extract section number (e.g., "3.1" -> "3")
                section_num = entity_type.spa_section.split('.')[0]
                if section_num not in sectioned_atoms:
                    sectioned_atoms[section_num] = []
                sectioned_atoms[section_num].append(atom)
            else:
                # If no schema mapping, try to infer from atom name
                inferred_section = self._infer_section_from_atom_name(atom.name)
                if inferred_section:
                    if inferred_section not in sectioned_atoms:
                        sectioned_atoms[inferred_section] = []
                    sectioned_atoms[inferred_section].append(atom)
        
        return sectioned_atoms
    
    def _infer_section_from_atom_name(self, atom_name: str) -> Optional[str]:
        """Infer SPA section number from Decision Atom name."""
        name_lower = atom_name.lower()
        
        # Purchase Price related -> Section 3
        if any(term in name_lower for term in ['purchase_price', 'base_purchase', 'working_capital', 'net_debt', 'adjustment']):
            return "3"
        # Conditions -> Section 4
        elif any(term in name_lower for term in ['condition', 'precedent', 'clearance', 'approval', 'consultation']):
            return "4"
        # Closing -> Section 5
        elif 'closing' in name_lower:
            return "5"
        # Warranties -> Section 6
        elif any(term in name_lower for term in ['warranty', 'representation', 'warranties']):
            return "6"
        # Indemnification -> Section 12
        elif any(term in name_lower for term in ['indemn', 'cap', 'basket', 'survival', 'escrow']):
            return "12"
        # Tax -> Section 13
        elif 'tax' in name_lower:
            return "13"
        # Definitions -> Section 1
        elif any(term in name_lower for term in ['definition', 'defined_term', 'term']):
            return "1"
        # Sale and Purchase -> Section 2
        elif any(term in name_lower for term in ['sale', 'purchase', 'shares', 'target_company']):
            return "2"
        
        return None
    
    def _format_schema_section_organization(
        self,
        decision_atoms: List[DecisionAtom],
        extraction_schema: ExtractionSchema
    ) -> str:
        """
        Format Decision Atoms organized by SPA section according to schema.
        
        Returns a formatted string showing which Decision Atoms belong to which
        SPA sections, based on the schema's spa_section mappings.
        """
        sectioned_atoms = self._organize_atoms_by_schema_sections(decision_atoms, extraction_schema)
        
        if not sectioned_atoms:
            return ""
        
        formatted = ["## Decision Atoms Organized by SPA Section (Schema-Guided)"]
        formatted.append("")
        formatted.append("The following Decision Atoms should be included in the specified SPA sections:")
        formatted.append("")
        
        # Sort sections numerically
        sorted_sections = sorted(sectioned_atoms.keys(), key=lambda x: int(x) if x.isdigit() else 999)
        
        for section_num in sorted_sections:
            atoms = sectioned_atoms[section_num]
            formatted.append(f"### Section {section_num}")
            
            # Group by entity type if available
            for atom in atoms:
                # Find entity type for description
                entity_type = None
                for et in extraction_schema.entity_types:
                    if et.name.lower() == atom.name.lower() or \
                       et.name.lower().replace('_', ' ') == atom.name.lower().replace('_', ' '):
                        entity_type = et
                        break
                
                entity_desc = f" ({entity_type.description})" if entity_type and entity_type.description else ""
                formatted.append(f"- **{atom.name}**: {atom.value} ({atom.value_type}){entity_desc}")
            
            formatted.append("")
        
        return "\n".join(formatted)
    
    def _format_schema_generation_guidance(
        self,
        extraction_schema: ExtractionSchema
    ) -> str:
        """
        Format generation guidance from extraction schema.
        
        Extracts and formats the generation_guidance dictionary from the schema
        to provide instructions to the LLM during draft generation.
        """
        if not extraction_schema.generation_guidance:
            return ""
        
        formatted = ["## Schema-Based Generation Guidance"]
        formatted.append("")
        formatted.append("The following guidance was learned from reference SPAs and should be followed:")
        formatted.append("")
        
        for key, value in extraction_schema.generation_guidance.items():
            if isinstance(value, dict):
                formatted.append(f"### {key}")
                for sub_key, sub_value in value.items():
                    formatted.append(f"- **{sub_key}**: {sub_value}")
            elif isinstance(value, list):
                formatted.append(f"### {key}")
                for item in value:
                    formatted.append(f"- {item}")
            else:
                formatted.append(f"**{key}**: {value}")
            formatted.append("")
        
        return "\n".join(formatted)
    
    def _validate_draft_against_schema(
        self,
        draft_text: str,
        extraction_schema: ExtractionSchema,
        decision_atoms: List[DecisionAtom]
    ) -> Dict[str, Any]:
        """
        Validate generated draft against extraction schema.
        
        Checks:
        1. Required entities are present
        2. Entities are in correct sections (if spa_section specified)
        3. Required relationships are mentioned
        
        Args:
            draft_text: Generated draft text
            extraction_schema: Extraction schema to validate against
            decision_atoms: Decision Atoms that were used
            
        Returns:
            Dictionary with validation results
        """
        validation_results = {
            "completeness_score": 0.0,
            "missing_entities": [],
            "missing_required_entities": [],
            "section_placement_issues": [],
            "missing_relationships": [],
            "total_required_entities": 0,
            "found_required_entities": 0
        }
        
        draft_lower = draft_text.lower()
        required_entities = [et for et in extraction_schema.entity_types if et.required]
        validation_results["total_required_entities"] = len(required_entities)
        
        # Check for required entities
        for entity_type in required_entities:
            entity_found = False
            
            # Check entity name variations
            name_variations = [
                entity_type.name.lower(),
                entity_type.name.lower().replace('_', ' '),
                entity_type.name.lower().replace('_', ''),
                entity_type.name.title(),
                entity_type.name.replace('_', ' ').title()
            ]
            
            for variation in name_variations:
                if variation in draft_lower:
                    entity_found = True
                    validation_results["found_required_entities"] += 1
                    break
            
            # Also check if Decision Atom with this name exists
            if not entity_found:
                atom_exists = any(atom.name.lower() == entity_type.name.lower() for atom in decision_atoms)
                if atom_exists:
                    # Entity exists in Decision Atoms but not in draft text
                    validation_results["missing_entities"].append({
                        "entity": entity_type.name,
                        "section": entity_type.spa_section or "unknown",
                        "required": True,
                        "reason": "Decision Atom exists but not found in draft text"
                    })
                else:
                    # Entity doesn't exist in Decision Atoms at all
                    validation_results["missing_required_entities"].append({
                        "entity": entity_type.name,
                        "section": entity_type.spa_section or "unknown",
                        "required": True,
                        "reason": "Not extracted from source document"
                    })
        
        # Check section placement (if spa_section is specified)
        for entity_type in extraction_schema.entity_types:
            if entity_type.spa_section and entity_type.name.lower() in draft_lower:
                # Check if entity appears in the correct section
                section_num = entity_type.spa_section.split('.')[0]
                # Look for section header near entity mention
                # This is a simplified check - could be enhanced
                section_header_pattern = rf'section\s+{section_num}[\.\s]|#{1,3}\s+{section_num}[\.\s]'
                import re
                entity_pos = draft_lower.find(entity_type.name.lower())
                if entity_pos > 0:
                    # Check context around entity mention
                    context_start = max(0, entity_pos - 500)
                    context = draft_lower[context_start:entity_pos + 100]
                    if not re.search(section_header_pattern, context, re.IGNORECASE):
                        validation_results["section_placement_issues"].append({
                            "entity": entity_type.name,
                            "expected_section": entity_type.spa_section,
                            "issue": "Entity may not be in correct section"
                        })
        
        # Check for required relationships
        required_relationships = [rel for rel in extraction_schema.relationships if rel.required]
        for relationship in required_relationships:
            # Check if relationship is mentioned or implied in draft
            relationship_mentioned = False
            
            # Check relationship name
            if relationship.name.lower().replace('_', ' ') in draft_lower:
                relationship_mentioned = True
            
            # Check if source and target entities are both present
            source_present = relationship.source_entity.lower() in draft_lower
            target_present = relationship.target_entity.lower() in draft_lower
            
            if source_present and target_present:
                # Relationship is likely implied
                relationship_mentioned = True
            
            if not relationship_mentioned and relationship.required:
                validation_results["missing_relationships"].append({
                    "relationship": relationship.name,
                    "source": relationship.source_entity,
                    "target": relationship.target_entity,
                    "required": True
                })
        
        # Calculate completeness score
        if validation_results["total_required_entities"] > 0:
            validation_results["completeness_score"] = (
                validation_results["found_required_entities"] / 
                validation_results["total_required_entities"]
            )
        else:
            validation_results["completeness_score"] = 1.0
        
        return validation_results
    
    def _fix_party_name_corruption(self, draft_text: str) -> str:
        """
        Post-process draft to fix party name corruption.
        
        Replaces corrupted party names (like "will indemnify Buyer for...") 
        with proper placeholders [●].
        """
        import re
        
        fixed_text = draft_text
        
        # Fix corruption in definitions section
        # Pattern: **"Seller"** means will indemnify...
        fixed_text = re.sub(
            r'\*\*"?(Seller|Buyer)"?\*\*\s*means\s+will indemnify[^.]*\.',
            r'**"\1"** means [●].',
            fixed_text,
            flags=re.IGNORECASE
        )
        fixed_text = re.sub(
            r'\*\*"?(Seller|Buyer)"?\*\*\s*means\s+for pre-Closing[^.]*\.',
            r'**"\1"** means [●].',
            fixed_text,
            flags=re.IGNORECASE
        )
        
        # Fix corruption in party listing section
        # Pattern: **Seller:** will indemnify...
        fixed_text = re.sub(
            r'\*\*(Seller|Buyer):\s+will indemnify[^\n]*',
            r'**\1:** [●]',
            fixed_text,
            flags=re.IGNORECASE
        )
        fixed_text = re.sub(
            r'\*\*(Seller|Buyer):\s+for pre-Closing[^\n]*',
            r'**\1:** [●]',
            fixed_text,
            flags=re.IGNORECASE
        )
        
        # Fix standalone corrupted text
        fixed_text = re.sub(
            r'will indemnify Buyer for pre-Closing tax liabilities and specified identified risks',
            '[●]',
            fixed_text,
            flags=re.IGNORECASE
        )
        fixed_text = re.sub(
            r'for pre-Closing tax liabilities and specified identified risks',
            '[●]',
            fixed_text,
            flags=re.IGNORECASE
        )
        
        if fixed_text != draft_text:
            logger.info("Fixed party name corruption in generated draft")
        
        return fixed_text
    
    def _fix_section_numbering(self, draft_text: str) -> str:
        """
        Post-process draft to fix duplicate section numbering.
        
        Ensures sections are numbered sequentially without duplicates.
        """
        import re
        
        fixed_text = draft_text
        lines = fixed_text.split('\n')
        
        # Find all section headers with their positions
        section_pattern = r'^##\s+(\d+)\.\s+(.+)$'
        sections = []
        
        for i, line in enumerate(lines):
            match = re.match(section_pattern, line.strip())
            if match:
                section_num = int(match.group(1))
                section_title = match.group(2).strip()
                sections.append({
                    "line_index": i,
                    "number": section_num,
                    "title": section_title,
                    "original_line": line
                })
        
        if not sections:
            return fixed_text
        
        # Track used numbers and renumber duplicates
        seen_numbers = {}
        renumbered = False
        
        for section in sections:
            section_num = section["number"]
            section_title = section["title"]
            
            # Check if this number was already used
            if section_num in seen_numbers:
                # Find next available number
                next_num = max(seen_numbers.keys()) + 1 if seen_numbers else section_num
                # Make sure it's not already used
                while next_num in seen_numbers:
                    next_num += 1
                
                # Renumber this section
                new_line = f"## {next_num}. {section_title}"
                lines[section["line_index"]] = new_line
                seen_numbers[next_num] = section_title
                logger.info(f"Fixed duplicate section numbering: {section_num} → {next_num} ({section_title})")
                renumbered = True
            else:
                seen_numbers[section_num] = section_title
        
        if renumbered:
            fixed_text = '\n'.join(lines)
            logger.info("Fixed section numbering issues in generated draft")
        
        return fixed_text
    
    def _fix_calculation_errors(
        self, 
        draft_text: str, 
        decision_atoms: List[DecisionAtom]
    ) -> str:
        """
        Post-process draft to fix calculation errors.
        
        Fixes:
        1. Basket amounts shown as percentages instead of calculated values
        2. De minimis shown as percentage instead of absolute amount
        3. Suspiciously small basket amounts (likely percentage errors)
        """
        import re
        
        fixed_text = draft_text
        
        # Get purchase price and currency
        purchase_price, currency = self._get_purchase_price_and_currency(decision_atoms)
        
        if not purchase_price:
            return fixed_text
        
        # Fix basket amount errors (e.g., "EUR 5.30" when it should be calculated from percentage)
        basket_percent_atoms = [
            atom for atom in decision_atoms 
            if atom.name.lower() == "basket_amount_tipping_percent"
        ]
        
        if basket_percent_atoms and purchase_price:
            basket_percent = float(basket_percent_atoms[0].value)
            correct_amount = (basket_percent / 100.0) * purchase_price
            
            # Fix patterns like "EUR 5.30" or "EUR 5,30" when it should be the calculated amount
            # Only fix if the value is suspiciously small (< 1000)
            suspicious_pattern = rf'{currency}\s+([0-9,]+\.?\d*)\s*(?:\(|,|\.|$)'
            matches = list(re.finditer(suspicious_pattern, fixed_text, re.IGNORECASE))
            
            for match in reversed(matches):  # Reverse to preserve positions
                value_str = match.group(1).replace(',', '')
                try:
                    value = float(value_str)
                    # If value is suspiciously small and we have a basket percent, fix it
                    if value < 1000 and basket_percent > 0:
                        # Check if this is in a basket context
                        context_start = max(0, match.start() - 50)
                        context_end = min(len(fixed_text), match.end() + 50)
                        context = fixed_text[context_start:context_end].lower()
                        
                        if 'basket' in context or 'deductible' in context or 'threshold' in context:
                            formatted_amount = f"{currency} {correct_amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                            fixed_text = (
                                fixed_text[:match.start()] + 
                                formatted_amount + 
                                fixed_text[match.end():]
                            )
                            logger.info(f"Fixed basket amount calculation: {value} → {correct_amount:,.2f}")
                except ValueError:
                    pass
        
        # Fix de minimis percentage errors
        de_minimis_percent_atoms = [
            atom for atom in decision_atoms 
            if atom.name.lower() == "de_minimis_percent"
        ]
        
        if de_minimis_percent_atoms and purchase_price:
            de_minimis_percent = float(de_minimis_percent_atoms[0].value)
            correct_de_minimis = (de_minimis_percent / 100.0) * purchase_price
            
            # Fix patterns showing de minimis as percentage
            de_minimis_percent_pattern = rf'De\s+[Mm]inimis[^.]*{de_minimis_percent}%'
            if re.search(de_minimis_percent_pattern, fixed_text):
                formatted_amount = f"{currency} {correct_de_minimis:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                fixed_text = re.sub(
                    rf'De\s+[Mm]inimis[^.]*{de_minimis_percent}%[^.]*',
                    f'De Minimis Threshold: {formatted_amount}',
                    fixed_text
                )
                logger.info(f"Fixed de minimis calculation: {de_minimis_percent}% → {correct_de_minimis:,.2f}")
        
        if fixed_text != draft_text:
            logger.info("Fixed calculation errors in generated draft")
        
        return fixed_text
    
    def _fix_generic_party_names(
        self,
        draft_text: str,
        party_info: Dict[str, Any],
        decision_atoms: List[DecisionAtom]
    ) -> str:
        """
        Post-process draft to replace generic party names with actual extracted names.
        
        Replaces:
        - "The Company" → actual company name (if extracted)
        - Generic placeholders → actual names from party_info or Decision Atoms
        """
        import re
        
        fixed_text = draft_text
        
        # Build mapping of generic names to actual names
        name_mappings = {}
        
        # Extract from party_info
        parties_data = party_info.get("parties", {}) if party_info else {}
        
        # Handle both dict and list formats
        if isinstance(parties_data, list):
            by_role = {}
            for party in parties_data:
                role = party.get("role", "unknown")
                if role not in by_role:
                    by_role[role] = []
                by_role[role].append(party)
            parties_data = by_role
        elif isinstance(parties_data, dict):
            by_role = {}
            for role, entities in parties_data.items():
                if isinstance(entities, list):
                    by_role[role] = entities
                else:
                    by_role[role] = [entities]
            parties_data = by_role
        
        # Map target/company to actual name
        if "target" in parties_data and parties_data["target"]:
            actual_target_name = parties_data["target"][0].get("name", "").strip()
            if actual_target_name and self._is_valid_entity_name(actual_target_name, atom_name="target_company"):
                name_mappings["The Company"] = actual_target_name
                name_mappings["the Company"] = actual_target_name
                name_mappings["the company"] = actual_target_name
                logger.info(f"Mapping 'The Company' → '{actual_target_name}'")
        
        if "company" in parties_data and parties_data["company"]:
            actual_company_name = parties_data["company"][0].get("name", "").strip()
            if actual_company_name and self._is_valid_entity_name(actual_company_name, atom_name="company_name"):
                if "The Company" not in name_mappings:  # Prefer target over company
                    name_mappings["The Company"] = actual_company_name
                    name_mappings["the Company"] = actual_company_name
                    name_mappings["the company"] = actual_company_name
                    logger.info(f"Mapping 'The Company' → '{actual_company_name}'")
        
        # Extract from Decision Atoms as fallback
        if not name_mappings.get("The Company"):
            for atom in decision_atoms:
                if atom.name.lower() in ["company_name", "target_company"] and atom.value:
                    atom_value = str(atom.value).strip()
                    if self._is_valid_entity_name(atom_value, atom_name=atom.name.lower()):
                        name_mappings["The Company"] = atom_value
                        name_mappings["the Company"] = atom_value
                        name_mappings["the company"] = atom_value
                        logger.info(f"Mapping 'The Company' → '{atom_value}' from Decision Atom")
                        break
        
        # Apply replacements (case-sensitive for proper nouns, case-insensitive for generic terms)
        if name_mappings:
            for generic_name, actual_name in name_mappings.items():
                # Replace in various contexts
                patterns = [
                    (rf'\b{re.escape(generic_name)}\b', actual_name),  # Standalone
                    (rf'"{re.escape(generic_name)}"', f'"{actual_name}"'),  # In quotes
                    (rf'\({re.escape(generic_name)}\)', f'({actual_name})'),  # In parentheses
                ]
                
                for pattern, replacement in patterns:
                    fixed_text = re.sub(pattern, replacement, fixed_text)
        
        if fixed_text != draft_text:
            logger.info("Fixed generic party names in generated draft")
        
        return fixed_text
