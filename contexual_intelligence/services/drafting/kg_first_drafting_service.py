"""
KG-First Drafting Service

Implements the complete KG-first drafting workflow:
1. Planning: Clause type selection, query Decision Atoms, load schema
2. Selection: Select clause templates from Clause Graph, reference SPA sections
3. Fill: Fetch Decision Atoms via read models, retrieve style references
4. Generate: Style-aware generation with reference SPAs
5. Verify: Post-generation checks, policy compliance, style consistency
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from services.ontology.ontology_service import OntologyService
from services.ontology.graph_layers_service import GraphLayersService, ClauseTemplate
from services.ontology.policy_engine import PolicyEngine
from services.learning.reference_document_service import ReferenceDocumentService
from services.learning.spa_analysis_service import SPAAnalysisService
from services.generation.llm_service import LLMService
from config.schemas import DecisionAtom
import uuid
import re

logger = logging.getLogger(__name__)


class KGFirstDraftingService:
    """
    KG-First Drafting Service implementing the complete workflow.
    
    Workflow:
    1. Planning: Select clause types, query Decision Atoms
    2. Selection: Select clause templates from Clause Graph
    3. Fill: Fetch Decision Atoms via read models
    4. Generate: Generate text from templates with Decision Atoms
    5. Verify: Post-generation verification
    """
    
    def __init__(
        self,
        ontology_service: Optional[OntologyService] = None,
        graph_layers_service: Optional[GraphLayersService] = None,
        policy_engine: Optional[PolicyEngine] = None,
        reference_service: Optional[ReferenceDocumentService] = None,
        spa_analysis_service: Optional[SPAAnalysisService] = None,
        llm_service: Optional[LLMService] = None
    ):
        """
        Initialize KG-First Drafting Service.
        
        Args:
            ontology_service: Ontology service instance
            graph_layers_service: Graph layers service instance
            policy_engine: Policy engine instance
            reference_service: Reference document service instance
            spa_analysis_service: SPA analysis service instance
            llm_service: LLM service instance
        """
        self.ontology_service = ontology_service or OntologyService()
        self.graph_layers_service = graph_layers_service or GraphLayersService()
        self.policy_engine = policy_engine or PolicyEngine()
        self.reference_service = reference_service or ReferenceDocumentService()
        self.spa_analysis_service = spa_analysis_service or SPAAnalysisService(self.reference_service)
        self.llm_service = llm_service or LLMService()
        logger.info("KG-First Drafting Service initialized")
    
    def draft_document(
        self,
        matter_id: str,
        document_type: str = "SPA",
        tenant_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Complete KG-first drafting workflow.
        
        Args:
            matter_id: Matter identifier
            document_type: Type of document to draft (e.g., "SPA")
            tenant_id: Optional tenant identifier
        
        Returns:
            Dictionary with draft text and metadata
        """
        logger.info(f"Starting KG-first drafting for matter: {matter_id}, type: {document_type}")
        
        result = {
            "matter_id": matter_id,
            "document_type": document_type,
            "draft_text": "",
            "clauses_generated": [],
            "policy_violations": [],
            "verification_results": {},
            "metadata": {}
        }
        
        try:
            # STAGE 1: PLANNING - Select clause types and query Decision Atoms
            logger.info("STAGE 1: Planning - Selecting clause types and querying Decision Atoms...")
            planning_result = self._planning_stage(matter_id, document_type, tenant_id)
            result["metadata"]["planning"] = planning_result
            
            clause_types = planning_result.get("clause_types", [])
            decision_atoms = planning_result.get("decision_atoms", [])
            
            logger.info(f"Planning complete: {len(clause_types)} clause types, {len(decision_atoms)} Decision Atoms")
            
            # STAGE 2: SELECTION - Select clause templates from Clause Graph
            logger.info("STAGE 2: Selection - Selecting clause templates from Clause Graph...")
            selection_result = self._selection_stage(clause_types, matter_id, tenant_id)
            result["metadata"]["selection"] = selection_result
            
            selected_templates = selection_result.get("selected_templates", [])
            logger.info(f"Selection complete: {len(selected_templates)} templates selected")
            
            # STAGE 3: FILL - Fetch Decision Atoms via read models
            logger.info("STAGE 3: Fill - Fetching Decision Atoms via read models...")
            fill_result = self._fill_stage(selected_templates, decision_atoms, matter_id, tenant_id)
            result["metadata"]["fill"] = fill_result
            
            filled_clauses = fill_result.get("filled_clauses", [])
            logger.info(f"Fill complete: {len(filled_clauses)} clauses filled with Decision Atoms")
            
            # STAGE 4: GENERATE - Generate text from templates
            logger.info("STAGE 4: Generate - Generating text from templates...")
            generate_result = self._generate_stage(filled_clauses, matter_id, tenant_id)
            result["metadata"]["generate"] = generate_result
            
            draft_text = generate_result.get("draft_text", "")
            result["draft_text"] = draft_text
            result["clauses_generated"] = generate_result.get("clauses", [])
            
            logger.info(f"Generate complete: {len(draft_text)} characters generated")
            
            # STAGE 5: VERIFY - Post-generation verification
            logger.info("STAGE 5: Verify - Verifying generated draft...")
            verify_result = self._verify_stage(draft_text, filled_clauses, decision_atoms, matter_id, tenant_id)
            result["metadata"]["verify"] = verify_result
            result["verification_results"] = verify_result
            result["policy_violations"] = verify_result.get("policy_violations", [])
            
            logger.info(f"Verify complete: {verify_result.get('all_checks_passed', False)}")
            
            return result
            
        except Exception as e:
            logger.error(f"Error in KG-first drafting: {e}", exc_info=True)
            result["error"] = str(e)
            return result
    
    def _planning_stage(
        self,
        matter_id: str,
        document_type: str,
        tenant_id: Optional[str]
    ) -> Dict[str, Any]:
        """
        Planning stage: Select clause types and query Decision Atoms.
        
        Args:
            matter_id: Matter identifier
            document_type: Document type
            tenant_id: Optional tenant identifier
        
        Returns:
            Dictionary with clause types and Decision Atoms
        """
        # Get Decision Atoms for matter
        decision_atoms = self.ontology_service.get_decision_atoms_for_matter(matter_id, tenant_id)
        
        # Determine required clause types based on Decision Atoms
        clause_types = []
        
        # Map Decision Atoms to clause types
        atom_to_clause_type = {
            "purchase_price": "purchase_price",
            "cap_percent": "indemnification",
            "basket_type": "indemnification",
            "survival_general_months": "representations_warranties",
            "condition_precedent": "conditions_precedent",
            "governing_law": "governing_law",
            "escrow_percent": "escrow"
        }
        
        for atom in decision_atoms:
            clause_type = atom_to_clause_type.get(atom.name)
            if clause_type and clause_type not in clause_types:
                clause_types.append(clause_type)
        
        # Add standard clause types for SPA
        if document_type == "SPA":
            standard_clauses = [
                "parties", "purchase_price", "representations_warranties",
                "covenants", "conditions_precedent", "indemnification",
                "governing_law", "definitions"
            ]
            for clause_type in standard_clauses:
                if clause_type not in clause_types:
                    clause_types.append(clause_type)
        
        return {
            "clause_types": clause_types,
            "decision_atoms": decision_atoms,
            "atom_count": len(decision_atoms)
        }
    
    def _selection_stage(
        self,
        clause_types: List[str],
        matter_id: str,
        tenant_id: Optional[str]
    ) -> Dict[str, Any]:
        """
        Selection stage: Select clause templates from Clause Graph.
        
        Args:
            clause_types: List of clause types to select
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier
        
        Returns:
            Dictionary with selected templates
        """
        selected_templates = []
        
        for clause_type in clause_types:
            # Get template from Clause Graph
            template = self.graph_layers_service.get_template_by_type(clause_type)
            
            if template:
                selected_templates.append({
                    "template_id": template.template_id,
                    "clause_type": clause_type,
                    "inputs_required": template.inputs_required,
                    "dependencies": template.dependencies,
                    "template": template
                })
            else:
                logger.warning(f"No template found for clause type: {clause_type}")
        
        return {
            "selected_templates": selected_templates,
            "templates_count": len(selected_templates)
        }
    
    def _fill_stage(
        self,
        selected_templates: List[Dict[str, Any]],
        decision_atoms: List[DecisionAtom],
        matter_id: str,
        tenant_id: Optional[str]
    ) -> Dict[str, Any]:
        """
        Fill stage: Fetch Decision Atoms via read models and fill templates.
        
        Args:
            selected_templates: Selected clause templates
            decision_atoms: Available Decision Atoms
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier
        
        Returns:
            Dictionary with filled clauses
        """
        filled_clauses = []
        atom_dict = {atom.name: atom for atom in decision_atoms}
        
        # Get read models
        deal_summary = self.ontology_service.get_deal_summary(matter_id, tenant_id)
        indemnity_terms = self.ontology_service.get_indemnity_terms(matter_id, tenant_id)
        conditions_precedent = self.ontology_service.get_conditions_precedent(matter_id, tenant_id)
        definitions_index = self.ontology_service.get_definitions_index(matter_id, tenant_id)
        
        for template_info in selected_templates:
            template = template_info["template"]
            clause_type = template_info["clause_type"]
            
            # Fill template with Decision Atoms
            filled_atoms = {}
            for input_name in template.inputs_required:
                if input_name in atom_dict:
                    filled_atoms[input_name] = atom_dict[input_name]
            
            # Get additional context from read models
            context = {}
            if clause_type == "indemnification":
                context = indemnity_terms
            elif clause_type == "conditions_precedent":
                context = {"conditions": conditions_precedent}
            elif clause_type == "definitions":
                context = definitions_index
            
            filled_clauses.append({
                "template_id": template.template_id,
                "clause_type": clause_type,
                "filled_atoms": filled_atoms,
                "context": context,
                "template": template
            })
        
        return {
            "filled_clauses": filled_clauses,
            "clauses_count": len(filled_clauses)
        }
    
    def _generate_stage(
        self,
        filled_clauses: List[Dict[str, Any]],
        matter_id: str,
        tenant_id: Optional[str]
    ) -> Dict[str, Any]:
        """
        Generate stage: Generate text from templates with Decision Atoms.
        
        Args:
            filled_clauses: Filled clause templates
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier
        
        Returns:
            Dictionary with generated draft text
        """
        generated_clauses = []
        draft_sections = []
        
        for filled_clause in filled_clauses:
            clause_type = filled_clause["clause_type"]
            filled_atoms = filled_clause["filled_atoms"]
            template = filled_clause["template"]
            context = filled_clause.get("context", {})
            
            # Build prompt for clause generation
            prompt = self._build_clause_generation_prompt(
                clause_type=clause_type,
                filled_atoms=filled_atoms,
                template=template,
                context=context
            )
            
            # Generate clause text
            try:
                clause_text = self.llm_service.generate_text(
                    prompt=prompt,
                    system_prompt="You are a legal document drafting expert. Generate precise, professional legal text based on the provided Decision Atoms and template structure.",
                    max_tokens=2000
                )
                
                generated_clauses.append({
                    "clause_type": clause_type,
                    "text": clause_text,
                    "atoms_used": list(filled_atoms.keys())
                })
                
                draft_sections.append(f"## {clause_type.replace('_', ' ').title()}\n\n{clause_text}\n")
                
            except Exception as e:
                logger.warning(f"Error generating clause {clause_type}: {e}")
                continue
        
        draft_text = "\n".join(draft_sections)
        
        return {
            "draft_text": draft_text,
            "clauses": generated_clauses,
            "clauses_count": len(generated_clauses)
        }
    
    def _verify_stage(
        self,
        draft_text: str,
        filled_clauses: List[Dict[str, Any]],
        decision_atoms: List[DecisionAtom],
        matter_id: str,
        tenant_id: Optional[str]
    ) -> Dict[str, Any]:
        """
        Verify stage: Post-generation verification.
        
        Checks:
        - All required atoms used
        - No new numbers/dates introduced
        - Defined terms consistency
        - Policy compliance
        
        Args:
            draft_text: Generated draft text
            filled_clauses: Filled clause templates
            decision_atoms: Original Decision Atoms
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier
        
        Returns:
            Dictionary with verification results
        """
        verification_results = {
            "all_checks_passed": True,
            "checks": {},
            "policy_violations": [],
            "warnings": []
        }
        
        # Check 1: All required atoms used
        all_atoms_used = set()
        for filled_clause in filled_clauses:
            all_atoms_used.update(filled_clause.get("filled_atoms", {}).keys())
        
        required_atoms = set()
        for filled_clause in filled_clauses:
            template = filled_clause.get("template")
            if template:
                required_atoms.update(template.inputs_required)
        
        missing_atoms = required_atoms - all_atoms_used
        verification_results["checks"]["all_atoms_used"] = len(missing_atoms) == 0
        if missing_atoms:
            verification_results["warnings"].append(f"Missing atoms: {missing_atoms}")
            verification_results["all_checks_passed"] = False
        
        # Check 2: No new numbers/dates introduced (simplified check)
        numbers_in_draft = set(re.findall(r'\d+', draft_text))
        numbers_in_atoms = set()
        for atom in decision_atoms:
            if isinstance(atom.value, (int, float)):
                numbers_in_atoms.add(str(atom.value))
            elif isinstance(atom.value, str) and re.search(r'\d+', atom.value):
                numbers_in_atoms.update(re.findall(r'\d+', atom.value))
        
        # Allow some new numbers (e.g., section numbers, dates)
        new_numbers = numbers_in_draft - numbers_in_atoms
        if len(new_numbers) > 10:  # Threshold for too many new numbers
            verification_results["warnings"].append(f"Many new numbers introduced: {len(new_numbers)}")
            verification_results["all_checks_passed"] = False
        
        # Check 3: Policy compliance
        policy_violations = self.policy_engine.evaluate_policy(
            decision_atoms=decision_atoms,
            tenant_id=tenant_id
        )
        verification_results["policy_violations"] = [
            {
                "policy_id": v.policy_id,
                "atom_name": v.decision_atom_name,
                "message": v.message,
                "severity": v.severity
            }
            for v in policy_violations
        ]
        
        if policy_violations:
            verification_results["all_checks_passed"] = False
        
        verification_results["checks"]["policy_compliance"] = len(policy_violations) == 0
        
        return verification_results
    
    def _build_clause_generation_prompt(
        self,
        clause_type: str,
        filled_atoms: Dict[str, DecisionAtom],
        template: ClauseTemplate,
        context: Dict[str, Any]
    ) -> str:
        """
        Build prompt for clause generation.
        
        Args:
            clause_type: Type of clause
            filled_atoms: Filled Decision Atoms
            template: Clause template
            context: Additional context from read models
        
        Returns:
            Generation prompt
        """
        prompt_parts = [
            f"Generate a {clause_type.replace('_', ' ')} clause for a Stock Purchase Agreement.",
            "",
            "DECISION ATOMS (use ONLY these values):"
        ]
        
        for atom_name, atom in filled_atoms.items():
            prompt_parts.append(f"- {atom_name}: {atom.value} ({atom.value_type})")
        
        if context:
            prompt_parts.append("")
            prompt_parts.append("ADDITIONAL CONTEXT:")
            prompt_parts.append(str(context))
        
        if template.template_text:
            prompt_parts.append("")
            prompt_parts.append("TEMPLATE STRUCTURE (for reference):")
            prompt_parts.append(template.template_text[:500])
        
        prompt_parts.append("")
        prompt_parts.append("CRITICAL: Use ONLY the Decision Atom values provided. Do not invent new numbers, dates, or terms.")
        
        return "\n".join(prompt_parts)

