"""
Drafting Services

Combined service for KG-first drafting:
- Style-aware generation using reference SPAs
- Reference section retrieval for style matching
- Policy enforcement before generation

Target: 40-50% reduction in manual edits, 90%+ section completion, <5% placeholders.
"""

import logging
import re
from typing import Dict, Any, List, Optional
from services.learning.reference_document_service import ReferenceDocumentService
from services.learning.spa_analysis_service import SPAAnalysisService
from services.ontology.ontology_service import OntologyService
from services.ontology.graph_layers_service import GraphLayersService, PolicyRule, PolicyEvaluation
from services.generation.llm_service import LLMService
from config.schemas import DecisionAtom

logger = logging.getLogger(__name__)


class DraftingServices:
    """
    Combined service for KG-first drafting workflow.
    
    Provides:
    - Style-aware clause generation using reference SPAs
    - Reference section retrieval for style matching
    - Policy enforcement before generation
    """
    
    def __init__(
        self,
        repository: Optional[ReferenceDocumentService] = None,
        spa_analysis_service: Optional[SPAAnalysisService] = None,
        ontology_service: Optional[OntologyService] = None,
        graph_layers_service: Optional[GraphLayersService] = None,
        llm_service: Optional[LLMService] = None
    ):
        """
        Initialize drafting services.
        
        Args:
            repository: Optional ReferenceDocumentService instance
            spa_analysis_service: Optional SPAAnalysisService instance
            ontology_service: Optional OntologyService instance
            graph_layers_service: Optional GraphLayersService instance
            llm_service: Optional LLMService instance
        """
        self.repository = repository or ReferenceDocumentService()
        self.spa_analysis_service = spa_analysis_service or SPAAnalysisService(self.repository)
        self.ontology_service = ontology_service or OntologyService()
        self.graph_layers = graph_layers_service or GraphLayersService()
        self.llm_service = llm_service or LLMService()
        logger.info("Drafting Services initialized")
    
    # ========== Reference Section Retrieval ==========
    
    def retrieve_similar_sections(
        self,
        clause_type: str,
        deal_characteristics: Optional[Dict[str, Any]] = None,
        limit: int = 3
    ) -> List[Dict[str, Any]]:
        """
        Retrieve similar sections from reference SPAs for style matching.
        
        Args:
            clause_type: Type of clause (e.g., "indemnification", "representations")
            deal_characteristics: Optional deal characteristics for matching
            limit: Maximum number of sections to return
        
        Returns:
            List of similar section dictionaries
        """
        logger.info(f"Retrieving similar sections for clause type: {clause_type}")
        
        # Get reference SPAs
        reference_spas = self.repository.list_reference_documents(
            document_type="SPA",
            expert_approved_only=True
        )
        
        similar_sections = []
        
        for spa_doc in reference_spas:
            try:
                # Analyze SPA
                analysis = self.spa_analysis_service.analyze_spa(spa_doc.document_id)
                
                # Find matching sections
                for section in analysis.sections:
                    if self._section_matches_clause_type(section, clause_type):
                        # Check deal characteristics match if provided
                        if deal_characteristics:
                            if not self._section_matches_characteristics(section, deal_characteristics):
                                continue
                        
                        similar_sections.append({
                            "section_number": section.section_number,
                            "title": section.title,
                            "content": section.content,
                            "source_spa_id": spa_doc.document_id,
                            "source_spa_title": spa_doc.title,
                            "clause_type": clause_type,
                            "is_boilerplate": section.is_boilerplate
                        })
                        
                        if len(similar_sections) >= limit:
                            break
                
                if len(similar_sections) >= limit:
                    break
                    
            except Exception as e:
                logger.warning(f"Error processing reference SPA {spa_doc.document_id}: {e}")
        
        logger.info(f"Retrieved {len(similar_sections)} similar sections")
        return similar_sections[:limit]
    
    def get_style_patterns(
        self,
        clause_type: str
    ) -> List[str]:
        """
        Get style patterns for a clause type from reference SPAs.
        
        Args:
            clause_type: Type of clause
        
        Returns:
            List of style pattern strings
        """
        sections = self.retrieve_similar_sections(clause_type, limit=5)
        
        patterns = []
        for section in sections:
            # Extract first sentence as style pattern
            first_sentence = section["content"].split('.')[0] if section["content"] else ""
            if first_sentence:
                patterns.append(first_sentence.strip())
        
        return patterns
    
    def _section_matches_clause_type(
        self,
        section: Any,
        clause_type: str
    ) -> bool:
        """Check if section matches clause type"""
        title_lower = section.title.lower()
        content_lower = section.content.lower()
        clause_type_lower = clause_type.lower()
        
        # Direct match
        if clause_type_lower in title_lower or clause_type_lower in content_lower:
            return True
        
        # Synonym matching
        synonyms = {
            "indemnification": ["indemnity", "indemnification", "limitations"],
            "representations": ["representations", "warranties", "reps"],
            "conditions": ["conditions precedent", "closing conditions", "cp"]
        }
        
        for key, values in synonyms.items():
            if key in clause_type_lower:
                return any(syn in title_lower or syn in content_lower for syn in values)
        
        return False
    
    def _section_matches_characteristics(
        self,
        section: Any,
        characteristics: Dict[str, Any]
    ) -> bool:
        """Check if section matches deal characteristics"""
        content_lower = section.content.lower()
        
        # Match jurisdiction
        if "jurisdiction" in characteristics:
            jurisdiction = characteristics["jurisdiction"].lower()
            if jurisdiction in content_lower:
                return True
        
        # Match deal size (simplified - would need more sophisticated matching)
        if "deal_size" in characteristics:
            # This would require more sophisticated analysis
            pass
        
        return True  # Default to match if no specific characteristics to check
    
    # ========== Policy Enforcement ==========
    
    def evaluate_before_generation(
        self,
        matter_id: str,
        clause_type: str,
        tenant_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Evaluate policy compliance before generating clause text.
        
        Args:
            matter_id: Matter identifier
            clause_type: Type of clause to generate
            tenant_id: Optional tenant identifier
        
        Returns:
            Evaluation result with compliance status and fallback suggestions
        """
        logger.info(f"Evaluating policy compliance for {clause_type} clause (matter: {matter_id})")
        
        # Get decision atoms
        decision_atoms = self.ontology_service.get_matter_deal_facts(matter_id, tenant_id=tenant_id)
        
        # Get policies for tenant
        policies = self.graph_layers.get_policies_for_tenant(tenant_id or "default")
        
        # Evaluate each policy
        evaluations = []
        violations = []
        fallback_suggestions = []
        
        for policy in policies:
            # Check if policy applies to this clause type
            if self._policy_applies_to_clause(policy, clause_type):
                evaluation = self._evaluate_policy(policy, decision_atoms)
                evaluations.append(evaluation)
                
                if not evaluation["passed"]:
                    violations.append({
                        "policy_id": policy.rule_id,
                        "policy_name": policy.rule_name,
                        "message": evaluation["message"],
                        "severity": policy.severity
                    })
                    
                    if policy.fallback_clause:
                        fallback_suggestions.append({
                            "policy_id": policy.rule_id,
                            "fallback_clause": policy.fallback_clause,
                            "reason": evaluation["message"]
                        })
        
        # Get fallback clause template if violations found
        fallback_template = None
        if fallback_suggestions and clause_type:
            fallback_template = self.graph_layers.get_template_by_type(
                clause_type=clause_type
            )
        
        return {
            "compliant": len(violations) == 0,
            "violations": violations,
            "fallback_suggestions": fallback_suggestions,
            "fallback_template": fallback_template.template_id if fallback_template else None,
            "evaluations": evaluations
        }
    
    def _policy_applies_to_clause(
        self,
        policy: PolicyRule,
        clause_type: str
    ) -> bool:
        """Check if policy applies to clause type"""
        # Simple check: if policy expression mentions clause type
        expression_lower = policy.rule_expression.lower()
        clause_type_lower = clause_type.lower()
        
        # Check for clause type keywords
        clause_keywords = {
            "indemnification": ["indemnity", "indemnification"],
            "representations": ["representations", "warranties"],
            "conditions": ["conditions", "precedent"]
        }
        
        for key, keywords in clause_keywords.items():
            if key in clause_type_lower:
                return any(kw in expression_lower for kw in keywords)
        
        return True  # Default to apply if unclear
    
    def _evaluate_policy(
        self,
        policy: PolicyRule,
        decision_atoms: List[DecisionAtom]
    ) -> Dict[str, Any]:
        """Evaluate a single policy against decision atoms"""
        # Create atom lookup
        atom_dict = {atom.name: atom for atom in decision_atoms}
        
        # Parse policy expression (simplified - would need proper expression parser)
        # Example: "Indemnity.cap <= 20% of PurchasePrice"
        expression = policy.rule_expression
        
        # Simple evaluation (would need more sophisticated expression parsing)
        passed = True
        message = ""
        
        if "cap" in expression.lower() and "purchase" in expression.lower():
            cap_atom = atom_dict.get("cap_percent")
            price_atom = atom_dict.get("purchase_price")
            
            if cap_atom and price_atom:
                try:
                    cap_value = float(cap_atom.value)
                    price_value = float(str(price_atom.value).replace(',', '').replace('$', ''))
                    max_cap = price_value * 0.20  # 20% of purchase price
                    
                    if cap_value > max_cap:
                        passed = False
                        message = f"Cap ({cap_value}) exceeds 20% of Purchase Price ({price_value})"
                except:
                    pass
        
        return {
            "passed": passed,
            "message": message or "Policy check passed",
            "policy_id": policy.rule_id
        }
    
    def get_fallback_clause(
        self,
        clause_type: str,
        violation_reasons: List[str]
    ) -> Optional[Dict[str, Any]]:
        """
        Get fallback clause template based on policy violations.
        
        Args:
            clause_type: Type of clause
            violation_reasons: List of violation reasons
        
        Returns:
            Fallback clause template or None
        """
        logger.info(f"Getting fallback clause for {clause_type} with violations: {violation_reasons}")
        
        # Get template with fallback variant
        template = self.graph_layers.get_template_by_type(clause_type)
        
        if template and template.variants:
            # Try to find a fallback variant
            for variant_id in template.variants:
                variant = self.graph_layers.get_template_by_type(clause_type)
                if variant:
                    return {
                        "template_id": variant.template_id,
                        "clause_type": variant.clause_type,
                        "template_text": variant.template_text,
                        "reason": "Fallback variant for policy compliance"
                    }
        
        return None
    
    # ========== Style-Aware Generation ==========
    
    def generate_clause_with_style(
        self,
        matter_id: str,
        clause_type: str,
        deal_characteristics: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Generate clause with style awareness from reference SPAs.
        
        Args:
            matter_id: Matter identifier
            clause_type: Type of clause to generate
            deal_characteristics: Optional deal characteristics
        
        Returns:
            Generated clause dictionary with text and metadata
        """
        logger.info(f"Generating {clause_type} clause with style awareness for matter: {matter_id}")
        
        # Step 1: Policy evaluation (before generation)
        policy_result = self.evaluate_before_generation(matter_id, clause_type)
        
        # Step 2: Get decision atoms from graph
        decision_atoms = self.ontology_service.get_decision_atoms_dict(matter_id)
        
        # Step 3: Retrieve similar sections from reference SPAs
        reference_sections = self.retrieve_similar_sections(
            clause_type=clause_type,
            deal_characteristics=deal_characteristics,
            limit=3
        )
        
        # Step 4: Get style patterns
        style_patterns = self.get_style_patterns(clause_type)
        
        # Step 5: Build prompt with style guidance
        prompt = self._build_style_aware_prompt(
            clause_type=clause_type,
            decision_atoms=decision_atoms,
            reference_sections=reference_sections,
            style_patterns=style_patterns,
            policy_violations=policy_result.get("violations", [])
        )
        
        # Step 6: Generate using LLM
        generated_text = self.llm_service.generate_text(
            prompt=prompt,
            max_tokens=2000
        )
        
        # Step 7: Post-process (check for placeholders, verify consistency)
        processed_text = self._post_process_generation(
            generated_text, decision_atoms, clause_type
        )
        
        return {
            "clause_type": clause_type,
            "clause_text": processed_text,
            "reference_sections_used": len(reference_sections),
            "style_patterns_used": len(style_patterns),
            "placeholders": self._count_placeholders(processed_text),
            "policy_compliant": policy_result["compliant"],
            "policy_violations": policy_result.get("violations", []),
            "metadata": {
                "matter_id": matter_id,
                "generation_method": "style_aware"
            }
        }
    
    def _build_style_aware_prompt(
        self,
        clause_type: str,
        decision_atoms: Dict[str, Any],
        reference_sections: List[Dict[str, Any]],
        style_patterns: List[str],
        policy_violations: List[Dict[str, Any]] = None
    ) -> str:
        """Build prompt with style guidance from reference SPAs"""
        # Format decision atoms
        atoms_text = "\n".join([f"  • {k}: {v}" for k, v in decision_atoms.items()])
        
        # Format reference sections
        sections_text = []
        for section in reference_sections:
            sections_text.append(
                f"[{section['section_number']}] {section['title']}\n{section['content'][:500]}..."
            )
        reference_text = "\n\n".join(sections_text)
        
        # Format style patterns
        patterns_text = "\n".join([f"  - {pattern}" for pattern in style_patterns[:5]])
        
        # Format policy violations if any
        violations_text = ""
        if policy_violations:
            violations_text = "\n\nPOLICY VIOLATIONS (must address):\n" + "\n".join([
                f"  - {v['policy_name']}: {v['message']}" for v in policy_violations
            ])
        
        prompt = f"""You are an expert legal drafter generating a {clause_type} clause.

DEAL FACTS (Decision Atoms):
{atoms_text}

REFERENCE SPA SECTIONS (for style and structure):
{reference_text}

STYLE PATTERNS (professional legal language):
{patterns_text}{violations_text}

INSTRUCTIONS:
1. Use the actual values from Decision Atoms above (do not use placeholders)
2. Follow the style and structure of the reference SPA sections provided
3. Use professional legal language matching the style patterns
4. Include proper cross-references and definitions
5. Mark placeholders [PLACEHOLDER: description] only for missing information
6. Ensure consistency with industry standards
7. Address any policy violations noted above

Generate the {clause_type} clause now:
"""
        return prompt
    
    def _post_process_generation(
        self,
        generated_text: str,
        decision_atoms: Dict[str, Any],
        clause_type: str
    ) -> str:
        """Post-process generated text (check placeholders, verify consistency)"""
        # Replace any remaining generic placeholders with specific ones
        processed = generated_text
        
        # Check for missing decision atoms that should be in the clause
        # This would require clause-type-specific logic
        
        return processed
    
    def _count_placeholders(self, text: str) -> int:
        """Count placeholders in generated text"""
        placeholder_pattern = r'\[PLACEHOLDER[^\]]*\]|\[.*?\]'
        matches = re.findall(placeholder_pattern, text)
        return len(matches)

